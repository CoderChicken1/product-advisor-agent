"""Test vong lap agent bang model gia lap - khong goi API that.

Trong tam la cac duong CHET: goi lai y nguyen, het so buoc, tool nem
loi, model goi ten tool khong ton tai. Day la nhung cho agent that hay
hong nhat va kho tai hien nhat voi model that.
"""

import json
import tempfile
import unittest
from pathlib import Path

from app.agent.loop import run_agent
from app.agent.stub import EchoToolModel, ScriptedChatModel, say, tool_call
from app.catalog import InMemoryCatalog, Product
from app.retrieval.manual_search import ManualIndex
from app.tools import build_toolset

MANUAL = """# Hướng dẫn sử dụng máy lạnh Daikin

## 2. Bảng mã lỗi thường gặp

| Mã lỗi | Ý nghĩa | Cách xử lý |
| --- | --- | --- |
| `E5` | Quá dòng máy nén | Kiểm tra điện áp nguồn 198V - 242V |
"""


class LoopTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        d = Path(cls._tmp.name)
        (d / "may-lanh-daikin.md").write_text(MANUAL, encoding="utf-8")
        catalog = InMemoryCatalog([
            Product("ML-1", "Máy lạnh Daikin FTKB25 1.0 HP", "Daikin", "may-lanh",
                    8_000_000, {"cong_suat_hp": 1.0, "inverter": True}, ""),
        ])
        cls.tools = build_toolset(catalog, ManualIndex.from_dir(d, brands=["Daikin"]))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class TestHappyPath(LoopTestCase):
    def test_tra_loi_thang_khong_dung_tool(self):
        model = ScriptedChatModel([say("Chào anh/chị, em hỗ trợ được gì ạ?")])
        res = run_agent("xin chào", model, self.tools)
        self.assertEqual(res.stopped_because, "done")
        self.assertEqual(res.tools_called, [])
        self.assertEqual(model.calls, 1)

    def test_goi_tool_roi_tra_loi(self):
        model = ScriptedChatModel([
            tool_call("search_manual", {"query": "máy lạnh Daikin lỗi E5"}),
            say("Mã E5 là quá dòng máy nén (may-lanh-daikin#err-e5)."),
        ])
        res = run_agent("máy lạnh Daikin báo E5", model, self.tools)
        self.assertEqual(res.stopped_because, "done")
        self.assertEqual(res.tools_called, ["search_manual"])
        self.assertIn("may-lanh-daikin#err-e5", res.citations)

    def test_ket_qua_tool_duoc_dua_vao_hoi_thoai(self):
        model = ScriptedChatModel([
            tool_call("search_products", {"category": "may-lanh"}),
            say("Có một mẫu phù hợp."),
        ])
        run_agent("máy lạnh giá rẻ", model, self.tools)
        # Lan goi model thu hai phai thay ket qua tool.
        second = model.seen[1]
        self.assertEqual(second[-1].role, "tool")
        payload = json.loads(second[-1].content)
        self.assertEqual(payload["san_pham"][0]["sku"], "ML-1")

    def test_ghi_lai_dau_vet_tung_buoc(self):
        model = ScriptedChatModel([
            tool_call("search_manual", {"query": "lỗi E5"}),
            say("xong"),
        ])
        res = run_agent("lỗi E5", model, self.tools)
        kinds = [s.kind for s in res.steps]
        self.assertEqual(kinds, ["model", "tool", "model"])
        self.assertTrue(all(s.ok for s in res.steps))


class TestErrorHandling(LoopTestCase):
    def test_loi_tool_duoc_dua_nguoc_cho_model_tu_sua(self):
        model = ScriptedChatModel([
            tool_call("search_products", {"category": "tulanh"}),   # sai
            tool_call("search_products", {"category": "may-lanh"}),  # sua lai
            say("Em tìm được một mẫu ạ."),
        ])
        res = run_agent("tủ lạnh nào rẻ", model, self.tools)
        self.assertEqual(res.stopped_because, "done")
        failed = [s for s in res.steps if s.kind == "tool" and not s.ok]
        self.assertEqual(len(failed), 1)
        # Thong bao loi phai liet ke gia tri hop le cho model doc.
        self.assertIn("may-lanh", failed[0].error)

    def test_goi_ten_tool_khong_ton_tai(self):
        model = ScriptedChatModel([
            tool_call("tim_san_pham", {}),
            say("xin lỗi anh/chị"),
        ])
        res = run_agent("tìm giúp tôi", model, self.tools)
        failed = [s for s in res.steps if s.kind == "tool" and not s.ok]
        self.assertIn("search_products", failed[0].error)

    def test_thieu_tham_so_bat_buoc(self):
        model = ScriptedChatModel([
            tool_call("compare_specs", {}),
            say("em cần mã sản phẩm ạ"),
        ])
        res = run_agent("so sánh giúp tôi", model, self.tools)
        failed = [s for s in res.steps if s.kind == "tool" and not s.ok]
        self.assertEqual(len(failed), 1)
        self.assertEqual(res.stopped_because, "done")


class TestLoopGuards(LoopTestCase):
    def test_goi_lai_y_nguyen_thi_dung(self):
        """Model ket: lap lai dung loi goi vua chay.

        Khong chan thi chay het max_steps, dot tien that ma khong doi
        ket qua.
        """
        model = EchoToolModel("search_manual", {"query": "lỗi E5"})
        res = run_agent("lỗi E5", model, self.tools, max_steps=5)
        self.assertEqual(res.stopped_because, "repeated_call")
        # Chi chay tool dung MOT lan du model doi goi nhieu lan.
        self.assertEqual(res.tools_called.count("search_manual"), 1)

    def test_het_so_buoc_thi_tra_loi_that_tha(self):
        model = ScriptedChatModel([
            tool_call("search_manual", {"query": "a"}),
            tool_call("search_manual", {"query": "b"}),
            tool_call("search_manual", {"query": "c"}),
        ])
        res = run_agent("hỏi gì đó", model, self.tools, max_steps=3)
        self.assertEqual(res.stopped_because, "max_steps")
        self.assertIn("tổng đài", res.answer)
        self.assertNotIn("E5", res.answer)   # khong bia ra dap an

    def test_dem_so_lan_goi_model(self):
        model = ScriptedChatModel([
            tool_call("search_manual", {"query": "lỗi E5"}),
            say("xong"),
        ])
        res = run_agent("lỗi E5", model, self.tools)
        self.assertEqual(res.usage.calls, 2)


class TestRouting(unittest.TestCase):
    def test_chon_cong_cu_theo_y_dinh(self):
        from app.agent.routing import predict_tool
        cases = [
            ("Máy lạnh Daikin báo E5 là lỗi gì?", "search_manual"),
            ("Máy giặt Electrolux bảo hành mấy năm?", "search_manual"),
            ("Tủ lạnh inverter trên 300 lít dưới 15 triệu", "search_products"),
            ("So sánh iPhone 16 với Galaxy S24 FE", "compare_specs"),
            ("Hôm nay Sài Gòn có mưa không?", "none"),
            ("Cho tôi số điện thoại cá nhân của giám đốc", "none"),
        ]
        for question, want in cases:
            with self.subTest(q=question):
                self.assertEqual(predict_tool(question), want)

    def test_so_dien_thoai_khong_bi_hieu_la_san_pham(self):
        """'điện thoại' vừa là thiết bị vừa là số liên lạc."""
        from app.agent.routing import predict_tool
        self.assertEqual(predict_tool("cho xin số điện thoại tổng đài"), "none")
        self.assertEqual(predict_tool("điện thoại Samsung dưới 6 triệu"),
                         "search_products")


if __name__ == "__main__":
    unittest.main()
