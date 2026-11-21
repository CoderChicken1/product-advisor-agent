"""Test hop dong cua tool.

Trong tam KHONG phai duong di thuan loi, ma la THONG DIEP LOI: khi
model goi sai, loi tra ve phai du de no tu sua o lan goi sau. Day la
phan quyet dinh agent chay duoc hay loop vo han, nhung hiem khi duoc
test.
"""

import tempfile
import unittest
from pathlib import Path

from app.catalog import InMemoryCatalog, Product
from app.retrieval.manual_search import ManualIndex
from app.tools import build_toolset
from app.tools.base import ToolError

MANUAL_A = """# Hướng dẫn sử dụng máy lạnh Daikin

## 2. Bảng mã lỗi thường gặp

| Mã lỗi | Ý nghĩa | Cách xử lý |
| --- | --- | --- |
| `E5` | Quá dòng máy nén | Kiểm tra điện áp nguồn 198V - 242V |
| `H6` | Quạt dàn lạnh không quay | Kiểm tra vật cản ở cánh quạt |

## 4. Điều kiện bảo hành

Thời gian bảo hành chính hãng máy lạnh Daikin: **2 năm** kể từ ngày mua.
"""

MANUAL_B = """# Hướng dẫn sử dụng máy giặt Aqua

## 2. Bảng mã lỗi thường gặp

| Mã lỗi | Ý nghĩa | Cách xử lý |
| --- | --- | --- |
| `E5` | Lỗi cảm biến mực nước | Rút điện 10 phút rồi cắm lại |
"""


def make_catalog():
    return InMemoryCatalog([
        Product("ML-DAI-1", "Máy lạnh Daikin FTKB25 1.0 HP", "Daikin", "may-lanh",
                8_000_000, {"cong_suat_hp": 1.0, "inverter": True}, ""),
        Product("ML-DAI-2", "Máy lạnh Daikin FTKY35 1.5 HP", "Daikin", "may-lanh",
                12_000_000, {"cong_suat_hp": 1.5, "inverter": True}, ""),
        Product("TL-LG-1", "Tủ lạnh LG GN-M332 332 lít", "LG", "tu-lanh",
                9_000_000, {"dung_tich_lit": 332, "inverter": True}, ""),
    ])


class ToolTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        d = Path(cls._tmp.name)
        (d / "may-lanh-daikin.md").write_text(MANUAL_A, encoding="utf-8")
        (d / "may-giat-aqua.md").write_text(MANUAL_B, encoding="utf-8")
        catalog = make_catalog()
        index = ManualIndex.from_dir(d, brands=["Daikin", "LG", "Aqua"])
        cls.tools = build_toolset(catalog, index)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()


class TestSearchProducts(ToolTestCase):
    def test_loc_co_ban(self):
        r = self.tools["search_products"].call(category="may-lanh", price_max=10_000_000)
        self.assertEqual(r["so_ket_qua"], 1)
        self.assertEqual(r["san_pham"][0]["sku"], "ML-DAI-1")

    def test_dinh_dang_gia_tieng_viet(self):
        r = self.tools["search_products"].call(category="may-lanh", limit=1)
        self.assertEqual(r["san_pham"][0]["gia_hien_thi"], "8.000.000 đ")

    def test_khong_co_ket_qua_thi_goi_y_noi_dieu_kien(self):
        r = self.tools["search_products"].call(category="may-lanh", price_max=1_000)
        self.assertEqual(r["so_ket_qua"], 0)
        self.assertIn("nới điều kiện", r["ghi_chu"])

    def test_bao_so_luong_bi_cat_bot(self):
        r = self.tools["search_products"].call(category="may-lanh", limit=1)
        self.assertEqual(r["so_ket_qua"], 2)
        self.assertIn("1 sản phẩm nữa", r["ghi_chu"])

    def test_nganh_hang_sai_thi_liet_ke_lua_chon_hop_le(self):
        with self.assertRaises(ToolError) as ctx:
            self.tools["search_products"].call(category="tulanh")
        self.assertIn("may-lanh", str(ctx.exception))

    def test_thuong_hieu_sai_thi_liet_ke_thuong_hieu_co_that(self):
        with self.assertRaises(ToolError) as ctx:
            self.tools["search_products"].call(category="may-lanh", brand="Panasonic")
        self.assertIn("Daikin", str(ctx.exception))

    def test_truong_spec_sai_thi_liet_ke_truong_co_that(self):
        with self.assertRaises(ToolError) as ctx:
            self.tools["search_products"].call(
                category="may-lanh",
                spec_filters=[{"field": "congsuat", "op": "eq", "value": 1.5}])
        self.assertIn("cong_suat_hp", str(ctx.exception))

    def test_khoang_gia_nguoc_thi_bao_loi(self):
        with self.assertRaises(ToolError):
            self.tools["search_products"].call(price_min=10, price_max=5)

    def test_spec_filters_sai_dang_thi_chi_ra_dang_dung(self):
        with self.assertRaises(ToolError) as ctx:
            self.tools["search_products"].call(spec_filters=[{"cong_suat_hp": 1.5}])
        self.assertIn("field", str(ctx.exception))

    def test_limit_bi_chan_tran(self):
        r = self.tools["search_products"].call(limit=999)
        self.assertLessEqual(r["hien_thi"], 20)


class TestCompareSpecs(ToolTestCase):
    def test_danh_dau_dong_khac_nhau(self):
        r = self.tools["compare_specs"].call(skus=["ML-DAI-1", "ML-DAI-2"])
        rows = {row["thong_so"]: row for row in r["bang_so_sanh"]}
        self.assertTrue(rows["cong_suat_hp"]["khac_nhau"])
        self.assertFalse(rows["inverter"]["khac_nhau"])
        self.assertEqual(r["chenh_lech_gia"], 4_000_000)

    def test_canh_bao_khi_khac_nganh_hang(self):
        r = self.tools["compare_specs"].call(skus=["ML-DAI-1", "TL-LG-1"])
        self.assertTrue(r["khac_nganh_hang"])
        self.assertIn("không so sánh trực tiếp", r["ghi_chu"])

    def test_mot_san_pham_thi_bao_loi(self):
        with self.assertRaises(ToolError):
            self.tools["compare_specs"].call(skus=["ML-DAI-1"])

    def test_sku_khong_ton_tai_thi_chi_duong_sang_search(self):
        with self.assertRaises(ToolError) as ctx:
            self.tools["compare_specs"].call(skus=["ML-DAI-1", "KHONG-CO"])
        msg = str(ctx.exception)
        self.assertIn("KHONG-CO", msg)
        self.assertIn("search_products", msg)


class TestSearchManual(ToolTestCase):
    def test_tu_thu_hep_dung_nganh_hang(self):
        """E5 co o ca hai tai lieu voi y nghia khac nhau."""
        r = self.tools["search_manual"].call(query="máy lạnh Daikin báo E5", k=1)
        self.assertEqual(r["doan_trich"][0]["chunk_id"], "may-lanh-daikin#err-e5")
        self.assertEqual(r["pham_vi"]["category"], "may-lanh")

        r = self.tools["search_manual"].call(query="máy giặt Aqua báo E5", k=1)
        self.assertEqual(r["doan_trich"][0]["chunk_id"], "may-giat-aqua#err-e5")

    def test_bao_cao_dung_pham_vi_da_dung(self):
        r = self.tools["search_manual"].call(query="máy lạnh Daikin báo E5", k=1)
        self.assertTrue(r["pham_vi"]["tu_suy_ra"])
        r = self.tools["search_manual"].call(query="báo E5", category="may-lanh", k=1)
        self.assertFalse(r["pham_vi"]["tu_suy_ra"])

    def test_nhac_dan_nguon_va_khong_suy_doan(self):
        r = self.tools["search_manual"].call(query="bảo hành", k=1)
        self.assertIn("chunk_id", r["ghi_chu"])
        self.assertIn("không có thông tin", r["ghi_chu"])

    def test_query_rong_thi_bao_loi(self):
        with self.assertRaises(ToolError):
            self.tools["search_manual"].call(query="   ")

    def test_brand_khong_co_tai_lieu_thi_liet_ke(self):
        with self.assertRaises(ToolError) as ctx:
            self.tools["search_manual"].call(query="lỗi E5", brand="Toshiba")
        self.assertIn("Daikin", str(ctx.exception))


class TestToolSchemas(ToolTestCase):
    def test_schema_hop_le(self):
        for name, spec in self.tools.items():
            with self.subTest(tool=name):
                s = spec.as_openai_schema()
                self.assertEqual(s["function"]["name"], name)
                self.assertEqual(s["function"]["parameters"]["type"], "object")
                self.assertTrue(s["function"]["description"].strip())

    def test_mo_ta_search_products_liet_ke_truong_spec(self):
        """Khong co phan nay model se doan ten truong va doan sai."""
        desc = self.tools["search_products"].description
        self.assertIn("cong_suat_hp", desc)
        self.assertIn("dung_tich_lit", desc)

    def test_mo_ta_search_manual_canh_bao_ma_loi_trung_nhau(self):
        desc = self.tools["search_manual"].description
        self.assertIn("E5", desc)


if __name__ == "__main__":
    unittest.main()
