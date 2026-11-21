"""Dang ky tool.

`build_toolset` nhan san phu thuoc (catalog, chi muc) tu ngoai vao
thay vi tu tao. Nho vay test co the dua vao mot catalog nho 5 san pham
thay vi doc ca 400 dong CSV, va sau nay doi sang Postgres khong phai
sua gi trong tool.
"""

from __future__ import annotations

from pathlib import Path

from app.catalog import InMemoryCatalog
from app.retrieval.manual_search import ManualIndex
from app.tools.base import ToolError, ToolSpec
from app.tools.catalog_tools import build_compare_specs, build_search_products
from app.tools.manual_tools import build_search_manual

__all__ = ["ToolSpec", "ToolError", "build_toolset", "default_toolset"]


def build_toolset(catalog: InMemoryCatalog, index: ManualIndex) -> dict[str, ToolSpec]:
    specs = [
        build_search_products(catalog),
        build_compare_specs(catalog),
        build_search_manual(index),
    ]
    return {s.name: s for s in specs}


def default_toolset(data_dir: Path) -> dict[str, ToolSpec]:
    catalog = InMemoryCatalog.from_csv(data_dir / "products.csv")
    index = ManualIndex.from_dir(data_dir / "manuals", brands=catalog.brands())
    return build_toolset(catalog, index)
