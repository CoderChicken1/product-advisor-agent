#!/usr/bin/env python3
"""Sinh catalog san pham mo phong + tai lieu huong dan.

Du lieu MO PHONG nhung spec dung ve mat ky thuat (chip, dung luong,
cong suat, gia theo phan khuc that o VN). Loader doc CSV nen sau nay
thay bang du lieu that chi can doi file.

Deterministic: cung seed -> cung output, de eval so sanh duoc giua
cac lan chay.

    python3 scripts/gen_catalog.py            # mac dinh 400 SKU
    python3 scripts/gen_catalog.py --n 600
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
MANUALS = RAW / "manuals"

SEED = 20261121

# --------------------------------------------------------------------
# Cau hinh theo nganh hang
# --------------------------------------------------------------------

PHONE_CHIPS = [
    ("Snapdragon 8 Gen 3", "cao"), ("Snapdragon 7s Gen 2", "trung"),
    ("Dimensity 9300", "cao"), ("Dimensity 7050", "trung"),
    ("Dimensity 6100+", "thap"), ("Helio G99", "thap"),
    ("Exynos 1480", "trung"), ("A17 Pro", "cao"), ("A16 Bionic", "cao"),
]

CATEGORIES: dict[str, dict] = {
    "dien-thoai": {
        "label": "Điện thoại",
        "brands": ["Samsung", "Xiaomi", "OPPO", "realme", "vivo", "Apple", "TECNO", "Honor"],
        # (ten dong may, phan khuc). Phan khuc KHONG duoc random:
        # neu random, iPhone co the roi vao nhom pho thong va ra gia 5 trieu.
        "series": {
            "Samsung": [("Galaxy A16", "thap"), ("Galaxy A26", "thap"), ("Galaxy A36", "trung"),
                        ("Galaxy A56", "trung"), ("Galaxy S24 FE", "cao")],
            "Xiaomi": [("Redmi Note 14", "thap"), ("Redmi Note 14 Pro", "trung"),
                       ("Redmi 14C", "thap"), ("POCO X6", "trung")],
            "OPPO": [("Reno12 F", "trung"), ("Reno12", "trung"), ("A3", "thap"), ("A60", "thap")],
            "realme": [("realme 13", "trung"), ("realme 13 Pro", "trung"),
                       ("realme C65", "thap"), ("realme Note 60", "thap")],
            "vivo": [("V40 Lite", "trung"), ("Y28", "thap"), ("Y18", "thap"), ("V40e", "trung")],
            "Apple": [("iPhone 14", "cao"), ("iPhone 15", "cao"),
                      ("iPhone 16", "cao"), ("iPhone 16 Pro", "cao")],
            "TECNO": [("Camon 30", "thap"), ("Spark 20", "thap"), ("Pova 6", "thap")],
            "Honor": [("X7c", "thap"), ("X8b", "thap"), ("200 Lite", "trung")],
        },
        "price": (3_290_000, 32_990_000),
    },
    "laptop": {
        "label": "Laptop",
        "brands": ["ASUS", "Acer", "Lenovo", "HP", "Dell", "MSI", "Apple"],
        "series": {
            "ASUS": [("Vivobook 15", "thap"), ("Zenbook 14", "cao"),
                     ("TUF Gaming F15", "trung"), ("Vivobook Go 14", "thap")],
            "Acer": [("Aspire 3", "thap"), ("Aspire 5", "trung"),
                     ("Nitro V15", "trung"), ("Swift Go 14", "trung")],
            "Lenovo": [("IdeaPad Slim 3", "thap"), ("ThinkBook 14", "trung"),
                       ("LOQ 15", "trung"), ("Yoga Slim 7", "cao")],
            "HP": [("15s", "thap"), ("Pavilion 14", "trung"),
                   ("Victus 16", "trung"), ("ProBook 450", "trung")],
            "Dell": [("Inspiron 15", "thap"), ("Vostro 3520", "thap"),
                     ("XPS 13", "cao"), ("G15", "trung")],
            "MSI": [("Modern 14", "thap"), ("Thin 15", "trung"), ("Katana 15", "cao")],
            "Apple": [("MacBook Air M2", "cao"), ("MacBook Air M3", "cao"),
                      ("MacBook Pro M3", "cao")],
        },
        "price": (9_990_000, 45_990_000),
    },
    # Tu day tro xuong, ten model MA HOA dung luong (TCL 43P635 = 43 inch,
    # Midea MSAGII-18 = 18000 BTU = 2.0 HP). Nen series khai bao kem dung
    # luong, va spec phai lay theo do - khong duoc random doc lap, neu
    # khong se ra nhung dong tu mau thuan voi chinh ten no.
    "tivi": {
        "label": "Tivi",
        "brands": ["Samsung", "LG", "Sony", "TCL", "Xiaomi", "Casper", "Coocaa"],
        "series": {
            "Samsung": [("Crystal UHD DU7000", None), ("QLED Q60D", None), ("Neo QLED QN85D", None)],
            "LG": [("UHD UR7550", None), ("QNED80", None), ("OLED B4", None)],
            "Sony": [("Bravia KD-75X75K", 75), ("Bravia K-65S30", 65), ("Bravia XR X90L", None)],
            "TCL": [("43P635", 43), ("55C645", 55), ("65C755", 65)],
            "Xiaomi": [("A Pro 43", 43), ("A Pro 55", 55), ("S Mini LED 65", 65)],
            "Casper": [("43FG5200", 43), ("55UG6100", 55)],
            "Coocaa": [("43S3U", 43), ("50S6G Pro", 50)],
        },
    },
    "tu-lanh": {
        "label": "Tủ lạnh",
        "brands": ["Panasonic", "Toshiba", "Samsung", "LG", "Aqua", "Sharp", "Casper", "Electrolux"],
        "series": {
            "Panasonic": [("NR-BA190", 190), ("NR-TV261", 261), ("NR-BX421", 421)],
            "Toshiba": [("GR-RT303", 303), ("GR-RS600", 600), ("GR-RF610", 610)],
            "Samsung": [("RT19M300", 190), ("RT29K5532", 290), ("RF48A4010", 480)],
            "LG": [("GN-M332", 332), ("GN-D372", 372), ("GR-B256", 256)],
            "Aqua": [("AQR-T239", 239), ("AQR-IG338", 338), ("AQR-M466", 466)],
            "Sharp": [("SJ-X176E", 176), ("SJ-XP382AE", 382), ("SJ-FX631V", 631)],
            "Casper": [("RT-230VG", 230), ("RM-400VT", 400)],
            "Electrolux": [("ETB3400K", 340), ("EBB3702K", 370), ("EQE4900A", 490)],
        },
    },
    "may-giat": {
        "label": "Máy giặt",
        "brands": ["Panasonic", "Toshiba", "Samsung", "LG", "Aqua", "Electrolux", "Casper"],
        "series": {
            "Panasonic": [("NA-F90A9", 9.0), ("NA-FD10AR1", 10.0), ("NA-V10FC1", 10.0)],
            "Toshiba": [("AW-M1000", 10.0), ("AW-DUM1300", 13.0), ("TW-BK105", 9.5)],
            "Samsung": [("WA90CG4545", 9.0), ("WW90T3040", 9.0), ("WD95T754", 9.5)],
            "LG": [("T2108VSPM2", 8.0), ("FV1409S4W", 9.0), ("TV2409DV3B", 9.0)],
            "Aqua": [("AQW-FR100", 10.0), ("AQD-A1000G", 10.0), ("AQW-U91CT", 9.0)],
            "Electrolux": [("EWF9024D3WB", 9.0), ("EWF8024D3WB", 8.0), ("EWT8074N5WA", 8.0)],
            "Casper": [("WT-85NG1", 8.5), ("WF-95I140BGB", 9.5)],
        },
    },
    "may-lanh": {
        "label": "Máy lạnh",
        "brands": ["Daikin", "Panasonic", "LG", "Casper", "Samsung", "Toshiba", "Gree", "Midea"],
        "series": {
            "Daikin": [("FTKB25", 1.0), ("FTKY35", 1.5), ("FTKZ50", 2.0), ("FTKZ60", 2.5)],
            "Panasonic": [("CU/CS-N9ZKH", 1.0), ("CU/CS-PU12", 1.5), ("CU/CS-XPU18", 2.0)],
            "LG": [("V10WIN1", 1.0), ("V13API1", 1.5), ("V18API1", 2.0), ("V24API1", 2.5)],
            "Casper": [("SC-09FS33", 1.0), ("TC-12IS35", 1.5), ("GC-18IS33", 2.0)],
            "Samsung": [("AR10TYHQ", 1.0), ("AR13TYH", 1.5), ("AR18TYH", 2.0)],
            "Toshiba": [("RAS-H10", 1.0), ("RAS-H13", 1.5), ("RAS-H18", 2.0)],
            "Gree": [("GWC09", 1.0), ("GWC12", 1.5), ("GWC18", 2.0), ("GWC24", 2.5)],
            "Midea": [("MSAGII-10", 1.0), ("MSAGII-13", 1.5), ("MSAGII-18", 2.0), ("MSAGII-24", 2.5)],
        },
    },
}

# Nganh hang ma ten model khong mang dung luong -> series la list[str]
FREEFORM_CATS = {"dien-thoai", "laptop"}


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFD", text)
    ascii_text = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    out = "".join(c if c.isalnum() else "-" for c in ascii_text.upper())
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


def round_price(value: int) -> int:
    """Lam tron ve dang gia ban le VN: ...90.000 hoac ...50.000."""
    return int(round(value / 10_000) * 10_000) - 10_000


# He so thuong hieu: cung cau hinh, Daikin dat hon Midea.
BRAND_FACTOR = {
    "Apple": 1.35, "Sony": 1.28, "Daikin": 1.25, "Dell": 1.12, "Panasonic": 1.12,
    "Samsung": 1.05, "LG": 1.05, "MSI": 1.02, "Toshiba": 1.00, "ASUS": 1.00,
    "HP": 0.98, "Sharp": 0.97, "Lenovo": 0.96, "Electrolux": 0.95, "Acer": 0.92,
    "Xiaomi": 0.90, "OPPO": 0.90, "realme": 0.88, "Honor": 0.88, "vivo": 0.88,
    "Aqua": 0.85, "TCL": 0.85, "Gree": 0.82, "Casper": 0.80, "TECNO": 0.80,
    "Midea": 0.78, "Coocaa": 0.78,
}


def _interp(table: dict[float, float], key: float) -> float:
    """Noi suy tuyen tinh theo bang moc (dung luong -> gia)."""
    keys = sorted(table)
    if key <= keys[0]:
        return table[keys[0]]
    if key >= keys[-1]:
        return table[keys[-1]]
    for lo, hi in zip(keys, keys[1:]):
        if lo <= key <= hi:
            ratio = (key - lo) / (hi - lo)
            return table[lo] + (table[hi] - table[lo]) * ratio
    return table[keys[-1]]


def price_of(cat: str, specs: dict, tier: str, brand: str) -> float:
    """Gia suy ra TU SPEC, khong phai tu phan khuc.

    Neu tinh theo phan khuc, se ra nhung dong vo ly kieu
    "may lanh 1.0 HP gia 12.9 trieu". Agent tu van theo ngan sach
    doc phai du lieu nhu vay thi moi so sanh deu sai.
    """
    M = 1_000_000.0
    if cat == "dien-thoai":
        base = {"thap": 3.6, "trung": 8.0, "cao": 17.5}[tier] * M
        base += (specs["bo_nho_gb"] / 128.0 - 1) * 1.2 * M
        base += (specs["sac_nhanh_w"] / 100.0) * 0.8 * M
    elif cat == "laptop":
        base = {"thap": 12.5, "trung": 18.5, "cao": 28.0}[tier] * M
        base += (specs["ram_gb"] - 8) * 0.85 * M
        base += (specs["ssd_gb"] - 512) / 512.0 * 2.0 * M
        gpu = specs["card_do_hoa"]
        base += 4.5 * M if "4060" in gpu else 3.0 * M if "4050" in gpu else 1.2 * M if "2050" in gpu else 0
    elif cat == "tivi":
        base = _interp({32: 4.5, 43: 7.0, 50: 9.2, 55: 12.0, 65: 18.0, 75: 26.0},
                       specs["kich_thuoc_inch"]) * M
        panel = specs["cong_nghe_tam_nen"]
        base *= {"LED": 1.0, "QLED": 1.22, "Mini LED": 1.6, "OLED": 2.0}[panel]
        if specs["tan_so_quet_hz"] >= 100:
            base *= 1.12
    elif cat == "tu-lanh":
        base = _interp({90: 4.3, 150: 5.2, 180: 6.3, 230: 7.6, 280: 9.5,
                        320: 11.5, 400: 16.0, 460: 20.5, 530: 26.0, 600: 33.0},
                       specs["dung_tich_lit"]) * M
        if specs["inverter"]:
            base *= 1.08
        if specs["kieu_cua"] in ("Side by Side", "Multi Door", "4 cửa"):
            base *= 1.15
    elif cat == "may-giat":
        base = _interp({7.0: 4.8, 8.0: 5.6, 8.5: 6.5, 9.0: 7.4, 9.5: 8.4,
                        10.0: 10.0, 11.0: 13.0, 12.0: 16.0},
                       specs["khoi_luong_giat_kg"]) * M
        if specs["kieu_may"] == "Cửa trước":
            base *= 1.25
        if specs["inverter"]:
            base *= 1.10
        if specs.get("co_say"):
            base *= 1.55
    else:  # may-lanh
        base = _interp({1.0: 7.3, 1.5: 10.5, 2.0: 15.5, 2.5: 19.5},
                       specs["cong_suat_hp"]) * M
        if specs["inverter"]:
            base *= 1.18
    return base * BRAND_FACTOR.get(brand, 1.0)


def gen_specs(rng: random.Random, cat: str, tier: str, forced: float | None = None) -> dict:
    """`forced` la dung luong lay tu ten model (inch / lit / kg / HP).

    Khi co, spec PHAI theo no - de khong sinh ra "MSAGII-18 1.0 HP".
    """
    if cat == "dien-thoai":
        chips = [c for c, t in PHONE_CHIPS if t == tier] or [PHONE_CHIPS[0][0]]
        return {
            "chip": rng.choice(chips),
            "ram_gb": rng.choice({"thap": [4, 6], "trung": [6, 8], "cao": [8, 12]}[tier]),
            "bo_nho_gb": rng.choice({"thap": [64, 128], "trung": [128, 256], "cao": [256, 512]}[tier]),
            "man_hinh_inch": rng.choice([6.1, 6.4, 6.6, 6.7, 6.78]),
            "tan_so_quet_hz": rng.choice({"thap": [60, 90], "trung": [90, 120], "cao": [120]}[tier]),
            "pin_mah": rng.choice([4500, 5000, 5000, 5500, 6000]),
            "sac_nhanh_w": rng.choice({"thap": [10, 18], "trung": [33, 45], "cao": [67, 80, 100]}[tier]),
            "camera_chinh_mp": rng.choice({"thap": [13, 50], "trung": [50], "cao": [50, 108, 200]}[tier]),
            "ho_tro_5g": tier != "thap" or rng.random() < 0.4,
        }
    if cat == "laptop":
        return {
            "cpu": rng.choice({
                "thap": ["Intel Core i3-1215U", "AMD Ryzen 3 7320U", "Intel Core i5-1235U"],
                "trung": ["Intel Core i5-13420H", "AMD Ryzen 5 7535HS", "Intel Core 5 120U"],
                "cao": ["Intel Core i7-13620H", "AMD Ryzen 7 8845HS", "Apple M3"],
            }[tier]),
            "ram_gb": rng.choice({"thap": [8], "trung": [8, 16], "cao": [16, 32]}[tier]),
            "ssd_gb": rng.choice({"thap": [256, 512], "trung": [512], "cao": [512, 1024]}[tier]),
            "man_hinh_inch": rng.choice([13.6, 14.0, 15.6, 16.0]),
            "tan_so_quet_hz": rng.choice({"thap": [60], "trung": [60, 120], "cao": [120, 144, 165]}[tier]),
            "card_do_hoa": rng.choice({
                "thap": ["Intel UHD Graphics", "AMD Radeon Graphics"],
                "trung": ["Intel Iris Xe", "NVIDIA RTX 2050"],
                "cao": ["NVIDIA RTX 4050", "NVIDIA RTX 4060", "Apple GPU 10 nhân"],
            }[tier]),
            "trong_luong_kg": round(rng.uniform(1.2, 2.4), 2),
        }
    if cat == "tivi":
        size = int(forced) if forced else rng.choice(
            {"thap": [32, 43], "trung": [43, 50, 55], "cao": [55, 65, 75]}[tier])
        panel = rng.choice({
            "thap": ["LED"], "trung": ["LED", "QLED"], "cao": ["QLED", "OLED", "Mini LED"],
        }[tier])
        if size <= 32:                      # khong co tivi 32 inch OLED tren thi truong
            panel = "LED"
        return {
            "kich_thuoc_inch": size,
            "do_phan_giai": "HD" if size <= 32 else "4K",
            "cong_nghe_tam_nen": panel,
            "tan_so_quet_hz": rng.choice({"thap": [50, 60], "trung": [60], "cao": [100, 120]}[tier]),
            "he_dieu_hanh": rng.choice(["Tizen", "webOS", "Google TV", "Coolita"]),
            "ho_tro_hdr": tier != "thap" and size > 32,
            "so_cong_hdmi": rng.choice([2, 3, 3, 4]),
        }
    if cat == "tu-lanh":
        lit = int(forced) if forced else rng.choice(
            {"thap": [90, 150, 180], "trung": [230, 280, 320], "cao": [400, 460, 530, 600]}[tier])
        # Kieu cua suy ra tu dung tich: khong co tu 180 lit Side by Side
        if lit < 200:
            kieu = rng.choice(["1 cửa", "2 cửa"])
        elif lit < 400:
            kieu = rng.choice(["2 cửa", "ngăn đá dưới"])
        else:
            kieu = rng.choice(["Side by Side", "Multi Door", "4 cửa"])
        return {
            "dung_tich_lit": lit,
            "kieu_cua": kieu,
            "cong_nghe_lam_lanh": rng.choice(["Làm lạnh trực tiếp", "Làm lạnh đa chiều", "Làm lạnh kép"]),
            "inverter": tier != "thap" and lit >= 180,
            "dien_nang_kwh_nam": int(round((120 + lit * 0.55) / 10) * 10),
        }
    if cat == "may-giat":
        kg = float(forced) if forced else rng.choice(
            {"thap": [7.0, 8.0], "trung": [8.5, 9.0, 9.5], "cao": [10.0, 11.0, 12.0]}[tier])
        kieu = rng.choice(["Cửa trên", "Cửa trước"]) if kg >= 9 else "Cửa trên"
        return {
            "khoi_luong_giat_kg": kg,
            "kieu_may": kieu,
            # May cua truoc vat nhanh hon may cua tren
            "toc_do_vat_rpm": rng.choice([1000, 1200, 1400]) if kieu == "Cửa trước"
                              else rng.choice([700, 800, 850]),
            "inverter": tier != "thap",
            "co_say": kieu == "Cửa trước" and tier == "cao" and rng.random() < 0.5,
            "so_chuong_trinh_giat": rng.choice([8, 10, 12, 14, 16]),
        }
    # may-lanh
    hp = float(forced) if forced else rng.choice(
        {"thap": [1.0], "trung": [1.0, 1.5], "cao": [1.5, 2.0, 2.5]}[tier])
    return {
        "cong_suat_hp": hp,
        "inverter": hp >= 1.5 or rng.random() < 0.6,
        "dien_tich_phu_hop_m2": {1.0: "dưới 15", 1.5: "15 - 20", 2.0: "20 - 30", 2.5: "30 - 40"}[hp],
        "cong_nghe_loc": rng.choice(["Lọc bụi PM2.5", "Kháng khuẩn", "Lọc bụi + khử mùi", "Ion"]),
        "do_on_db": rng.choice([19, 21, 24, 27, 30]),
        "moi_chat_lanh": rng.choice(["R32", "R32", "R410A"]),
    }


PHONE_COLORS = ["Đen", "Xanh", "Bạc"]
FRIDGE_COLORS = ["Bạc", "Đen", "Xám"]
WASHER_COLORS = ["Trắng", "Xám", "Đen"]

STORAGE_BY_TIER = {"thap": [64, 128], "trung": [128, 256], "cao": [256, 512]}
RAMSSD_BY_TIER = {
    "thap": [(8, 256), (8, 512)],
    "trung": [(8, 512), (16, 512)],
    "cao": [(16, 512), (16, 1024), (32, 1024)],
}

TIER_LABEL = {"thap": "phổ thông", "trung": "tầm trung", "cao": "cao cấp"}


def tier_from_capacity(cat: str, cap: float) -> str:
    """Phan khuc suy ra tu dung luong, khong random.

    Mot model cu the chi thuoc MOT phan khuc; neu random thi cung mot
    ten model co the vua la pho thong vua la cao cap.
    """
    bands = {
        "tivi": (43, 55), "tu-lanh": (200, 400),
        "may-giat": (8.5, 10.0), "may-lanh": (1.0, 1.5),
    }[cat]
    return "thap" if cap <= bands[0] else "trung" if cap <= bands[1] else "cao"


def build_variants(rng: random.Random, cat: str, brand: str, series: str,
                   forced: float | None,
                   series_tier: str | None = None) -> list[tuple[str, str, float | None, dict]]:
    """Tra ve list (tier, nhan_bien_the, dung_luong, spec_ghi_de).

    Moi bien the la mot SKU rieng - dung nhu catalog ban le that:
    cung model, khac dung luong / mau / loai.
    """
    out: list[tuple[str, str, float | None, dict]] = []
    if cat == "dien-thoai":
        tier = series_tier or "trung"
        for storage in STORAGE_BY_TIER[tier]:
            for color in rng.sample(PHONE_COLORS, k=2):
                out.append((tier, f"{storage}GB {color}", None,
                            {"bo_nho_gb": storage, "mau_sac": color}))
    elif cat == "laptop":
        tier = series_tier or "trung"
        for ram, ssd in RAMSSD_BY_TIER[tier]:
            out.append((tier, f"{ram}GB/{ssd}GB", None, {"ram_gb": ram, "ssd_gb": ssd}))
    elif cat == "tivi":
        sizes = [forced] if forced else [43, 50, 55, 65, 75]
        for size in sizes:
            out.append((tier_from_capacity(cat, size), f"{int(size)} inch", size, {}))
    elif cat == "tu-lanh":
        for color in FRIDGE_COLORS:
            out.append((tier_from_capacity(cat, forced), f"{int(forced)} lít {color}",
                        forced, {"mau_sac": color}))
    elif cat == "may-giat":
        for color in WASHER_COLORS:
            out.append((tier_from_capacity(cat, forced), f"{forced} kg {color}",
                        forced, {"mau_sac": color}))
    else:  # may-lanh: 1 chieu (chi lam lanh) vs 2 chieu (co suoi)
        for mode in ["1 chiều", "2 chiều"]:
            out.append((tier_from_capacity(cat, forced), f"{forced} HP {mode}",
                        forced, {"che_do": mode}))
    return out


def gen_products(n: int) -> list[dict]:
    rng = random.Random(SEED)
    pools: dict[str, list[dict]] = {}

    for cat, conf in CATEGORIES.items():
        rows: list[dict] = []
        seen: set[str] = set()
        for brand in conf["brands"]:
            for entry in conf["series"][brand]:
                if cat in FREEFORM_CATS:
                    series, series_tier, forced = entry[0], entry[1], None
                else:
                    series, series_tier = entry[0], None
                    forced = entry[1]
                for tier, variant, cap, overrides in build_variants(
                        rng, cat, brand, series, forced, series_tier):
                    specs = gen_specs(rng, cat, tier, cap)
                    specs.update(overrides)
                    sku = (f"{slugify(cat)[:2]}-{slugify(brand)[:3]}"
                           f"-{slugify(series)[:10]}-{slugify(variant)[:10]}")
                    if sku in seen:
                        continue
                    seen.add(sku)

                    name = f"{conf['label']} {brand} {series} {variant}"
                    price = round_price(int(price_of(cat, specs, tier, brand) * rng.uniform(0.96, 1.06)))
                    desc = (
                        f"{name}. Thương hiệu {brand}, phân khúc {TIER_LABEL[tier]}. "
                        + ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in list(specs.items())[:4])
                        + "."
                    )
                    rows.append({
                        "sku": sku, "name": name, "brand": brand, "category": cat,
                        "price": price, "specs": json.dumps(specs, ensure_ascii=False),
                        "description": desc,
                    })
        rng.shuffle(rows)
        pools[cat] = rows

    total_available = sum(len(v) for v in pools.values())
    if n > total_available:
        raise SystemExit(
            f"Chi sinh duoc toi da {total_available} SKU voi bo series hien tai "
            f"(yeu cau {n}). Them series trong CATEGORIES hoac giam --n."
        )

    # Lay vong tron de cac nganh hang can bang
    picked: list[dict] = []
    cats = list(pools)
    idx = {c: 0 for c in cats}
    while len(picked) < n:
        for cat in cats:
            if len(picked) >= n:
                break
            if idx[cat] < len(pools[cat]):
                picked.append(pools[cat][idx[cat]])
                idx[cat] += 1
    picked.sort(key=lambda r: r["sku"])
    return picked


# --------------------------------------------------------------------
# Tai lieu huong dan - nguon ground truth cho eval (sp-03)
#
# Moi tai lieu chua SU KIEN CU THE, KIEM CHUNG DUOC (ma loi, chu ky
# bao duong, dieu kien bao hanh). Cau hoi eval se nham vao day, nen
# ground truth khong mo ho.
# --------------------------------------------------------------------

MANUAL_SPECS = [
    {
        "slug": "may-giat-cua-truoc",
        "title": "Hướng dẫn sử dụng máy giặt cửa trước",
        "category": "may-giat",
        "errors": [
            ("E10", "Máy không cấp đủ nước trong 4 phút", "Kiểm tra van nước, lưới lọc đầu cấp bị nghẹt"),
            ("E20", "Không xả hết nước sau 5 phút", "Vệ sinh bộ lọc xả ở góc dưới bên phải máy"),
            ("E40", "Cửa máy chưa đóng chặt", "Đóng lại cửa, kiểm tra quần áo kẹt ở gioăng"),
            ("UE", "Lồng giặt lệch tải", "Dàn đều quần áo, không giặt một món nặng đơn lẻ"),
        ],
        "maintenance": [("Vệ sinh bộ lọc xả", "1 tháng/lần"),
                        ("Chạy chu trình vệ sinh lồng", "2 tháng/lần"),
                        ("Lau gioăng cao su cửa", "1 tuần/lần")],
        "warranty_years": 2, "motor_warranty_years": 10,
    },
    {
        "slug": "may-lanh-treo-tuong",
        "title": "Hướng dẫn sử dụng và bảo dưỡng máy lạnh treo tường",
        "category": "may-lanh",
        "errors": [
            ("F1", "Cảm biến nhiệt độ dàn lạnh lỗi", "Gọi kỹ thuật, không tự tháo dàn"),
            ("E5", "Quá dòng máy nén", "Kiểm tra điện áp nguồn, phải trong khoảng 198V - 242V"),
            ("H6", "Quạt dàn lạnh không quay", "Kiểm tra vật cản ở cánh quạt"),
            ("P4", "Lỗi cảm biến nhiệt máy nén", "Ngắt điện 10 phút rồi khởi động lại; còn báo thì gọi bảo hành"),
        ],
        "maintenance": [("Vệ sinh lưới lọc bụi", "2 tuần/lần"),
                        ("Vệ sinh dàn nóng và dàn lạnh", "6 tháng/lần"),
                        ("Kiểm tra gas", "12 tháng/lần")],
        "warranty_years": 2, "motor_warranty_years": 10,
    },
    {
        "slug": "tu-lanh-inverter",
        "title": "Hướng dẫn sử dụng tủ lạnh Inverter",
        "category": "tu-lanh",
        "errors": [
            ("E1", "Cảm biến ngăn mát lỗi", "Gọi kỹ thuật kiểm tra board"),
            ("E2", "Cảm biến xả đá lỗi", "Rút điện 30 phút, cắm lại"),
            ("EF", "Quạt dàn lạnh không chạy", "Kiểm tra đá bám quanh quạt, xả đá thủ công"),
        ],
        "maintenance": [("Vệ sinh gioăng cửa", "1 tháng/lần"),
                        ("Vệ sinh dàn nóng phía sau", "6 tháng/lần"),
                        ("Xả tuyết thủ công (tủ 1 cửa)", "1 tháng/lần")],
        "warranty_years": 2, "motor_warranty_years": 12,
    },
    {
        "slug": "tivi-thong-minh",
        "title": "Hướng dẫn cài đặt tivi thông minh",
        "category": "tivi",
        "errors": [
            ("NO-SIGNAL", "Không có tín hiệu đầu vào", "Kiểm tra đúng cổng HDMI đang chọn"),
            ("WIFI-01", "Không kết nối được Wi-Fi", "Tivi chỉ bắt băng tần 2.4GHz ở một số model, kiểm tra router"),
        ],
        "maintenance": [("Lau màn hình bằng khăn microfiber khô", "1 tuần/lần"),
                        ("Cập nhật phần mềm", "3 tháng/lần")],
        "warranty_years": 2, "motor_warranty_years": 0,
    },
    {
        "slug": "dien-thoai-pin-sac",
        "title": "Hướng dẫn chăm sóc pin và sạc điện thoại",
        "category": "dien-thoai",
        "errors": [
            ("SẠC-CHẬM", "Máy sạc chậm hơn bình thường", "Dùng đúng củ sạc kèm máy, kiểm tra cổng sạc bám bụi"),
            ("NÓNG", "Máy nóng khi sạc", "Tháo ốp lưng, không vừa sạc vừa chơi game nặng"),
        ],
        "maintenance": [("Hiệu chỉnh pin (xả về 5% rồi sạc đầy)", "3 tháng/lần"),
                        ("Vệ sinh cổng sạc", "1 tháng/lần")],
        "warranty_years": 1, "motor_warranty_years": 0,
    },
    {
        "slug": "laptop-ve-sinh",
        "title": "Hướng dẫn vệ sinh và bảo dưỡng laptop",
        "category": "laptop",
        "errors": [
            ("QUẠT-ỒN", "Quạt kêu to bất thường", "Vệ sinh khe tản nhiệt, thay keo tản nhiệt nếu máy trên 2 năm"),
            ("KHÔNG-SẠC", "Cắm sạc nhưng không vào pin", "Kiểm tra adapter, thử cổng sạc khác nếu máy có 2 cổng"),
        ],
        "maintenance": [("Vệ sinh khe tản nhiệt", "6 tháng/lần"),
                        ("Thay keo tản nhiệt", "24 tháng/lần"),
                        ("Kiểm tra sức khỏe pin", "6 tháng/lần")],
        "warranty_years": 2, "motor_warranty_years": 0,
    },
]


def render_manual(spec: dict) -> str:
    lines = [
        f"# {spec['title']}", "",
        f"Tài liệu áp dụng cho nhóm sản phẩm: **{CATEGORIES[spec['category']]['label']}**.",
        "Phiên bản tài liệu: v1. Cập nhật: 11/2026.", "",
        "## 1. Trước khi sử dụng", "",
        "Đọc kỹ hướng dẫn trước khi vận hành lần đầu. Kiểm tra sản phẩm không",
        "có vết móp, nứt phát sinh trong quá trình vận chuyển. Giữ lại hộp và",
        "phiếu bảo hành trong suốt thời gian còn bảo hành.", "",
        "## 2. Bảng mã lỗi thường gặp", "",
        "| Mã lỗi | Ý nghĩa | Cách xử lý |",
        "| --- | --- | --- |",
    ]
    for code, meaning, fix in spec["errors"]:
        lines.append(f"| `{code}` | {meaning} | {fix} |")
    lines += ["", "## 3. Lịch bảo dưỡng định kỳ", "",
              "| Hạng mục | Tần suất |", "| --- | --- |"]
    for item, freq in spec["maintenance"]:
        lines.append(f"| {item} | {freq} |")

    lines += [
        "", "## 4. Điều kiện bảo hành", "",
        f"Thời gian bảo hành chính hãng: **{spec['warranty_years']} năm** kể từ ngày mua,",
        "tính theo hóa đơn hoặc tem bảo hành dán trên thân máy.",
    ]
    if spec["motor_warranty_years"]:
        lines.append(
            f"Riêng động cơ và máy nén được bảo hành **{spec['motor_warranty_years']} năm**."
        )
    lines += [
        "", "Bảo hành **không áp dụng** trong các trường hợp sau:", "",
        "- Tem bảo hành bị rách, tẩy xóa hoặc không còn đọc được số sê-ri.",
        "- Sản phẩm bị ngập nước, cháy nổ do chập điện ngoài sản phẩm.",
        "- Tự ý tháo máy hoặc sửa chữa tại đơn vị không được ủy quyền.",
        "- Hư hỏng do thiên tai, côn trùng, chuột cắn dây.",
        "", "## 5. Liên hệ hỗ trợ", "",
        "Tổng đài hỗ trợ kỹ thuật hoạt động 08:00 - 21:30 tất cả các ngày trong tuần.",
        "Thời gian tiếp nhận và phản hồi yêu cầu bảo hành tối đa 48 giờ làm việc.", "",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400, help="so luong SKU")
    args = ap.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    MANUALS.mkdir(parents=True, exist_ok=True)

    products = gen_products(args.n)
    out_csv = RAW / "products.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["sku", "name", "brand", "category", "price", "specs", "description"]
        )
        writer.writeheader()
        writer.writerows(products)

    for spec in MANUAL_SPECS:
        (MANUALS / f"{spec['slug']}.md").write_text(render_manual(spec), encoding="utf-8")

    by_cat: dict[str, int] = {}
    for row in products:
        by_cat[row["category"]] = by_cat.get(row["category"], 0) + 1

    print(f"✓ {out_csv.relative_to(ROOT)}  —  {len(products)} SKU")
    for cat, count in sorted(by_cat.items()):
        prices = [r["price"] for r in products if r["category"] == cat]
        print(f"    {cat:<12} {count:>4} SKU   giá {min(prices):>10,} - {max(prices):>10,} đ")
    print(f"✓ {MANUALS.relative_to(ROOT)}/  —  {len(MANUAL_SPECS)} tài liệu")
    total_errors = sum(len(s["errors"]) for s in MANUAL_SPECS)
    total_maint = sum(len(s["maintenance"]) for s in MANUAL_SPECS)
    print(f"    {total_errors} mã lỗi, {total_maint} mục bảo dưỡng  → nguồn ground truth cho sp-03")


if __name__ == "__main__":
    main()
