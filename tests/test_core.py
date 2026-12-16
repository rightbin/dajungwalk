"""API 키 없이 확인하는 등록 파이프라인 단위 테스트."""

from __future__ import annotations

import json
from pathlib import Path

import bcrypt
import pybase64
import pytest
from PIL import Image

from config import Settings, load_settings
from copywriter import coerce_copy, fallback_copy
from image_generator import normalize_square_jpeg
from meta import load_meta_table, meta_for, resolve_price
from models import CopyResult, ProductCopy, ProductMeta
from naver_commerce import build_client_secret_sign, build_product_payload
from naver_commerce import NaverApiError
from pipeline import list_input_images, run_daily
from prompts import SHOTS, build_image_prompt
from rendering import build_detail_html
from safety import keywords_from_stem, violations


def _jpeg(path: Path, color: tuple[int, int, int] = (240, 240, 240)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 48), color).save(path, "JPEG")


def _settings(root: Path, **overrides) -> Settings:
    settings = Settings(root=root, gemini_api_key="test-key", **overrides)
    settings.validate()
    return settings


class FakeImages:
    def __init__(self, fail_names: set[str] | None = None):
        self.fail_names = fail_names or set()
        self.calls: list[str] = []

    def generate_images(self, source: Path, keywords: list[str], dest_dir: Path) -> list[Path]:
        self.calls.append(source.name)
        if source.name in self.fail_names:
            raise RuntimeError("이미지 생성 실패")
        dest_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for shot in SHOTS:
            path = dest_dir / shot.filename
            _jpeg(path)
            paths.append(path)
        return paths


class FakeCopy:
    def generate_copy(self, source: Path, keywords: list[str]) -> CopyResult:
        _ = source
        return CopyResult(copy=fallback_copy(keywords), replaced_fields=[])


class ExplodingCommerce:
    def upload_product_images(self, paths):
        raise AssertionError(f"검수 모드에서 업로드하면 안 됩니다: {paths}")

    def register_product(self, payload):
        raise AssertionError("검수 모드에서 등록하면 안 됩니다")


class FakeCommerce:
    def __init__(self):
        self.uploaded: list[Path] | None = None
        self.payload: dict | None = None
        self.register_calls = 0

    def upload_product_images(self, paths):
        self.uploaded = list(paths)
        return [f"https://shop-phinf.pstatic.net/{path.name}" for path in paths]

    def register_product(self, payload):
        self.register_calls += 1
        self.payload = payload
        return {"originProductNo": 101, "smartstoreChannelProductNo": 202}


def test_signature_is_bcrypt_then_standard_base64():
    client_id = "aaaabbbbcccc"
    secret = "$2a$10$N9qo8uLOickgx2ZMRZoMye"
    timestamp = 1643961623299
    sign = build_client_secret_sign(client_id, secret, timestamp)
    hashed = bcrypt.hashpw(f"{client_id}_{timestamp}".encode(), secret.encode())
    assert pybase64.standard_b64decode(sign) == hashed
    assert sign == pybase64.standard_b64encode(hashed).decode()


def test_invalid_secret_explains_the_docs_sample():
    with pytest.raises(NaverApiError):
        build_client_secret_sign("id", "$2a$10$abcdefghijklmnopqrstuv", 1)


def test_keywords_drop_brands_and_keep_shape_color():
    assert keywords_from_stem("Ray-Ban_round_black") == ["라운드", "블랙"]
    assert keywords_from_stem("레이밴라운드블랙") == ["라운드", "블랙"]
    assert keywords_from_stem("titanium-round") == ["라운드"]
    assert "블루" not in keywords_from_stem("블루라이트안경")


def test_style_and_spec_filters():
    assert violations("얇은 금속 광택의 라운드 테") == []
    assert violations("데일리 분위기") == []
    assert "스타일" in violations("라운드 스타일 안경테")
    assert any(hit.endswith("풍") for hit in violations("빈티지풍 프레임"))
    assert "무게" in violations("무게 12g")
    assert "도수" in violations("도수 -1.00")
    assert "코팅·렌즈" in violations("블루라이트 차단")
    assert "특정 소재명" in violations("티타늄 안경테")


def test_fallback_copy_has_no_banned_language():
    copy = fallback_copy(["라운드", "블랙"])
    texts = [
        *copy.name_candidates,
        copy.intro,
        copy.material_design_summary,
        copy.face_and_wearing_tips,
        copy.visible_color,
        copy.visible_shape,
        copy.caution,
        *copy.seller_tags,
    ]
    assert all(violations(text) == [] for text in texts)
    assert len(copy.name_candidates) == 3


def test_coerce_replaces_brand_name_only():
    raw = ProductCopy(
        name_candidates=["레이밴 스타일 라운드", "블랙 라운드 안경테", "얇은 프레임"],
        intro="사진에서 보이는 검은 라운드 테입니다.",
        material_design_summary="얇은 금속 광택",
        face_and_wearing_tips="각진 얼굴에는 곡선 테를 권합니다.",
        visible_color="블랙",
        visible_shape="라운드",
        caution="열을 피하세요.",
        seller_tags=["안경테", "라운드"],
    )
    result = coerce_copy(raw, ["라운드", "블랙"])
    assert "name_candidates" in result.replaced_fields
    assert all(violations(name) == [] for name in result.copy.name_candidates)
    assert result.copy.intro == raw.intro


def test_image_prompts_keep_the_reference_and_drop_brands():
    keywords = keywords_from_stem("gentle-monster_round_gold")
    prompt = "\n".join(build_image_prompt(shot, keywords) for shot in SHOTS)
    assert "only reference" in prompt
    assert "nose pads" in prompt
    assert "gentle" not in prompt.lower()
    assert "라운드" in prompt
    assert "골드" in prompt
    people = {shot.key: shot.person_generation for shot in SHOTS}
    assert people["studio"] == "DONT_ALLOW"
    assert people["detail"] == "DONT_ALLOW"
    assert people["wearing"] == "ALLOW_ADULT"


def test_square_jpeg_is_1000():
    source = Image.new("RGBA", (20, 40), (255, 0, 0, 128))
    from io import BytesIO

    buffer = BytesIO()
    source.save(buffer, "PNG")
    dest = Path("/tmp/frame-square-test.jpg")
    normalize_square_jpeg(buffer.getvalue(), dest, size=1000)
    with Image.open(dest) as image:
        assert image.size == (1000, 1000)
        assert image.format == "JPEG"


def test_meta_csv_korean_headers(tmp_path: Path):
    csv_path = tmp_path / "products_meta.csv"
    csv_path.write_text(
        "파일명,판매가,재고,소재,메모\nround-black-01.jpg,\"39,000원\",2,아세테이트,코받침 있음\n",
        encoding="utf-8",
    )
    table = load_meta_table(csv_path)
    meta = meta_for(table, "round-black-01.jpg")
    assert resolve_price(meta, None) == 39000
    assert meta.stock == 2
    assert meta.material == "아세테이트"


def test_detail_html_escapes_markup():
    copy = fallback_copy(["라운드"])
    copy.intro = "<script>alert(1)</script>"
    html = build_detail_html(copy, "이름", [("01_studio.jpg", "스튜디오")], [])
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_payload_separates_images_delivery_and_notice():
    settings = Settings(
        leaf_category_id="50001111",
        shipping_address_id=11,
        return_address_id=22,
        as_phone="02-111-2222",
        delivery_bundle_group_id=33,
        delivery_fee_type="CONDITIONAL_FREE",
    )
    copy = fallback_copy(["라운드", "블랙"])
    payload = build_product_payload(
        settings,
        copy,
        copy.name_candidates[0],
        [
            "https://shop-phinf.pstatic.net/a.jpg",
            "https://shop-phinf.pstatic.net/b.jpg",
            "https://shop-phinf.pstatic.net/c.jpg",
        ],
        sale_price=39000,
        stock_quantity=2,
        seller_code="ROUND-01",
        detail_html="<div>본문</div>",
        material="아세테이트",
        size_note="가로 145",
    )
    dumped = json.dumps(payload, ensure_ascii=False)
    origin = payload["originProduct"]
    assert "brandName" not in dumped
    assert origin["images"]["representativeImage"]["url"].endswith("a.jpg")
    assert len(origin["images"]["optionalImages"]) == 2
    assert origin["deliveryInfo"]["deliveryFee"]["deliveryFeeType"] == "CONDITIONAL_FREE"
    assert origin["deliveryInfo"]["deliveryBundleGroupId"] == 33
    assert origin["deliveryInfo"]["claimDeliveryInfo"]["returnAddressId"] == 22
    assert origin["deliveryInfo"]["claimDeliveryInfo"]["shippingAddressId"] == 11
    notice = origin["detailAttribute"]["productInfoProvidedNotice"]
    assert notice["productInfoProvidedNoticeType"] == "FASHION_ITEMS"
    assert notice["fashionItems"]["type"] == "안경테"
    assert notice["fashionItems"]["material"] == "아세테이트"
    assert origin["detailAttribute"]["originAreaInfo"]["originAreaCode"] == "03"
    assert payload["smartstoreChannelProduct"]["channelProductDisplayStatusType"] == "ON"
    assert "naverShoppingSearchInfo" in origin["detailAttribute"]
    assert "brandName" not in origin["detailAttribute"]["naverShoppingSearchInfo"]


def test_dry_run_processes_three_and_keeps_going_after_failure(tmp_path: Path):
    input_dir = tmp_path / "input_products"
    for name in ("a.jpg", "bad.jpg", "c.jpg", "d.jpg", "e.jpg"):
        _jpeg(input_dir / name)
    settings = _settings(tmp_path, dry_run=True, max_products=3)
    images = FakeImages({"bad.jpg"})
    code = run_daily(
        settings,
        image_client=images,
        copy_client=FakeCopy(),
        commerce_client=ExplodingCommerce(),
    )
    assert code == 1
    assert images.calls == ["a.jpg", "bad.jpg", "c.jpg"]
    remaining = sorted(path.name for path in list_input_images(input_dir))
    assert remaining == ["bad.jpg", "d.jpg", "e.jpg"]
    day_dirs = list((tmp_path / "output").iterdir())
    assert day_dirs
    product_dirs = {path.name for path in day_dirs[0].iterdir()}
    assert {"a", "c"} <= product_dirs
    previews = list(day_dirs[0].rglob("preview.html"))
    assert len(previews) == 2
    preview = previews[0]
    assert "검수용 미리보기" in preview.read_text(encoding="utf-8")
    request = json.loads(next(day_dirs[0].rglob("register_request.json")).read_text(encoding="utf-8"))
    assert request["originProduct"]["images"]["representativeImage"]["url"] == "01_studio.jpg"
    assert "brandName" not in json.dumps(request)


def test_live_registers_uploaded_urls_and_does_not_repeat(tmp_path: Path):
    source = tmp_path / "input_products" / "round-black.jpg"
    _jpeg(source)
    (tmp_path / "products_meta.csv").write_text(
        "filename,price,stock,material,memo\nround-black.jpg,45000,4,아세테이트,가벼운 착용감\n",
        encoding="utf-8",
    )
    settings = _settings(
        tmp_path,
        dry_run=False,
        naver_client_id="client",
        naver_client_secret="$2a$10$N9qo8uLOickgx2ZMRZoMye",
        leaf_category_id="50002222",
        shipping_address_id=7,
        return_address_id=8,
        as_phone="02-333-4444",
    )
    commerce = FakeCommerce()
    code = run_daily(
        settings,
        image_client=FakeImages(),
        copy_client=FakeCopy(),
        commerce_client=commerce,
    )
    assert code == 0
    assert commerce.register_calls == 1
    assert commerce.payload is not None
    images = commerce.payload["originProduct"]["images"]
    assert images["representativeImage"]["url"].startswith("https://shop-phinf.pstatic.net/")
    assert commerce.payload["originProduct"]["salePrice"] == 45000
    assert "아세테이트" in commerce.payload["originProduct"]["detailContent"]
    assert "brandName" not in json.dumps(commerce.payload)
    processed = list((tmp_path / "processed_products").rglob("*.jpg"))
    assert len(processed) == 1

    _jpeg(tmp_path / "input_products" / "round-black.jpg")
    run_daily(
        settings,
        image_client=FakeImages(),
        copy_client=FakeCopy(),
        commerce_client=commerce,
    )
    assert commerce.register_calls == 1


def test_live_without_price_leaves_the_file(tmp_path: Path):
    _jpeg(tmp_path / "input_products" / "no-price.jpg")
    settings = _settings(
        tmp_path,
        dry_run=False,
        naver_client_id="client",
        naver_client_secret="secret",
        leaf_category_id="1",
        shipping_address_id=1,
        return_address_id=2,
        as_phone="02-1-2",
        default_sale_price=None,
    )
    code = run_daily(
        settings,
        image_client=FakeImages(),
        copy_client=FakeCopy(),
        commerce_client=FakeCommerce(),
    )
    assert code == 1
    assert (tmp_path / "input_products" / "no-price.jpg").exists()


def test_settings_default_to_dry_run_and_cap_three(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DRY_RUN", "")
    monkeypatch.setenv("MAX_PRODUCTS_PER_RUN", "9")
    monkeypatch.setenv("GEMINI_TEXT_MODEL", "")
    monkeypatch.setenv("GEMINI_IMAGE_MODEL", "")
    settings = load_settings()
    assert settings.dry_run is True
    assert settings.max_products == 3
    assert settings.gemini_text_model == "gemini-4-hydrogen"
    assert settings.gemini_image_model == "gemini-nano-banana-3"


def test_branded_seller_memo_is_dropped(tmp_path: Path):
    _jpeg(tmp_path / "input_products" / "plain.jpg")
    meta_path = tmp_path / "products_meta.csv"
    meta_path.write_text(
        "filename,price,memo\nplain.jpg,10000,레이밴 느낌의 라운드. 코받침이 보입니다.\n",
        encoding="utf-8",
    )
    settings = _settings(tmp_path, dry_run=True, default_sale_price=10000)
    run_daily(
        settings,
        image_client=FakeImages(),
        copy_client=FakeCopy(),
        commerce_client=ExplodingCommerce(),
    )
    notes = json.loads(next((tmp_path / "output").rglob("review_notes.json")).read_text(encoding="utf-8"))
    detail = next((tmp_path / "output").rglob("detail.html")).read_text(encoding="utf-8")
    assert "레이밴" not in detail
    assert any("브랜드" in warning for warning in notes["warnings"])
    assert "코받침이 보입니다" in detail
