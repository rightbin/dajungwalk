"""스토어별 설정과 환경 변수.

상품마다 바뀌는 값이 아니라, 스마트스토어 계정에 묶인 값은 이 모듈만 고치면 됩니다.
비밀키는 코드에 적지 않고 프로젝트 루트의 `.env`에서 읽습니다.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
SEOUL = ZoneInfo("Asia/Seoul")

# 2026-12-16 기준 Gemini API 모델 목록의 기본값.
# 텍스트: Gemini 4 Hydrogen. 이미지: Nano Banana 3.
DEFAULT_TEXT_MODEL = "gemini-4-hydrogen"
DEFAULT_IMAGE_MODEL = "gemini-nano-banana-3"

FEE_TYPES = {"FREE", "CONDITIONAL_FREE", "PAID"}
PAY_TYPES = {"COLLECT", "PREPAID", "COLLECT_OR_PREPAID"}
ORIGIN_CODES = {"00", "01", "02", "03", "04", "05"}
AREA_TYPES = {"", "AREA_2", "AREA_3"}
TOKEN_TYPES = {"SELF", "SELLER"}
DISPLAY_STATUSES = {"ON", "SUSPENSION"}


def seoul_now():
    from datetime import datetime

    return datetime.now(SEOUL)


def _raw(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip().replace(",", ""))
    except ValueError as exc:
        raise RuntimeError(f"{name} 값은 숫자여야 합니다. 현재 값: {raw.strip()}") from exc


def _optional_int(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw.replace(",", ""))
    except ValueError as exc:
        raise RuntimeError(f"{name} 값은 숫자여야 합니다. 현재 값: {raw}") from exc


@dataclass
class Settings:
    """한 번 실행에 쓰는 설정. 테스트에서는 루트 폴더만 바꿔 만들 수 있습니다."""

    root: Path = ROOT
    dry_run: bool = True
    gemini_api_key: str = ""
    gemini_text_model: str = DEFAULT_TEXT_MODEL
    gemini_image_model: str = DEFAULT_IMAGE_MODEL
    gemini_image_size: str = "1K"
    naver_client_id: str = ""
    naver_client_secret: str = ""
    naver_token_type: str = "SELF"
    naver_account_id: str = ""
    leaf_category_id: str = ""
    shipping_address_id: int | None = None
    return_address_id: int | None = None
    delivery_company: str = "CJGLS"
    delivery_attribute_type: str = "NORMAL"
    delivery_fee_type: str = "FREE"
    delivery_base_fee: int = 3000
    delivery_free_conditional_amount: int = 30000
    delivery_fee_pay_type: str = "PREPAID"
    delivery_bundle_group_id: int | None = None
    delivery_area_type: str = ""
    area2_extra_fee: int = 0
    area3_extra_fee: int = 0
    return_delivery_fee: int = 3000
    exchange_delivery_fee: int = 6000
    as_phone: str = ""
    as_guide: str = "상품 문의는 스토어 고객센터로 연락해 주세요."
    as_director: str = ""
    manufacturer_name: str = "상세페이지 참조"
    origin_area_code: str = "03"
    origin_content: str = ""
    importer_name: str = ""
    default_sale_price: int | None = None
    default_stock: int = 1
    minor_purchasable: bool = True
    naver_shopping_registration: bool = True
    channel_display_status: str = "ON"
    warranty_policy: str = "관련 법령 및 소비자분쟁해결기준에 따릅니다."
    kc_exclusion: str = ""
    max_products: int = 3
    output_image_size: int = 1000

    @property
    def input_dir(self) -> Path:
        return self.root / "input_products"

    @property
    def processed_dir(self) -> Path:
        return self.root / "processed_products"

    @property
    def output_dir(self) -> Path:
        return self.root / "output"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def meta_csv(self) -> Path:
        return self.root / "products_meta.csv"

    def resolved_as_director(self) -> str:
        if self.as_director.strip():
            return self.as_director.strip()
        if self.as_phone.strip():
            return f"스토어 고객센터 {self.as_phone.strip()}"
        return "스토어 고객센터"

    def validate(self) -> None:
        problems: list[str] = []
        if self.delivery_fee_type not in FEE_TYPES:
            problems.append(
                "DELIVERY_FEE_TYPE은 FREE, CONDITIONAL_FREE, PAID 중 하나여야 합니다."
            )
        if self.delivery_fee_pay_type not in PAY_TYPES:
            problems.append(
                "DELIVERY_FEE_PAY_TYPE은 COLLECT, PREPAID, COLLECT_OR_PREPAID 중 하나여야 합니다."
            )
        if self.origin_area_code not in ORIGIN_CODES:
            problems.append("ORIGIN_AREA_CODE는 00, 01, 02, 03, 04, 05 중 하나여야 합니다.")
        if self.delivery_area_type not in AREA_TYPES:
            problems.append("DELIVERY_AREA_TYPE은 비우거나 AREA_2, AREA_3 이어야 합니다.")
        if self.naver_token_type not in TOKEN_TYPES:
            problems.append("NAVER_TOKEN_TYPE은 SELF 또는 SELLER 여야 합니다.")
        if self.channel_display_status not in DISPLAY_STATUSES:
            problems.append("CHANNEL_DISPLAY_STATUS는 ON 또는 SUSPENSION 이어야 합니다.")
        if self.max_products < 1 or self.max_products > 3:
            problems.append("한 번 실행의 처리 수는 1에서 3 사이여야 합니다.")
        if self.kc_exclusion and self.kc_exclusion not in {
            "TRUE",
            "FALSE",
            "KC_EXEMPTION_OBJECT",
        }:
            problems.append(
                "KC_EXCLUSION은 비우거나 TRUE, FALSE, KC_EXEMPTION_OBJECT 여야 합니다."
            )
        if problems:
            raise RuntimeError("설정값을 확인해 주세요.\n- " + "\n- ".join(problems))

    def live_requirements(self) -> list[str]:
        """실등록 전에 비어 있으면 안 되는 환경 변수 이름."""
        missing: list[str] = []
        if not self.naver_client_id:
            missing.append("NAVER_CLIENT_ID")
        if not self.naver_client_secret:
            missing.append("NAVER_CLIENT_SECRET")
        if self.naver_token_type == "SELLER" and not self.naver_account_id:
            missing.append("NAVER_ACCOUNT_ID")
        if not self.leaf_category_id:
            missing.append("LEAF_CATEGORY_ID")
        if self.shipping_address_id is None:
            missing.append("SHIPPING_ADDRESS_ID")
        if self.return_address_id is None:
            missing.append("RETURN_ADDRESS_ID")
        if not self.delivery_company:
            missing.append("DELIVERY_COMPANY")
        if not self.as_phone:
            missing.append("AS_PHONE")
        if self.origin_area_code == "02" and not self.importer_name:
            missing.append("IMPORTER_NAME")
        if self.origin_area_code == "04" and not self.origin_content:
            missing.append("ORIGIN_CONTENT")
        return missing


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    secret = _raw("NAVER_CLIENT_SECRET").strip('"').strip("'")
    price_raw = os.getenv("DEFAULT_SALE_PRICE")
    default_price: int | None
    if price_raw is None or price_raw.strip() == "":
        default_price = None
    else:
        default_price = _int("DEFAULT_SALE_PRICE", 0)
        if default_price <= 0:
            default_price = None
    settings = Settings(
        root=ROOT,
        dry_run=_bool("DRY_RUN", True),
        gemini_api_key=_raw("GEMINI_API_KEY"),
        gemini_text_model=_raw("GEMINI_TEXT_MODEL", DEFAULT_TEXT_MODEL)
        or DEFAULT_TEXT_MODEL,
        gemini_image_model=_raw("GEMINI_IMAGE_MODEL", DEFAULT_IMAGE_MODEL)
        or DEFAULT_IMAGE_MODEL,
        gemini_image_size=_raw("GEMINI_IMAGE_SIZE", "1K") or "1K",
        naver_client_id=_raw("NAVER_CLIENT_ID"),
        naver_client_secret=secret,
        naver_token_type=_raw("NAVER_TOKEN_TYPE", "SELF") or "SELF",
        naver_account_id=_raw("NAVER_ACCOUNT_ID"),
        leaf_category_id=_raw("LEAF_CATEGORY_ID"),
        shipping_address_id=_optional_int("SHIPPING_ADDRESS_ID"),
        return_address_id=_optional_int("RETURN_ADDRESS_ID"),
        delivery_company=_raw("DELIVERY_COMPANY", "CJGLS") or "CJGLS",
        delivery_attribute_type=_raw("DELIVERY_ATTRIBUTE_TYPE", "NORMAL") or "NORMAL",
        delivery_fee_type=_raw("DELIVERY_FEE_TYPE", "FREE") or "FREE",
        delivery_base_fee=_int("DELIVERY_BASE_FEE", 3000),
        delivery_free_conditional_amount=_int("DELIVERY_FREE_CONDITIONAL_AMOUNT", 30000),
        delivery_fee_pay_type=_raw("DELIVERY_FEE_PAY_TYPE", "PREPAID") or "PREPAID",
        delivery_bundle_group_id=_optional_int("DELIVERY_BUNDLE_GROUP_ID"),
        delivery_area_type=_raw("DELIVERY_AREA_TYPE"),
        area2_extra_fee=_int("AREA2_EXTRA_FEE", 0),
        area3_extra_fee=_int("AREA3_EXTRA_FEE", 0),
        return_delivery_fee=_int("RETURN_DELIVERY_FEE", 3000),
        exchange_delivery_fee=_int("EXCHANGE_DELIVERY_FEE", 6000),
        as_phone=_raw("AS_PHONE"),
        as_guide=_raw("AS_GUIDE", "상품 문의는 스토어 고객센터로 연락해 주세요."),
        as_director=_raw("AS_DIRECTOR"),
        manufacturer_name=_raw("MANUFACTURER_NAME", "상세페이지 참조"),
        origin_area_code=_raw("ORIGIN_AREA_CODE", "03") or "03",
        origin_content=_raw("ORIGIN_CONTENT"),
        importer_name=_raw("IMPORTER_NAME"),
        default_sale_price=default_price,
        default_stock=max(0, _int("DEFAULT_STOCK", 1)),
        minor_purchasable=_bool("MINOR_PURCHASABLE", True),
        naver_shopping_registration=_bool("NAVER_SHOPPING_REGISTRATION", True),
        channel_display_status=_raw("CHANNEL_DISPLAY_STATUS", "ON") or "ON",
        warranty_policy=_raw(
            "WARRANTY_POLICY", "관련 법령 및 소비자분쟁해결기준에 따릅니다."
        ),
        kc_exclusion=_raw("KC_EXCLUSION"),
        max_products=max(1, min(3, _int("MAX_PRODUCTS_PER_RUN", 3))),
        output_image_size=1000,
    )
    settings.validate()
    return settings
