"""Test tang catalog va nhan dien nganh hang.

Dung unittest cua stdlib thay vi pytest de chay duoc khi chua cai
phu thuoc. Khi co .venv thi `pytest` van chay duoc file nay.
"""

import unittest

from app.catalog import (
    InMemoryCatalog,
    Product,
    detect_brand,
    detect_category,
    match_spec,
)


def P(sku, cat="may-lanh", brand="Daikin", price=10_000_000, **specs):
    return Product(sku=sku, name=f"Máy lạnh {brand} {sku}", brand=brand,
                   category=cat, price=price, specs=specs, description="")


class TestMatchSpec(unittest.TestCase):
    def test_cac_toan_tu(self):
        specs = {"hp": 1.5, "inverter": True, "chip": "Snapdragon 8 Gen 3"}
        self.assertTrue(match_spec(specs, {"hp": {"gte": 1.0}}))
        self.assertFalse(match_spec(specs, {"hp": {"gt": 1.5}}))
        self.assertTrue(match_spec(specs, {"hp": {"lte": 1.5}}))
        self.assertTrue(match_spec(specs, {"inverter": {"eq": True}}))
        self.assertTrue(match_spec(specs, {"chip": {"contains": "snapdragon"}}))
        self.assertFalse(match_spec(specs, {"chip": {"contains": "dimensity"}}))

    def test_truong_khong_ton_tai_thi_khong_khop(self):
        self.assertFalse(match_spec({"hp": 1.5}, {"dung_tich": {"gte": 1}}))

    def test_bool_khong_duoc_coi_la_so(self):
        # True == 1 trong Python; neu khong chan thi
        # {"inverter": {"gte": 1}} se khop, mot loi rat kho thay.
        self.assertFalse(match_spec({"inverter": True}, {"inverter": {"gte": 1}}))

    def test_toan_tu_sai_thi_bao_loi(self):
        with self.assertRaises(ValueError):
            match_spec({"hp": 1.5}, {"hp": {"khoang": 2}})


class TestCatalogSearch(unittest.TestCase):
    def setUp(self):
        self.cat = InMemoryCatalog([
            P("A", price=8_000_000, hp=1.0, inverter=True),
            P("B", price=12_000_000, hp=1.5, inverter=True),
            P("C", brand="Casper", price=6_000_000, hp=1.0, inverter=False),
            P("D", cat="tu-lanh", brand="LG", price=9_000_000, lit=300),
        ])

    def test_loc_theo_nganh_hang(self):
        self.assertEqual([p.sku for p in self.cat.search(category="tu-lanh")], ["D"])

    def test_loc_theo_thuong_hieu_khong_phan_biet_hoa_thuong(self):
        self.assertEqual([p.sku for p in self.cat.search(brand="casper")], ["C"])

    def test_loc_theo_gia_va_sap_xep(self):
        got = [p.sku for p in self.cat.search(price_max=9_000_000, sort="price_asc")]
        self.assertEqual(got, ["C", "A", "D"])
        got = [p.sku for p in self.cat.search(price_max=9_000_000, sort="price_desc")]
        self.assertEqual(got, ["D", "A", "C"])

    def test_limit_0_la_lay_het(self):
        self.assertEqual(len(self.cat.search(limit=0)), 4)

    def test_sort_sai_thi_bao_loi(self):
        with self.assertRaises(ValueError):
            self.cat.search(sort="gia_tang_dan")

    def test_brands_theo_nganh_hang(self):
        self.assertEqual(self.cat.brands("may-lanh"), ["Casper", "Daikin"])
        self.assertEqual(self.cat.brands(), ["Casper", "Daikin", "LG"])


class TestDetectCategory(unittest.TestCase):
    def test_tu_khoa_dai_thang_tu_khoa_ngan(self):
        # "máy giặt" phai thang "giặt"
        self.assertEqual(detect_category("máy giặt kêu to"), "may-giat")

    def test_nganh_hang_nhac_truoc_thi_thang(self):
        # Day la cau that trong eval set da tung lam routing chon sai.
        q = "Tivi Xiaomi không vào được wifi, trong khi điện thoại vẫn lướt mạng"
        self.assertEqual(detect_category(q), "tivi")

    def test_dieu_hoa_la_may_lanh(self):
        self.assertEqual(detect_category("điều hoà nhà tôi kêu"), "may-lanh")
        self.assertEqual(detect_category("điều hòa không mát"), "may-lanh")

    def test_khong_co_tu_khoa_thi_tra_None(self):
        self.assertIsNone(detect_category("bảo hành bao lâu"))


class TestDetectBrand(unittest.TestCase):
    BRANDS = ["LG", "Samsung", "Daikin", "Casper"]

    def test_tim_thay_thuong_hieu(self):
        self.assertEqual(detect_brand("máy lạnh Daikin báo E5", self.BRANDS), "Daikin")

    def test_khong_phan_biet_hoa_thuong(self):
        self.assertEqual(detect_brand("tivi samsung lỗi", self.BRANDS), "Samsung")

    def test_khong_co_thi_tra_None(self):
        self.assertIsNone(detect_brand("máy lạnh báo E5", self.BRANDS))


if __name__ == "__main__":
    unittest.main()
