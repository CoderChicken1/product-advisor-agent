"""Tool tra cuu tai lieu huong dan."""

from __future__ import annotations

from app.catalog import CATEGORIES
from app.retrieval.manual_search import ManualIndex
from app.tools.base import ToolError, ToolSpec, require_enum, require_int

MAX_K = 8


def build_search_manual(index: ManualIndex) -> ToolSpec:
    def search_manual(query: str, category: str | None = None,
                      brand: str | None = None, k: int = 5) -> dict:
        if not isinstance(query, str) or not query.strip():
            raise ToolError("query không được để trống")
        if category is not None:
            require_enum(category, list(CATEGORIES), "category")
        if brand is not None and brand not in index.brands:
            raise ToolError(
                f"brand {brand!r} không có tài liệu; hiện có: {', '.join(index.brands)}"
            )
        k = min(require_int(k, "k", minimum=1), MAX_K)

        used_cat, used_brand = index.resolve_scope(query, category, brand)
        hits = index.search(query, k=k, category=used_cat, brand=used_brand,
                            auto_scope=False)
        if not hits:
            raise ToolError(
                "không tìm thấy đoạn tài liệu nào. Thử bỏ bớt điều kiện "
                "category/brand, hoặc diễn đạt lại câu hỏi."
            )
        return {
            "so_doan": len(hits),
            "pham_vi": {"category": used_cat, "brand": used_brand,
                        "tu_suy_ra": (used_cat, used_brand) != (category, brand)},
            "doan_trich": [h.as_citation() for h in hits],
            "ghi_chu": (
                "Chỉ trả lời dựa trên các đoạn trích ở trên và luôn dẫn chunk_id "
                "làm nguồn. Nếu các đoạn này không chứa câu trả lời, nói rõ là "
                "không có thông tin thay vì suy đoán."
            ),
        }

    return ToolSpec(
        name="search_manual",
        description=(
            "Tra cứu tài liệu hướng dẫn sử dụng: mã lỗi, cách khắc phục, "
            "lịch bảo dưỡng, điều kiện bảo hành, thông tin tổng đài. "
            "Dùng khi khách hỏi về sự cố, cách dùng hoặc chính sách bảo hành.\n"
            "QUAN TRỌNG: tài liệu tách riêng theo từng ngành hàng và thương hiệu, "
            "và cùng một mã lỗi có thể mang ý nghĩa khác nhau giữa các ngành hàng "
            "(ví dụ E5 trên máy lạnh là quá dòng máy nén, trên máy giặt là lỗi cảm "
            "biến mực nước). Luôn truyền category và brand khi khách đã nói rõ, "
            "nếu không kết quả có thể lấy nhầm tài liệu."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string",
                          "description": "Câu hỏi hoặc mô tả triệu chứng của khách."},
                "category": {"type": "string", "enum": list(CATEGORIES),
                             "description": "Ngành hàng, truyền khi khách đã nói rõ."},
                "brand": {"type": "string",
                          "description": "Thương hiệu, truyền khi khách đã nói rõ."},
                "k": {"type": "integer", "default": 5, "maximum": MAX_K,
                      "description": "Số đoạn trích cần lấy."},
            },
            "required": ["query"],
        },
        fn=search_manual,
    )
