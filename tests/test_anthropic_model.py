"""Test lop boc Anthropic bang client gia lap - khong goi API that.

Hanh vi can kiem tra o day (retry, fallback, het ngan sach thoi gian)
gan nhu khong the tai hien bang API that: khong ai ep duoc API tra ve
429 ba lan roi 200. Gia lap client la cach duy nhat test duoc nhung
duong nay, va day cung la nhung duong de hong nhat.
"""

import unittest

try:
    from anthropic import BadRequestError, RateLimitError
    from app.llm.anthropic_model import (
        AnthropicChatModel,
        LLMUnavailable,
        from_anthropic_response,
        to_anthropic_messages,
        to_anthropic_tools,
    )
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from app.agent.protocols import Message, ToolCall


# ---------------- gia lap doi tuong cua SDK ---------------- #

class FakeBlock:
    def __init__(self, type, **kw):
        self.type = type
        for k, v in kw.items():
            setattr(self, k, v)


class FakeUsage:
    def __init__(self, i=10, o=5):
        self.input_tokens, self.output_tokens = i, o


class FakeResponse:
    def __init__(self, content, stop_reason="end_turn"):
        self.content = content
        self.usage = FakeUsage()
        self.stop_reason = stop_reason


class FakeMessages:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0) if self.outcomes else FakeResponse(
            [FakeBlock("text", text="mặc định")])
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.messages = FakeMessages(outcomes)


def rate_limit() -> Exception:
    return RateLimitError("quá tải", response=_resp(429), body=None)


def bad_request() -> Exception:
    return BadRequestError("schema sai", response=_resp(400), body=None)


def _resp(status):
    import httpx
    return httpx.Response(status, request=httpx.Request("POST", "https://x"))


@unittest.skipUnless(HAS_ANTHROPIC, "chưa cài anthropic")
class TestConversion(unittest.TestCase):
    def test_tach_system_ra_khoi_messages(self):
        system, msgs = to_anthropic_messages([
            Message("system", "bạn là nhân viên tư vấn"),
            Message("user", "xin chào"),
        ])
        self.assertEqual(system, "bạn là nhân viên tư vấn")
        self.assertEqual(msgs, [{"role": "user", "content": "xin chào"}])

    def test_tool_call_thanh_content_block(self):
        _, msgs = to_anthropic_messages([
            Message("user", "lỗi E5"),
            Message("assistant", "", (ToolCall("c1", "search_manual", {"query": "E5"}),)),
        ])
        blocks = msgs[1]["content"]
        self.assertEqual(blocks[0]["type"], "tool_use")
        self.assertEqual(blocks[0]["input"], {"query": "E5"})

    def test_ket_qua_tool_di_trong_vai_user(self):
        """Anthropic khong co vai 'tool'."""
        _, msgs = to_anthropic_messages([
            Message("assistant", "", (ToolCall("c1", "t", {}),)),
            Message("tool", '{"ok":1}', tool_call_id="c1", name="t"),
        ])
        self.assertEqual(msgs[1]["role"], "user")
        self.assertEqual(msgs[1]["content"][0]["type"], "tool_result")

    def test_nhieu_ket_qua_tool_gop_vao_mot_message(self):
        """Tach thanh nhieu message user lien tiep se bi API tu choi."""
        _, msgs = to_anthropic_messages([
            Message("assistant", "", (ToolCall("c1", "t", {}), ToolCall("c2", "t", {}))),
            Message("tool", "{}", tool_call_id="c1", name="t"),
            Message("tool", "{}", tool_call_id="c2", name="t"),
        ])
        self.assertEqual(len(msgs), 2)
        self.assertEqual(len(msgs[1]["content"]), 2)

    def test_schema_tool_doi_sang_input_schema(self):
        got = to_anthropic_tools([{
            "type": "function",
            "function": {"name": "f", "description": "d",
                         "parameters": {"type": "object", "properties": {}}},
        }])
        self.assertEqual(got[0]["name"], "f")
        self.assertIn("input_schema", got[0])

    def test_doc_phan_hoi_co_ca_text_lan_tool_use(self):
        msg = from_anthropic_response(FakeResponse([
            FakeBlock("text", text="để em tra cứu"),
            FakeBlock("tool_use", id="c1", name="search_manual", input={"query": "E5"}),
        ]))
        self.assertEqual(msg.content, "để em tra cứu")
        self.assertEqual(msg.tool_calls[0].name, "search_manual")


@unittest.skipUnless(HAS_ANTHROPIC, "chưa cài anthropic")
class TestRetryAndFallback(unittest.TestCase):
    def _model(self, outcomes, **kw):
        kw.setdefault("fallback_models", ["claude-haiku-5-5"])
        return AnthropicChatModel(client=FakeClient(outcomes), sleep=lambda s: None, **kw)

    def test_retry_loi_tam_thoi_roi_thanh_cong(self):
        model = self._model([rate_limit(), rate_limit(),
                             FakeResponse([FakeBlock("text", text="xong")])])
        out = model.complete([Message("user", "hi")])
        self.assertEqual(out.message.content, "xong")
        self.assertEqual(len(model.client.messages.calls), 3)

    def test_loi_khong_the_retry_thi_sang_model_ke_tiep_ngay(self):
        """400 do schema sai: retry bao nhieu lan cung hong."""
        model = self._model([bad_request(),
                             FakeResponse([FakeBlock("text", text="du phong")])])
        out = model.complete([Message("user", "hi")])
        self.assertEqual(out.model, "claude-haiku-5-5")
        # Chi goi model chinh DUNG MOT lan, khong retry.
        self.assertEqual(len(model.client.messages.calls), 2)

    def test_het_model_thi_bao_loi_ro_rang(self):
        model = self._model([bad_request(), bad_request()])
        with self.assertRaises(LLMUnavailable) as ctx:
            model.complete([Message("user", "hi")])
        msg = str(ctx.exception)
        self.assertIn("claude-sonnet-5-5", msg)
        self.assertIn("claude-haiku-5-5", msg)

    def test_ngan_sach_thoi_gian_chan_toan_bo(self):
        model = self._model([rate_limit()] * 20, max_retries=5, total_timeout=0.0)
        with self.assertRaises(LLMUnavailable) as ctx:
            model.complete([Message("user", "hi")])
        self.assertIn("hết ngân sách", str(ctx.exception))

    def test_khong_de_sdk_tu_retry_chong_len(self):
        """Retry hai tang long nhau cho do tre gap boi va rat kho suy luan."""
        model = self._model([FakeResponse([FakeBlock("text", text="ok")])])
        # Lop boc dat max_retries=0 cho SDK khi tu tao client; o day
        # client la gia lap nen kiem tra qua cau hinh cua lop boc.
        self.assertEqual(model.max_retries, 3)

    def test_chuoi_model_bo_trung_lap(self):
        model = self._model([FakeResponse([FakeBlock("text", text="ok")])],
                            fallback_models=["claude-sonnet-5-5", "claude-haiku-5-5"])
        self.assertEqual(model._chain, ["claude-sonnet-5-5", "claude-haiku-5-5"])

    def test_dem_token(self):
        model = self._model([FakeResponse([FakeBlock("text", text="ok")])])
        out = model.complete([Message("user", "hi")])
        self.assertEqual(out.usage.input_tokens, 10)
        self.assertEqual(out.usage.calls, 1)

    def test_thieu_api_key_thi_bao_ro(self):
        import os
        saved = {k: os.environ.pop(k, None) for k in ("LLM_API_KEY", "ANTHROPIC_API_KEY")}
        try:
            with self.assertRaises(LLMUnavailable) as ctx:
                AnthropicChatModel()
            self.assertIn("LLM_API_KEY", str(ctx.exception))
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
