"""products_meta.csv 읽기와 가격·재고·관리코드 결정."""

from __future__ import annotations

import csv
import logging
import re
from pathlib import Path

from models import ProductMeta
from safety import find_brand_hits, strip_brands

logger = logging.getLogger("listing")

HEADER_MAP = {
    "filename": "filename",
    "파일명": "filename",
    "price": "price",
    "가격": "price",
    "판매가": "price",
    "stock": "stock",
    "재고": "stock",
    "material": "material",
    "소재": "material",
    "color": "color",
    "색상": "color",
    "size_note": "size_note",
    "사이즈": "size_note",
    "치수": "size_note",
    "memo": "memo",
    "메모": "memo",
    "seller_code": "seller_code",
    "판매자코드": "seller_code",
    "관리코드": "seller_code",
}


def load_meta_table(path: Path) -> dict[str, ProductMeta]:
    if not path.exists():
        return {}
    table: dict[str, ProductMeta] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            return {}
        for row in reader:
            mapped = _map_row(row)
            filename = mapped.get("filename", "").strip()
            if not filename:
                continue
            meta = ProductMeta(
                filename=filename,
                price=_parse_int(mapped.get("price", "")),
                stock=_parse_int(mapped.get("stock", "")),
                material=mapped.get("material", "").strip(),
                color=mapped.get("color", "").strip(),
                size_note=mapped.get("size_note", "").strip(),
                memo=mapped.get("memo", "").strip(),
                seller_code=mapped.get("seller_code", "").strip(),
            )
            if filename in table or filename.lower() in table:
                logger.warning("products_meta.csv에 같은 파일명이 두 번 있습니다: %s", filename)
            table[filename] = meta
            table[filename.lower()] = meta
    return table


def meta_for(table: dict[str, ProductMeta], filename: str) -> ProductMeta:
    found = table.get(filename) or table.get(filename.lower())
    if found is not None:
        return found
    return ProductMeta(filename=filename)


def resolve_price(meta: ProductMeta, default_price: int | None) -> int | None:
    price = meta.price if meta.price is not None else default_price
    if price is None or price <= 0:
        return None
    if price > 999_999_990:
        raise RuntimeError("판매가는 999,999,990원 이하여야 합니다.")
    return price


def resolve_stock(meta: ProductMeta, default_stock: int) -> int:
    stock = meta.stock if meta.stock is not None else default_stock
    if stock < 0 or stock > 99_999_999:
        raise RuntimeError("재고 수량은 0에서 99,999,999 사이여야 합니다.")
    return stock


def seller_code_for(source: Path, meta: ProductMeta) -> str:
    raw = meta.seller_code.strip() or source.stem
    if find_brand_hits(raw):
        raw = strip_brands(raw)
    raw = re.sub(r"\s+", "-", raw)
    raw = re.sub(r"[^0-9A-Za-z가-힣_-]", "", raw)
    return raw[:40] or "FRAME"


def _map_row(row: dict[str, str | None]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for key, value in row.items():
        if key is None:
            continue
        field = HEADER_MAP.get(key.strip().lstrip("\ufeff"))
        if field is None:
            continue
        mapped[field] = "" if value is None else value.strip()
    return mapped


def _parse_int(raw: str) -> int | None:
    if raw is None:
        return None
    cleaned = raw.strip().replace(",", "").replace("원", "").replace(" ", "")
    if not cleaned:
        return None
    return int(cleaned)
