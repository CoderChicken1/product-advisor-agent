"""Doc catalog va loc san pham.

Tang nay la MOT nguon su that cho viec loc. Tool `search_products`,
eval set va (sau nay) cau SQL deu phai cho ra cung ket qua tren cung
bo loc - neu khong, con so eval khong noi len dieu gi ve he thong that.

Hien doc tu CSV trong bo nho. Khi co Postgres, chi thay
`InMemoryCatalog` bang `SqlCatalog` cung giao dien; tool khong doi.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

CATEGORIES = {
    "dien-thoai": "điện thoại",
    "laptop": "laptop",
    "tivi": "tivi",
    "tu-lanh": "tủ lạnh",
    "may-giat": "máy giặt",
    "may-lanh": "máy lạnh",
}

# Tu khoa nhan dien nganh hang trong cau hoi tieng Viet thuong ngay.
CATEGORY_KEYWORDS = {
    "dien-thoai": ["điện thoại", "smartphone", "dt ", "iphone", "galaxy"],
    "laptop": ["laptop", "máy tính xách tay", "macbook", "notebook"],
    "tivi": ["tivi", "tv ", "ti vi", "television", "màn hình tivi"],
    "tu-lanh": ["tủ lạnh", "ngăn đông", "ngăn mát"],
    "may-giat": ["máy giặt", "lồng giặt", "giặt"],
    "may-lanh": ["máy lạnh", "điều hoà", "điều hòa", "máy điều hoà", "dàn lạnh", "dàn nóng"],
}

OPS = {"eq", "ne", "gte", "lte", "gt", "lt", "contains"}


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    brand: str
    category: str
    price: int
    specs: dict[str, Any]
    description: str

    def as_dict(self) -> dict:
        return {
            "sku": self.sku, "name": self.name, "brand": self.brand,
            "category": self.category, "price": self.price, "specs": self.specs,
        }


def _cmp(value: Any, op: str, want: Any) -> bool:
    if op == "eq":
        return value == want
    if op == "ne":
        return value != want
    if op == "contains":
        return str(want).lower() in str(value).lower()
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    if not isinstance(want, (int, float)):
        return False
    return {"gte": value >= want, "lte": value <= want,
            "gt": value > want, "lt": value < want}[op]


def match_spec(specs: dict, rules: dict[str, dict[str, Any]]) -> bool:
    """`rules` dang {"dung_tich_lit": {"gte": 300}, "inverter": {"eq": True}}."""
    for field, rule in rules.items():
        if field not in specs:
            return False
        for op, want in rule.items():
            if op not in OPS:
                raise ValueError(f"toán tử không hợp lệ: {op!r}")
            if not _cmp(specs[field], op, want):
                return False
    return True


class Catalog(Protocol):
    def all(self) -> list[Product]: ...
    def get(self, sku: str) -> Product | None: ...
    def search(self, *, category: str | None = None, brand: str | None = None,
               price_min: int | None = None, price_max: int | None = None,
               spec_rules: dict | None = None, sort: str = "price_asc",
               limit: int = 10) -> list[Product]: ...


class InMemoryCatalog:
    """Catalog doc tu products.csv."""

    def __init__(self, products: list[Product]) -> None:
        self._products = products
        self._by_sku = {p.sku: p for p in products}

    @classmethod
    def from_csv(cls, path: Path) -> InMemoryCatalog:
        rows = []
        with path.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                rows.append(Product(
                    sku=r["sku"], name=r["name"], brand=r["brand"],
                    category=r["category"], price=int(r["price"]),
                    specs=json.loads(r["specs"]), description=r["description"],
                ))
        return cls(rows)

    def all(self) -> list[Product]:
        return list(self._products)

    def get(self, sku: str) -> Product | None:
        return self._by_sku.get(sku)

    def brands(self, category: str | None = None) -> list[str]:
        return sorted({p.brand for p in self._products
                       if category is None or p.category == category})

    def spec_fields(self, category: str) -> list[str]:
        fields: set[str] = set()
        for p in self._products:
            if p.category == category:
                fields.update(p.specs)
        return sorted(fields)

    def search(self, *, category=None, brand=None, price_min=None, price_max=None,
               spec_rules=None, sort="price_asc", limit=10) -> list[Product]:
        out = []
        for p in self._products:
            if category and p.category != category:
                continue
            if brand and p.brand.lower() != brand.lower():
                continue
            if price_min is not None and p.price < price_min:
                continue
            if price_max is not None and p.price > price_max:
                continue
            if spec_rules and not match_spec(p.specs, spec_rules):
                continue
            out.append(p)

        keys = {
            "price_asc": lambda p: (p.price, p.sku),
            "price_desc": lambda p: (-p.price, p.sku),
            "name": lambda p: (p.name, p.sku),
        }
        if sort not in keys:
            raise ValueError(f"sort không hợp lệ: {sort!r}; nhận {', '.join(keys)}")
        out.sort(key=keys[sort])
        return out[:limit] if limit else out


def detect_category(text: str) -> str | None:
    """Doan nganh hang tu cau hoi, khong dung LLM.

    Dung de thu hep kho tai lieu truoc khi xep hang: "máy lạnh Daikin
    báo E5" thi chi xet 8 tai lieu may lanh thay vi ca 45. Re, nhanh,
    va go duoc dung nhom loi ma BM25 hay sai nhat (lay dung ma loi
    nhung sai nganh hang).

    Hai luat, theo thu tu:

    1. Nganh hang NHAC DEN TRUOC thang. Cau "Tivi Xiaomi khong vao duoc
       wifi, trong khi dien thoai van luot mang binh thuong" noi ve
       tivi; "dien thoai" chi la boi canh so sanh. Trong tieng Viet
       chu ngu thuong dung dau, nen vi tri la tin hieu tot hon do dai.
    2. Cung vi tri thi tu khoa DAI hon thang: "máy giặt" phai thang
       "giặt".

    Day la heuristic, khong phai bo phan loai. Khi agent goi tool no
    truyen thang `category` vi model da doc ca cau; ham nay la duong
    lui khi khong co thong tin do.
    """
    low = f" {text.lower()} "
    best: tuple[int, int, str] | None = None  # (vi tri, -do dai, nganh hang)
    for cat, words in CATEGORY_KEYWORDS.items():
        for w in words:
            pos = low.find(w)
            if pos == -1:
                continue
            cand = (pos, -len(w), cat)
            if best is None or cand < best:
                best = cand
    return best[2] if best else None


def detect_brand(text: str, known_brands: list[str]) -> str | None:
    """Tim ten thuong hieu xuat hien trong cau hoi."""
    low = text.lower()
    found = [b for b in known_brands if b.lower() in low]
    if not found:
        return None
    return max(found, key=len)
