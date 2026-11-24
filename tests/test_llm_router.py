"""Test router LLM bang model gia lap - khong goi API.

Hai thu de hong nhat o day, va ca hai deu am tham:

1. Cache tra sai ket qua cho cau khac. Khoa cache phai gom ca model,
   phien ban prompt va schema tool - doi prompt ma van an cache cu thi
   con so bao cao la cua prompt cu.
2. Dem token cong ca ban cache vao, lam chi phi phong len moi lan chay
   lai - dung thu dang le cache phai tiet kiem.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.agent.protocols import Completion, Message, ToolCall, Usage
from app.tools.base import ToolSpec


def tool(name: str) -> ToolSpec:
    return ToolSpec(name, f"mo ta {name}",
                    {"type": "object", "properties": {}}, lambda **k: {})


TOOLS = {n: tool(n) for n in ("search_products", "compare_specs", "search_manual")}


class FakeModel:
    """Tra ve tool theo bang tra; dem so lan bi goi."""

    model = "fake-model"

    def __init__(self, answers: dict):
        self.answers = answers
        self.calls = 0

    def complete(self, messages, tools=None) -> Completion:
        self.calls += 1
        question = messages[-1].content
        reply = self.answers.get(question, "none")
        calls = () if reply == "none" else (ToolCall("c1", reply, {}),)
        text = "" if calls else "Em chỉ hỗ trợ về sản phẩm điện máy ạ."
        return Completion(message=Message("assistant", text, calls),
                          usage=Usage(input_tokens=100, output_tokens=10, calls=1),
                          model=self.model)


class RouterTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch("evals.routers.CACHE_DIR", Path(self._tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._tmp.cleanup)

    def router(self, model, **kw):
        from evals.routers import LLMRouter
        return LLMRouter(model, TOOLS, max_workers=1, **kw)


class TestPredict(RouterTestCase):
    def test_lay_ten_tool_model_goi(self):
        r = self.router(FakeModel({"lỗi E5": "search_manual"}))
        self.assertEqual(r.predict("lỗi E5"), "search_manual")

    def test_khong_goi_tool_thi_la_none(self):
        r = self.router(FakeModel({}))
        self.assertEqual(r.predict("hôm nay trời đẹp không"), "none")

    def test_giu_lai_cau_chu_khi_khong_goi_tool(self):
        """Tu choi dung hay hoi lai cho ro la hai chuyen khac han -
        phai doc duoc bang mat, khong lam tron thanh mot con so."""
        r = self.router(FakeModel({}))
        r.predict("hôm nay trời đẹp không")
        self.assertIn("điện máy", r.no_tool_text["hôm nay trời đẹp không"])

    def test_nhieu_tool_thi_lay_cai_dau_va_ghi_lai(self):
        class Multi(FakeModel):
            def complete(self, messages, tools=None):
                return Completion(
                    message=Message("assistant", "", (ToolCall("a", "search_manual", {}),
                                                      ToolCall("b", "search_products", {}))),
                    usage=Usage(1, 1, 1), model="fake-model")
        r = self.router(Multi({}))
        self.assertEqual(r.predict("q"), "search_manual")
        self.assertEqual(r.extra_calls["q"], ["search_manual", "search_products"])


class TestCache(RouterTestCase):
    def test_goi_lai_cung_cau_thi_khong_goi_model_nua(self):
        model = FakeModel({"q": "search_manual"})
        r = self.router(model)
        r.predict("q")
        r.predict("q")
        self.assertEqual(model.calls, 1)
        self.assertEqual(r.usage["cached"], 1)

    def test_cache_khong_tron_cau_khac_nhau(self):
        model = FakeModel({"a": "search_manual", "b": "search_products"})
        r = self.router(model)
        self.assertEqual(r.predict("a"), "search_manual")
        self.assertEqual(r.predict("b"), "search_products")

    def test_doi_prompt_thi_cache_cu_khong_duoc_dung(self):
        """Neu khong, bao cao se la cua prompt cu ma khong ai biet."""
        model = FakeModel({"q": "search_manual"})
        self.router(model).predict("q")
        with mock.patch("evals.routers.SYSTEM_PROMPT", "prompt hoàn toàn khác"):
            self.router(model).predict("q")
        self.assertEqual(model.calls, 2)

    def test_doi_schema_tool_thi_cache_cu_khong_duoc_dung(self):
        from evals.routers import LLMRouter
        model = FakeModel({"q": "search_manual"})
        LLMRouter(model, TOOLS, max_workers=1).predict("q")
        LLMRouter(model, {"search_manual": TOOLS["search_manual"]},
                  max_workers=1).predict("q")
        self.assertEqual(model.calls, 2)

    def test_token_cua_ban_cache_khong_duoc_dem_lai(self):
        model = FakeModel({"q": "search_manual"})
        r = self.router(model)
        r.predict("q")
        r.predict("q")
        self.assertEqual(r.usage["input_tokens"], 100)   # khong phai 200
        self.assertEqual(r.usage["calls"], 1)

    def test_tat_cache_thi_goi_lai_moi_lan(self):
        model = FakeModel({"q": "search_manual"})
        r = self.router(model, cache=False)
        r.predict("q")
        r.predict("q")
        self.assertEqual(model.calls, 2)


class TestPredictMany(RouterTestCase):
    def test_tra_ve_dung_thu_tu(self):
        model = FakeModel({"a": "search_manual", "b": "search_products", "c": "compare_specs"})
        r = self.router(model)
        self.assertEqual(r.predict_many(["a", "b", "c"]),
                         ["search_manual", "search_products", "compare_specs"])

    def test_song_song_khong_lam_hong_ket_qua(self):
        from evals.routers import LLMRouter
        answers = {f"q{i}": "search_manual" for i in range(20)}
        r = LLMRouter(FakeModel(answers), TOOLS, max_workers=4)
        self.assertEqual(r.predict_many(list(answers)), ["search_manual"] * 20)

    def test_moi_cau_chi_goi_model_mot_lan(self):
        """predict_many lam day cache roi doc lai - khong duoc goi hai lan."""
        answers = {f"q{i}": "search_manual" for i in range(10)}
        model = FakeModel(answers)
        self.router(model).predict_many(list(answers))
        self.assertEqual(model.calls, 10)


if __name__ == "__main__":
    unittest.main()
