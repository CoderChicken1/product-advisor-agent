"""Tool tra cuu va so sanh san pham."""

from __future__ import annotations

from typing import Any

from app.catalog import CATEGORIES, OPS, InMemoryCatalog
from app.tools.base import ToolError, ToolSpec, require_enum, require_int

MAX_LIMIT = 20
MAX_COMPARE = 4


def _fmt_price(value: int) -> str:
    return f"{value:,}".replace(",", ".") + " đ"


def _spec_catalog(catalog: InMemoryCatalog) -> str:
    """Liet ke truong spec co that theo tung nganh hang, nhet vao mo ta tool.

    Khong co phan nay thi model phai doan ten truong va se doan sai
    ('dungtich', 'capacity', 'dung_tich'). Mo ta tool la cho re nhat de
    dat thong tin do - re hon nhieu so voi de model goi sai roi retry.
    """
    lines = []
    for cat, label in CATEGORIES.items():
        fields = catalog.spec_fields(cat)
        if fields:
            lines.append(f"  {cat} ({label}): {', '.join(fields)}")
    return "\n".join(lines)


def build_search_products(catalog: InMemoryCatalog) -> ToolSpec:
    def search_products(
        category: str | None = None,
        brand: str | None = None,
        price_min: int | None = None,
        price_max: int | None = None,
        spec_filters: list[dict[str, Any]] | None = None,
        sort: str = "price_asc",
        limit: int = 10,
    ) -> dict:
        if category is not None:
            require_enum(category, list(CATEGORIES), "category")
        if brand is not None:
            known = catalog.brands(category)
            if brand not in known:
                raise ToolError(
                    f"brand {brand!r} không có trong ngành hàng này; "
                    f"hiện có: {', '.join(known)}"
                )
        if price_min is not None:
            price_min = require_int(price_min, "price_min", minimum=0)
        if price_max is not None:
            price_max = require_int(price_max, "price_max", minimum=0)
        if price_min is not None and price_max is not None and price_min > price_max:
            raise ToolError(f"price_min ({price_min}) lớn hơn price_max ({price_max})")
        limit = min(require_int(limit, "limit", minimum=1), MAX_LIMIT)
        require_enum(sort, ["price_asc", "price_desc", "name"], "sort")

        rules: dict[str, dict] = {}
        for f in spec_filters or []:
            if not isinstance(f, dict) or "field" not in f or "op" not in f:
                raise ToolError(
                    "mỗi phần tử spec_filters phải có dạng "
                    '{"field": "...", "op": "...", "value": ...}'
                )
            op = f["op"]
            if op not in OPS:
                raise ToolError(f"op {op!r} không hợp lệ; nhận: {', '.join(sorted(OPS))}")
            rules.setdefault(f["field"], {})[op] = f.get("value")

        if category:
            known_fields = catalog.spec_fields(category)
            unknown = [f for f in rules if f not in known_fields]
            if unknown:
                raise ToolError(
                    f"ngành hàng {category} không có trường {', '.join(unknown)}; "
                    f"các trường hiện có: {', '.join(known_fields)}"
                )

        found = catalog.search(category=category, brand=brand, price_min=price_min,
                               price_max=price_max, spec_rules=rules or None,
                               sort=sort, limit=limit)
        total = len(catalog.search(category=category, brand=brand, price_min=price_min,
                                   price_max=price_max, spec_rules=rules or None,
                                   sort=sort, limit=0))
        return {
            "so_ket_qua": total,
            "hien_thi": len(found),
            "san_pham": [p.as_dict() | {"gia_hien_thi": _fmt_price(p.price)} for p in found],
            "ghi_chu": (
                "Không có sản phẩm nào khớp. Thử nới điều kiện giá hoặc bỏ bớt bộ lọc."
                if total == 0 else
                (f"Còn {total - len(found)} sản phẩm nữa không hiển thị."
                 if total > len(found) else "")
            ),
        }

    return ToolSpec(
        name="search_products",
        description=(
            "Tìm sản phẩm theo ngành hàng, thương hiệu, khoảng giá và thông số. "
            "Dùng khi khách hỏi gợi ý mua hàng hoặc tìm sản phẩm theo tiêu chí. "
            "Giá tính bằng đồng (10 triệu = 10000000).\n"
            "Trường thông số dùng được cho spec_filters theo từng ngành hàng:\n"
            + _spec_catalog(catalog)
        ),
        parameters={
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": list(CATEGORIES),
                             "description": "Ngành hàng. Nên luôn truyền để kết quả sát."},
                "brand": {"type": "string", "description": "Tên thương hiệu, đúng chính tả."},
                "price_min": {"type": "integer", "description": "Giá thấp nhất, đơn vị đồng."},
                "price_max": {"type": "integer", "description": "Giá cao nhất, đơn vị đồng."},
                "spec_filters": {
                    "type": "array",
                    "description": "Điều kiện trên thông số kỹ thuật.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "field": {"type": "string"},
                            "op": {"type": "string", "enum": sorted(OPS)},
                            "value": {},
                        },
                        "required": ["field", "op", "value"],
                    },
                },
                "sort": {"type": "string", "enum": ["price_asc", "price_desc", "name"],
                         "default": "price_asc"},
                "limit": {"type": "integer", "default": 10, "maximum": MAX_LIMIT},
            },
        },
        fn=search_products,
    )


def build_compare_specs(catalog: InMemoryCatalog) -> ToolSpec:
    def compare_specs(skus: list[str]) -> dict:
        if not isinstance(skus, list) or len(skus) < 2:
            raise ToolError("skus phải là danh sách ít nhất 2 mã sản phẩm")
        if len(skus) > MAX_COMPARE:
            raise ToolError(f"so sánh tối đa {MAX_COMPARE} sản phẩm một lần, "
                            f"nhận được {len(skus)}")

        products = []
        missing = []
        for sku in skus:
            p = catalog.get(sku)
            (products if p else missing).append(p or sku)
        if missing:
            raise ToolError(
                f"không tìm thấy mã sản phẩm: {', '.join(missing)}. "
                "Dùng search_products để lấy mã đúng trước khi so sánh."
            )

        cats = {p.category for p in products}
        all_fields: list[str] = []
        for p in products:
            for f in p.specs:
                if f not in all_fields:
                    all_fields.append(f)

        rows = []
        for field in all_fields:
            values = [p.specs.get(field) for p in products]
            rows.append({
                "thong_so": field,
                "gia_tri": values,
                "khac_nhau": len({str(v) for v in values}) > 1,
            })

        return {
            "san_pham": [{"sku": p.sku, "ten": p.name, "gia": p.price,
                          "gia_hien_thi": _fmt_price(p.price)} for p in products],
            "chenh_lech_gia": max(p.price for p in products) - min(p.price for p in products),
            "bang_so_sanh": rows,
            "khac_nganh_hang": len(cats) > 1,
            "ghi_chu": (
                "Các sản phẩm thuộc ngành hàng khác nhau nên phần lớn thông số "
                "không so sánh trực tiếp được." if len(cats) > 1 else ""
            ),
        }

    return ToolSpec(
        name="compare_specs",
        description=(
            "So sánh thông số và giá của 2 đến 4 sản phẩm theo mã SKU. "
            "Phải có mã SKU chính xác — lấy từ search_products trước. "
            "Trả về bảng thông số, đánh dấu dòng nào khác nhau giữa các sản phẩm."
        ),
        parameters={
            "type": "object",
            "properties": {
                "skus": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "maxItems": MAX_COMPARE,
                    "description": "Danh sách mã SKU lấy từ kết quả search_products.",
                },
            },
            "required": ["skus"],
        },
        fn=compare_specs,
    )
