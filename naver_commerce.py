"""네이버 커머스 API 인증, 이미지 업로드, 상품 등록.

문서:
- 인증: https://apicenter.commerce.naver.com/docs/auth
- 이미지: POST /v1/product-images/upload
- 상품: POST /v2/products
- 주소록: GET /v1/seller/addressbooks-for-page
- 카테고리: GET /v1/categories

전자서명은 공식 절차를 따릅니다.
password = "{client_id}_{timestamp(ms)}" 를 client_secret(bcrypt 솔트)로 hashpw 한 뒤
standard Base64로 인코딩합니다. 시크릿 원문은 요청에 넣지 않습니다.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import bcrypt
import pybase64
import requests
from PIL import Image

from config import Settings
from models import ProductCopy

logger = logging.getLogger("listing")

BASE_URL = "https://api.commerce.naver.com/external"
UPLOAD_BUDGET_BYTES = 9_000_000


class NaverApiError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        body: str = "",
        trace_id: str = "",
        retryable: bool = False,
    ):
        super().__init__(message)
        self.status = status
        self.body = body
        self.trace_id = trace_id
        self.retryable = retryable


def build_client_secret_sign(client_id: str, client_secret: str, timestamp: int) -> str:
    """bcrypt 전자서명 후 standard Base64.

    커머스API 문서의 예시 솔트는 마지막 문자가 bcrypt 규칙에 맞지 않아
    현재 bcrypt가 거절합니다. 센터에서 발급한 `$2a$` 시크릿은 그대로 동작합니다.
    """
    if not client_secret.startswith("$2"):
        raise NaverApiError(
            "NAVER_CLIENT_SECRET은 $2a$로 시작하는 bcrypt 솔트여야 합니다. "
            "커머스API센터의 애플리케이션 시크릿을 따옴표로 감싸 넣으세요."
        )
    password = f"{client_id}_{timestamp}".encode("utf-8")
    try:
        hashed = bcrypt.hashpw(password, client_secret.encode("utf-8"))
    except ValueError as exc:
        raise NaverApiError(
            "NAVER_CLIENT_SECRET을 bcrypt 솔트로 쓰지 못했습니다. "
            "커머스API센터 애플리케이션 시크릿을 그대로 사용하세요. "
            "문서에 적힌 예시 문자열은 실제 시크릿이 아닙니다."
        ) from exc
    return pybase64.standard_b64encode(hashed).decode("utf-8")


class NaverCommerceClient:
    def __init__(self, settings: Settings, base_url: str = BASE_URL):
        self.settings = settings
        self.base_url = base_url.rstrip("/")
        self._token = ""
        self._expires_at = 0.0

    def get_access_token(self, force: bool = False) -> str:
        now = time.time()
        if not force and self._token and now < self._expires_at - 60:
            return self._token
        timestamp = int(now * 1000)
        sign = build_client_secret_sign(
            self.settings.naver_client_id,
            self.settings.naver_client_secret,
            timestamp,
        )
        form = {
            "client_id": self.settings.naver_client_id,
            "timestamp": str(timestamp),
            "grant_type": "client_credentials",
            "client_secret_sign": sign,
            "type": self.settings.naver_token_type,
        }
        if self.settings.naver_token_type == "SELLER":
            form["account_id"] = self.settings.naver_account_id
        response = requests.post(
            f"{self.base_url}/v1/oauth2/token",
            data=form,
            headers={"Accept": "application/json"},
            timeout=(10, 30),
        )
        if response.status_code >= 400:
            raise NaverApiError(
                "인증 토큰을 받지 못했습니다. 애플리케이션 ID, 시크릿, type=SELF 여부를 확인하세요.",
                status=response.status_code,
                body=response.text[:2000],
                trace_id=_trace_id(response),
            )
        body = response.json()
        token = body.get("access_token")
        if not token:
            raise NaverApiError("인증 응답에 access_token이 없습니다.", body=str(body)[:2000])
        self._token = token
        self._expires_at = now + int(body.get("expires_in") or 10_800)
        return token

    def upload_product_images(self, paths: list[Path]) -> list[str]:
        if not paths:
            raise NaverApiError("업로드할 이미지가 없습니다.")
        if len(paths) > 10:
            raise NaverApiError("이미지 업로드는 한 번에 10장까지입니다.")
        _shrink_for_upload(paths)
        last_error: NaverApiError | None = None
        for attempt in range(2):
            try:
                body = self._upload_once(paths)
                return _image_urls(body)
            except NaverApiError as exc:
                last_error = exc
                if attempt == 0 and (exc.retryable or "진행" in exc.body):
                    logger.info("이미지 업로드를 잠시 뒤 한 번 더 시도합니다.")
                    time.sleep(3)
                    continue
                raise
        raise last_error or NaverApiError("이미지 업로드에 실패했습니다.")

    def register_product(self, payload: dict) -> dict:
        response = self._request(
            "POST",
            "/v2/products",
            json_body=payload,
            timeout=60,
        )
        body = response.json()
        if isinstance(body, dict) and body.get("code") and product_number(body) is None:
            raise NaverApiError(
                "상품 등록이 거절되었습니다.",
                status=response.status_code,
                body=_short_json(body),
                trace_id=_trace_id(response),
            )
        return body

    def list_address_books(self, page: int = 1) -> dict:
        response = self._request(
            "GET",
            "/v1/seller/addressbooks-for-page",
            params={"page": page},
            timeout=30,
        )
        return response.json()

    def list_categories(self) -> dict | list:
        response = self._request("GET", "/v1/categories", timeout=60)
        return response.json()

    def list_bundle_groups(self) -> dict | list:
        response = self._request(
            "GET",
            "/v1/product-delivery-info/bundle-groups",
            timeout=30,
        )
        return response.json()

    def list_notice_types(self, category_id: str = "") -> dict | list:
        params = {"categoryId": category_id} if category_id else None
        response = self._request(
            "GET",
            "/v1/products-for-provided-notice",
            params=params,
            timeout=30,
        )
        return response.json()

    def _upload_once(self, paths: list[Path]) -> dict:
        files = [
            ("imageFiles", (path.name, path.read_bytes(), "image/jpeg"))
            for path in paths
        ]
        response = self._request(
            "POST",
            "/v1/product-images/upload",
            files=files,
            timeout=120,
        )
        return response.json()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
        files=None,
        timeout: int = 60,
    ) -> requests.Response:
        url = f"{self.base_url}{path}"
        last_error: NaverApiError | None = None
        for attempt in range(2):
            token = self.get_access_token(force=attempt > 0 and last_error is not None)
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            }
            response = requests.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                files=files,
                timeout=(10, timeout),
            )
            if response.status_code == 401 and attempt == 0 and _is_auth_failure(response):
                logger.info("인증이 만료되어 토큰을 다시 받습니다. trace=%s", _trace_id(response))
                self._token = ""
                last_error = NaverApiError("인증 만료", status=401, retryable=True)
                continue
            if response.status_code in {429, 500, 503} and attempt == 0:
                last_error = NaverApiError(
                    "잠시 후 다시 시도할 수 있는 응답입니다.",
                    status=response.status_code,
                    body=response.text[:2000],
                    trace_id=_trace_id(response),
                    retryable=True,
                )
                time.sleep(2)
                continue
            if response.status_code >= 400:
                raise NaverApiError(
                    f"{method} {path} 요청이 실패했습니다.",
                    status=response.status_code,
                    body=response.text[:4000],
                    trace_id=_trace_id(response),
                    retryable=response.status_code in {429, 500, 503},
                )
            return response
        raise last_error or NaverApiError(f"{method} {path} 요청이 실패했습니다.")


def build_product_payload(
    settings: Settings,
    copy: ProductCopy,
    name: str,
    image_urls: list[str],
    *,
    sale_price: int,
    stock_quantity: int,
    seller_code: str,
    detail_html: str,
    material: str,
    size_note: str,
) -> dict:
    """v2/products 본문. 이미지 URL과 상세 HTML은 호출하는 쪽에서 넣습니다."""
    if not image_urls:
        raise NaverApiError("상품 이미지 URL이 없습니다.")
    payload = {
        "originProduct": {
            "statusType": "SALE",
            "saleType": "NEW",
            "leafCategoryId": settings.leaf_category_id,
            "name": name[:100],
            "detailContent": detail_html,
            "images": _image_block(image_urls),
            "salePrice": sale_price,
            "stockQuantity": stock_quantity,
            "deliveryInfo": build_delivery_info(settings),
            "detailAttribute": build_detail_attribute(
                settings,
                copy,
                name,
                material=material,
                size_note=size_note,
                seller_code=seller_code,
            ),
        },
        "smartstoreChannelProduct": {
            "naverShoppingRegistration": settings.naver_shopping_registration,
            "channelProductDisplayStatusType": settings.channel_display_status,
        },
    }
    return payload


def build_delivery_info(settings: Settings) -> dict:
    info: dict = {
        "deliveryType": "DELIVERY",
        "deliveryAttributeType": settings.delivery_attribute_type,
        "deliveryCompany": settings.delivery_company,
        "deliveryFee": build_delivery_fee(settings),
        "claimDeliveryInfo": build_claim_delivery_info(settings),
    }
    if settings.delivery_bundle_group_id is not None:
        info["deliveryBundleGroupUsable"] = True
        info["deliveryBundleGroupId"] = settings.delivery_bundle_group_id
    return info


def build_delivery_fee(settings: Settings) -> dict:
    fee: dict = {"deliveryFeeType": settings.delivery_fee_type}
    if settings.delivery_fee_type == "FREE":
        return fee
    fee["baseFee"] = settings.delivery_base_fee
    fee["deliveryFeePayType"] = settings.delivery_fee_pay_type
    if settings.delivery_fee_type == "CONDITIONAL_FREE":
        fee["freeConditionalAmount"] = settings.delivery_free_conditional_amount
    if settings.delivery_area_type in {"AREA_2", "AREA_3"}:
        area = {
            "deliveryAreaType": settings.delivery_area_type,
            "area2extraFee": settings.area2_extra_fee,
        }
        if settings.delivery_area_type == "AREA_3":
            area["area3extraFee"] = settings.area3_extra_fee
        fee["deliveryFeeByArea"] = area
    return fee


def build_claim_delivery_info(settings: Settings) -> dict:
    claim: dict = {
        "returnDeliveryCompanyPriorityType": "PRIMARY",
        "returnDeliveryFee": settings.return_delivery_fee,
        "exchangeDeliveryFee": settings.exchange_delivery_fee,
    }
    if settings.shipping_address_id is not None:
        claim["shippingAddressId"] = settings.shipping_address_id
    if settings.return_address_id is not None:
        claim["returnAddressId"] = settings.return_address_id
    return claim


def build_detail_attribute(
    settings: Settings,
    copy: ProductCopy,
    name: str,
    *,
    material: str,
    size_note: str,
    seller_code: str,
) -> dict:
    attribute: dict = {
        "afterServiceInfo": {
            "afterServiceTelephoneNumber": settings.as_phone or "미입력",
            "afterServiceGuideContent": settings.as_guide,
        },
        "originAreaInfo": _origin_area(settings),
        "minorPurchasable": settings.minor_purchasable,
        "seoInfo": {
            "pageTitle": name[:100],
            "metaDescription": " ".join(copy.intro.split())[:160],
            "sellerTags": [{"text": tag[:30]} for tag in copy.seller_tags[:10]],
        },
        "productInfoProvidedNotice": build_fashion_notice(
            settings,
            copy,
            material=material,
            size_note=size_note,
        ),
    }
    # 타사 브랜드명은 검색 속성에 넣지 않습니다. 제조사명만 스토어 설정값을 사용합니다.
    manufacturer = settings.manufacturer_name.strip()
    if manufacturer:
        attribute["naverShoppingSearchInfo"] = {"manufacturerName": manufacturer[:100]}
    if seller_code:
        attribute["sellerCodeInfo"] = {"sellerManagementCode": seller_code[:40]}
    if settings.kc_exclusion:
        attribute["kcCertifiedProductExclusionYn"] = settings.kc_exclusion
    return attribute


def build_fashion_notice(
    settings: Settings,
    copy: ProductCopy,
    *,
    material: str,
    size_note: str,
) -> dict:
    """패션잡화(모자/벨트/액세서리) 고시. 안경테 기본값입니다."""
    material_text = material.strip() or "정확한 소재명은 사진으로 확정하지 않아 적지 않음"
    size_text = size_note.strip() or "실측 치수는 사진으로 확정하지 않음"
    caution = copy.caution.strip() or "강한 열과 충격을 피하고, 착용감은 사람마다 다를 수 있습니다."
    return {
        "productInfoProvidedNoticeType": "FASHION_ITEMS",
        "fashionItems": {
            "returnCostReason": "0",
            "noRefundReason": "0",
            "qualityAssuranceStandard": "0",
            "compensationProcedure": "0",
            "troubleShootingContents": "0",
            "type": "안경테",
            "material": material_text[:1500],
            "size": size_text[:200],
            "manufacturer": settings.manufacturer_name[:200] or "상세페이지 참조",
            "caution": caution[:1500],
            "warrantyPolicy": settings.warranty_policy[:1500],
            "afterServiceDirector": settings.resolved_as_director()[:200],
        },
    }


def _origin_area(settings: Settings) -> dict:
    origin: dict = {"originAreaCode": settings.origin_area_code}
    if settings.origin_area_code == "04" and settings.origin_content:
        origin["content"] = settings.origin_content
    if settings.origin_area_code == "02" and settings.importer_name:
        origin["importer"] = settings.importer_name
    return origin


def _image_block(urls: list[str]) -> dict:
    block: dict = {"representativeImage": {"url": urls[0]}}
    optional = [{"url": url} for url in urls[1:10]]
    if optional:
        block["optionalImages"] = optional
    return block


def product_number(body: dict) -> str | None:
    for key in ("originProductNo", "smartstoreChannelProductNo"):
        if body.get(key):
            return str(body[key])
    for nested_key in ("data", "originProduct"):
        nested = body.get(nested_key)
        if isinstance(nested, dict) and nested.get("originProductNo"):
            return str(nested["originProductNo"])
    return None


def _image_urls(body: dict) -> list[str]:
    images = body.get("images") if isinstance(body, dict) else None
    if not isinstance(images, list):
        raise NaverApiError(
            "이미지 업로드 응답에 images 배열이 없습니다.",
            body=_short_json(body),
        )
    urls: list[str] = []
    for item in images:
        if isinstance(item, dict) and item.get("url"):
            urls.append(str(item["url"]))
        elif isinstance(item, str) and item:
            urls.append(item)
    if not urls:
        raise NaverApiError("이미지 업로드 응답에 URL이 없습니다.", body=_short_json(body))
    return urls


def _shrink_for_upload(paths: list[Path]) -> None:
    def total() -> int:
        return sum(path.stat().st_size for path in paths)

    quality = 85
    while total() >= UPLOAD_BUDGET_BYTES and quality >= 50:
        for path in paths:
            with Image.open(path) as image:
                image.convert("RGB").save(path, "JPEG", quality=quality, optimize=True)
        quality -= 10
    if total() >= 10_000_000:
        raise NaverApiError("이미지 합계가 10MB 이상이라 업로드할 수 없습니다.")


def _is_auth_failure(response: requests.Response) -> bool:
    try:
        body = response.json()
    except ValueError:
        return True
    if not isinstance(body, dict):
        return True
    return body.get("code") in {None, "GW.AUTHN", "UNAUTHORIZED"}


def _trace_id(response: requests.Response) -> str:
    return (
        response.headers.get("GNCP-GW-Trace-ID")
        or response.headers.get("gncp-gw-trace-id")
        or ""
    )


def _short_json(body) -> str:
    import json

    try:
        return json.dumps(body, ensure_ascii=False)[:2000]
    except TypeError:
        return str(body)[:2000]
