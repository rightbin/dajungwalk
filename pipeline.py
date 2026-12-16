"""하루 최대 3개 안경테를 연출, 상세글, 등록 또는 검수 저장까지 진행합니다."""

from __future__ import annotations

import json
import logging
import shutil
import traceback
from pathlib import Path

from config import Settings, seoul_now
from copywriter import GeminiCopywriter, fallback_copy
from gemini_client import MIME_BY_SUFFIX
from image_generator import GeminiImageGenerator
from meta import load_meta_table, meta_for, resolve_price, resolve_stock, seller_code_for
from models import CopyResult, ProductMeta
from naver_commerce import NaverCommerceClient, build_product_payload, product_number
from prompts import SHOTS
from rendering import build_detail_html, build_markdown, build_preview_html, write_text
from safety import clean_seller_field, clean_seller_memo, keywords_from_stem

logger = logging.getLogger("listing")
IMAGE_SUFFIXES = set(MIME_BY_SUFFIX)


class ProductError(RuntimeError):
    pass


class SeoulFormatter(logging.Formatter):
    def formatTime(self, record, datefmt=None):
        moment = seoul_now()
        return moment.strftime(datefmt or "%Y-%m-%d %H:%M:%S")


def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    listing = logging.getLogger("listing")
    listing.setLevel(logging.INFO)
    listing.handlers.clear()
    listing.propagate = False
    formatter = SeoulFormatter("%(asctime)s %(levelname)s %(message)s")
    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    file_handler = logging.FileHandler(
        log_dir / f"run-{seoul_now().strftime('%Y-%m-%d')}.log",
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    listing.addHandler(stream)
    listing.addHandler(file_handler)


def run_daily(
    settings: Settings,
    *,
    image_client=None,
    copy_client=None,
    commerce_client=None,
) -> int:
    settings.validate()
    for directory in (
        settings.input_dir,
        settings.processed_dir,
        settings.output_dir,
        settings.logs_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    setup_logging(settings.logs_dir)
    mode = "검수 저장" if settings.dry_run else "실등록"
    logger.info(
        "시작. 모드=%s 텍스트모델=%s 이미지모델=%s 최대=%s",
        mode,
        settings.gemini_text_model,
        settings.gemini_image_model,
        settings.max_products,
    )
    if not settings.dry_run:
        missing = settings.live_requirements()
        if missing:
            raise RuntimeError(
                "DRY_RUN=false 실등록에 필요한 값이 없습니다: " + ", ".join(missing)
            )

    selected = list_input_images(settings.input_dir)[: settings.max_products]
    if not selected:
        logger.info("input_products에 처리할 이미지가 없습니다.")
        return 0
    if image_client is None or copy_client is None:
        if not settings.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY가 없습니다. .env에 키를 넣고 다시 실행하세요."
            )
    image_client = image_client or GeminiImageGenerator(settings)
    copy_client = copy_client or GeminiCopywriter(settings)
    if not settings.dry_run and commerce_client is None:
        commerce_client = NaverCommerceClient(settings)

    table = load_meta_table(settings.meta_csv)
    success = 0
    failed = 0
    skipped = 0
    for source in selected:
        try:
            record = process_one(
                settings,
                source,
                meta_for(table, source.name),
                image_client=image_client,
                copy_client=copy_client,
                commerce_client=commerce_client,
            )
            if record.get("status") == "skipped_duplicate":
                skipped += 1
            else:
                success += 1
            logger.info("완료: %s (%s)", source.name, record.get("status"))
        except Exception as exc:
            failed += 1
            logger.error("상품 처리 실패: %s", source.name)
            logger.error("%s", traceback.format_exc())
            _append_jsonl(
                settings.logs_dir / "results.jsonl",
                {
                    "status": "failed",
                    "source_filename": source.name,
                    "error": str(exc)[:500],
                    "created_at": seoul_now().isoformat(timespec="seconds"),
                },
            )
    logger.info("끝: 성공 %s, 실패 %s, 건너뜀 %s", success, failed, skipped)
    return 1 if failed else 0


def process_one(
    settings: Settings,
    source: Path,
    meta: ProductMeta,
    *,
    image_client,
    copy_client,
    commerce_client,
) -> dict:
    if not settings.dry_run and _already_registered(settings, source.name):
        logger.info("이미 등록된 파일이라 등록 API는 다시 호출하지 않습니다: %s", source.name)
        _move_source(settings, source)
        record = {
            "status": "skipped_duplicate",
            "source_filename": source.name,
            "created_at": seoul_now().isoformat(timespec="seconds"),
        }
        _append_jsonl(settings.logs_dir / "results.jsonl", record)
        return record

    price = resolve_price(meta, settings.default_sale_price)
    if not settings.dry_run and price is None:
        raise ProductError(
            "판매가가 없습니다. products_meta.csv의 price 또는 DEFAULT_SALE_PRICE를 채우세요."
        )
    stock = resolve_stock(meta, settings.default_stock)
    keywords = keywords_from_stem(source.stem)
    day = seoul_now().strftime("%Y-%m-%d")
    dest = settings.output_dir / day / _folder_name(source.stem)
    dest.mkdir(parents=True, exist_ok=True)
    original_name = f"00_original{source.suffix.lower()}"
    shutil.copy2(source, dest / original_name)

    image_paths = image_client.generate_images(source, keywords, dest)
    if len(image_paths) != len(SHOTS):
        raise ProductError("연출 사진 3장이 만들어지지 않았습니다.")
    copy_result: CopyResult = copy_client.generate_copy(source, keywords)
    copy = copy_result.copy or fallback_copy(keywords)
    name = copy.name_candidates[0]
    seller_rows, seller_warnings = _seller_rows(meta)
    material = ""
    size_note = ""
    for label, value in seller_rows:
        if label == "소재":
            material = value
        elif label == "치수":
            size_note = value

    local_images = [(path.name, shot.alt) for path, shot in zip(image_paths, SHOTS)]
    review_html = build_detail_html(copy, name, local_images, seller_rows)
    write_text(
        dest / "detail.md",
        build_markdown(copy, name, copy.name_candidates, local_images, seller_rows),
    )

    warnings = list(seller_warnings)
    if copy_result.replaced_fields:
        warnings.append(
            "금지 표현이 있던 칸을 기본 문장으로 바꿨습니다: "
            + ", ".join(copy_result.replaced_fields)
        )
    if price is None:
        warnings.append(
            "판매가가 없습니다. 실등록 전에 products_meta.csv 또는 DEFAULT_SALE_PRICE를 채우세요."
        )
    if not settings.leaf_category_id:
        warnings.append("LEAF_CATEGORY_ID가 비어 있습니다. 실등록 전에 lookup_store.py로 채우세요.")
    if not settings.as_phone:
        warnings.append("AS_PHONE이 비어 있습니다. 실등록 전에 고객센터 번호를 넣으세요.")

    code = seller_code_for(source, meta)
    image_urls = [path.name for path in image_paths]
    detail_html = review_html
    response_body = None
    status = "dry_run"

    if settings.dry_run:
        warnings.append(
            "등록 JSON의 이미지 주소는 검수용 파일명입니다. "
            "실등록 때는 업로드 API가 돌려준 주소로 바뀝니다."
        )
    else:
        if commerce_client is None:
            raise ProductError("실등록 클라이언트가 없습니다.")
        uploaded = commerce_client.upload_product_images(image_paths)
        if len(uploaded) < len(image_paths):
            raise ProductError("업로드된 이미지 수가 연출 사진보다 적습니다.")
        image_urls = uploaded[: len(image_paths)]
        detail_html = build_detail_html(
            copy,
            name,
            list(zip(image_urls, [shot.alt for shot in SHOTS])),
            seller_rows,
        )
        status = "registered"

    payload = build_product_payload(
        settings,
        copy,
        name,
        image_urls,
        sale_price=price if price is not None else 0,
        stock_quantity=stock,
        seller_code=code,
        detail_html=detail_html,
        material=material,
        size_note=size_note,
    )

    if not settings.dry_run:
        response_body = commerce_client.register_product(payload)
        origin_no = product_number(response_body)
        if origin_no is None:
            raise ProductError(
                "등록 응답에서 상품 번호를 찾지 못했습니다: "
                + json.dumps(response_body, ensure_ascii=False)[:500]
            )
        write_text(
            dest / "register_response.json",
            json.dumps(response_body, ensure_ascii=False, indent=2),
        )
        _append_jsonl(
            settings.logs_dir / "results.jsonl",
            {
                "status": "registered",
                "source_filename": source.name,
                "output_dir": str(dest),
                "product_name": name,
                "sale_price": price,
                "origin_product_no": origin_no,
                "created_at": seoul_now().isoformat(timespec="seconds"),
            },
        )

    write_text(dest / "detail.html", detail_html if not settings.dry_run else review_html)
    write_text(dest / "register_request.json", json.dumps(payload, ensure_ascii=False, indent=2))
    notes = {
        "dry_run": settings.dry_run,
        "source_filename": source.name,
        "output_dir": str(dest),
        "selected_name": name,
        "name_candidates": copy.name_candidates,
        "sale_price": price,
        "stock_quantity": stock,
        "keywords": keywords,
        "replaced_fields": copy_result.replaced_fields,
        "warnings": warnings,
        "local_images": [path.name for path in image_paths],
        "created_at": seoul_now().isoformat(timespec="seconds"),
    }
    write_text(dest / "review_notes.json", json.dumps(notes, ensure_ascii=False, indent=2))
    write_text(
        dest / "preview.html",
        build_preview_html(
            dry_run=settings.dry_run,
            source_name=source.name,
            original_name=original_name,
            shots=[(shot.filename, shot.title, shot.alt) for shot in SHOTS],
            candidates=copy.name_candidates,
            detail_html=review_html,
            sale_price=price,
            stock=stock,
            warnings=warnings,
        ),
    )
    record = {
        "status": status,
        "source_filename": source.name,
        "output_dir": str(dest),
        "product_name": name,
        "sale_price": price,
        "origin_product_no": product_number(response_body) if response_body else None,
        "created_at": notes["created_at"],
    }
    if settings.dry_run:
        _append_jsonl(settings.logs_dir / "results.jsonl", record)
    try:
        moved_to = _move_source(settings, source)
        record["moved_to"] = str(moved_to)
    except Exception:
        logger.exception("결과 저장 후 원본 이동에 실패했습니다: %s", source.name)
        warnings.append("원본 파일을 processed_products로 옮기지 못했습니다. 직접 옮겨 주세요.")
        notes["warnings"] = warnings
        write_text(
            dest / "review_notes.json",
            json.dumps(notes, ensure_ascii=False, indent=2),
        )
    return record


def list_input_images(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    files = [
        path
        for path in directory.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in IMAGE_SUFFIXES
    ]
    return sorted(files, key=lambda path: path.name.lower())


def _seller_rows(meta: ProductMeta) -> tuple[list[tuple[str, str]], list[str]]:
    warnings: list[str] = []
    rows: list[tuple[str, str]] = []
    material, dropped_material = clean_seller_field(meta.material)
    color, dropped_color = clean_seller_field(meta.color)
    size_note, dropped_size = clean_seller_field(meta.size_note)
    memo, dropped_memo = clean_seller_memo(meta.memo)
    if dropped_material or dropped_color or dropped_size or dropped_memo:
        warnings.append("판매자 메모에서 브랜드 또는 과장 표현이 있는 문장을 빼 두었습니다.")
    if material:
        rows.append(("소재", material))
    if color:
        rows.append(("색상", color))
    if size_note:
        rows.append(("치수", size_note))
    if memo:
        rows.append(("메모", memo))
    return rows, warnings


def _already_registered(settings: Settings, filename: str) -> bool:
    path = settings.logs_dir / "results.jsonl"
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (
            row.get("source_filename") == filename
            and row.get("status") == "registered"
            and row.get("origin_product_no")
        ):
            return True
    return False


def _move_source(settings: Settings, source: Path) -> Path:
    if not source.exists():
        return source
    day_dir = settings.processed_dir / seoul_now().strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    target = day_dir / source.name
    if target.exists():
        target = day_dir / f"{source.stem}_{seoul_now().strftime('%H%M%S')}{source.suffix}"
    shutil.move(str(source), str(target))
    return target


def _folder_name(stem: str) -> str:
    cleaned = "".join(char for char in stem if char not in '\\/:*?"<>|').strip()
    cleaned = cleaned[:80] or "product"
    return cleaned


def _append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
