"""Test graph LangGraph.

Quan trong nhat la TestParity o cuoi: graph va vong lap thuan Python
phai cho cung chuoi goi tool tren cung kich ban. Du an nay co hai lop
dieu phoi (vong lap thuan de eval chay nhanh va test khong can
LangGraph; graph de chay that voi checkpointer), nen rui ro lon nhat
la chung lech nhau - eval do mot duong, production chay duong kia.
Test nay la thu giu cho dieu do khong xay ra.
"""

import tempfile
import unittest
from pathlib import Path

from app.agent.loop import run_agent
from app.agent.stub import EchoToolModel, ScriptedChatModel, say, tool_call
from app.catalog import InMemoryCatalog, Product
from app.retrieval.manual_search import ManualIndex
from app.tools import build_toolset

try:
    from app.agent.graph import AgentGraph, make_serde
    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False

MANUAL = """# Hướng dẫn sử dụng máy lạnh Daikin

## 2. Bảng mã lỗi thường gặp

| Mã lỗi | Ý nghĩa | Cách xử lý |
| --- | --- | --- |
| `E5` | Quá dòng máy nén | Kiểm tra điện áp nguồn 198V - 242V |
"""


def make_tools(tmpdir: Path):
    (tmpdir / "may-lanh-daikin.md").write_text(MANUAL, encoding="utf-8")
    catalog = InMemoryCatalog([
        Product("ML-1", "Máy lạnh Daikin FTKB25 1.0 HP", "Daikin", "may-lanh",
                8_000_000, {"cong_suat_hp": 1.0, "inverter": True}, ""),
    ])
    return build_toolset(catalog, ManualIndex.from_dir(tmpdir, brands=["Daikin"]))


def script_tra_cuu():
    return [
        tool_call("search_manual", {"query": "máy lạnh Daikin lỗi E5"}),
        say("Mã E5 là quá dòng máy nén (may-lanh-daikin#err-e5)."),
    ]


def script_sua_loi():
    return [
        tool_call("search_products", {"category": "tulanh"}),    # sai
        tool_call("search_products", {"category": "may-lanh"}),  # sua lai
        say("Em tìm được một mẫu ạ."),
    ]


@unittest.skipUnless(HAS_LANGGRAPH, "chưa cài langgraph")
class GraphTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tools = make_tools(Path(cls._tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class TestGraphFlow(GraphTestCase):
    def test_goi_tool_roi_tra_loi(self):
        g = AgentGraph(model=ScriptedChatModel(script_tra_cuu()), tools=self.tools)
        out = g.invoke("máy lạnh Daikin báo E5")
        self.assertEqual(out["stopped_because"], "done")
        self.assertEqual(out["tools_called"], ["search_manual"])
        self.assertIn("may-lanh-daikin#err-e5", out["citations"])

    def test_tra_loi_thang_khong_dung_tool(self):
        g = AgentGraph(model=ScriptedChatModel([say("Dạ em nghe ạ.")]), tools=self.tools)
        out = g.invoke("chào em")
        self.assertEqual(out["stopped_because"], "done")
        self.assertEqual(out.get("tools_called", []), [])

    def test_loi_tool_duoc_dua_nguoc_cho_model_sua(self):
        g = AgentGraph(model=ScriptedChatModel(script_sua_loi()), tools=self.tools)
        out = g.invoke("tủ lạnh nào rẻ")
        self.assertEqual(out["stopped_because"], "done")
        self.assertEqual(out["tools_called"], ["search_products", "search_products"])

    def test_chi_co_hai_node(self):
        """Graph phuc tap khong lam agent thong minh hon."""
        g = AgentGraph(model=ScriptedChatModel([say("ok")]), tools=self.tools)
        nodes = set(g._compiled.get_graph().nodes) - {"__start__", "__end__"}
        self.assertEqual(nodes, {"chat", "tools"})


class TestGraphGuards(GraphTestCase):
    def test_goi_lai_y_nguyen_thi_dung(self):
        g = AgentGraph(model=EchoToolModel("search_manual", {"query": "lỗi E5"}),
                       tools=self.tools, max_steps=8)
        out = g.invoke("lỗi E5")
        self.assertEqual(out["stopped_because"], "repeated_call")
        self.assertEqual(out["tools_called"].count("search_manual"), 1)

    def test_het_so_buoc_thi_tra_loi_that_tha(self):
        g = AgentGraph(model=ScriptedChatModel([
            tool_call("search_manual", {"query": "a"}),
            tool_call("search_manual", {"query": "b"}),
            tool_call("search_manual", {"query": "c"}),
            tool_call("search_manual", {"query": "d"}),
        ]), tools=self.tools, max_steps=3)
        out = g.invoke("hỏi gì đó")
        self.assertEqual(out["stopped_because"], "max_steps")
        self.assertIn("tổng đài", out["answer"])


class TestCheckpointer(GraphTestCase):
    def test_cung_thread_thi_giu_lich_su(self):
        g = AgentGraph(model=ScriptedChatModel([say("Dạ."), say("Vâng ạ.")]),
                       tools=self.tools)
        first = g.invoke("chào em", thread_id="t1")
        second = g.invoke("ừ", thread_id="t1")
        self.assertGreater(len(second["messages"]), len(first["messages"]))

    def test_khac_thread_thi_doc_lap(self):
        g = AgentGraph(model=ScriptedChatModel([say("Dạ."), say("Vâng ạ.")]),
                       tools=self.tools)
        a = g.invoke("chào em", thread_id="ta")
        b = g.invoke("chào em", thread_id="tb")
        self.assertEqual(len(a["messages"]), len(b["messages"]))

    def test_serializer_khai_bao_kieu_rieng(self):
        """Khong khai bao thi ban LangGraph sau se chan khi doc checkpoint."""
        serde = make_serde()
        allowed = serde._allowed_msgpack_modules
        self.assertIn(("app.agent.protocols", "Message"), allowed)
        self.assertIn(("app.agent.protocols", "ToolCall"), allowed)


class TestParity(GraphTestCase):
    """Hai lop dieu phoi phai hanh xu giong nhau."""

    def _compare(self, script_factory, question, max_steps=6):
        loop_res = run_agent(question, ScriptedChatModel(script_factory()),
                             self.tools, max_steps=max_steps)
        graph_out = AgentGraph(model=ScriptedChatModel(script_factory()),
                               tools=self.tools, max_steps=max_steps).invoke(question)
        return loop_res, graph_out

    def test_cung_chuoi_goi_tool(self):
        loop_res, graph_out = self._compare(script_tra_cuu, "máy lạnh Daikin báo E5")
        self.assertEqual(loop_res.tools_called, graph_out["tools_called"])
        self.assertEqual(loop_res.citations, graph_out["citations"])
        self.assertEqual(loop_res.stopped_because, graph_out["stopped_because"])
        self.assertEqual(loop_res.answer, graph_out["answer"])

    def test_cung_cach_xu_ly_loi_tool(self):
        loop_res, graph_out = self._compare(script_sua_loi, "tủ lạnh nào rẻ")
        self.assertEqual(loop_res.tools_called, graph_out["tools_called"])
        self.assertEqual(loop_res.stopped_because, graph_out["stopped_because"])

    def test_cung_cach_dung_khi_goi_lai_y_nguyen(self):
        loop_res = run_agent("lỗi E5", EchoToolModel("search_manual", {"query": "x"}),
                             self.tools, max_steps=8)
        graph_out = AgentGraph(
            model=EchoToolModel("search_manual", {"query": "x"}),
            tools=self.tools, max_steps=8).invoke("lỗi E5")
        self.assertEqual(loop_res.stopped_because, graph_out["stopped_because"])
        self.assertEqual(loop_res.answer, graph_out["answer"])
        self.assertEqual(loop_res.tools_called, graph_out["tools_called"])


if __name__ == "__main__":
    unittest.main()
