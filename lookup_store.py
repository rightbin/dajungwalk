"""스마트스토어의 주소록, 카테고리, 묶음배송 그룹 번호를 조회합니다.

실등록 전에 LEAF_CATEGORY_ID, SHIPPING_ADDRESS_ID, RETURN_ADDRESS_ID,
DELIVERY_BUNDLE_GROUP_ID를 채울 때 사용합니다. 상품은 등록하지 않습니다.
"""

from __future__ import annotations

import argparse
import json
import sys

from config import load_settings
from naver_commerce import NaverApiError, NaverCommerceClient


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="네이버 커머스 스토어 ID를 조회합니다.")
    parser.add_argument("--keyword", default="안경", help="카테고리 이름에 포함할 단어")
    parser.add_argument("--page", type=int, default=1, help="주소록 페이지 번호")
    args = parser.parse_args(argv)
    settings = load_settings()
    if not settings.naver_client_id or not settings.naver_client_secret:
        print(
            "NAVER_CLIENT_ID와 NAVER_CLIENT_SECRET이 없습니다. .env를 먼저 채우세요.",
            file=sys.stderr,
        )
        return 2
    client = NaverCommerceClient(settings)
    print("=== 주소록 ===")
    _print_call(lambda: _print_addresses(client.list_address_books(args.page)))
    print("\n=== 카테고리 ===")
    _print_call(lambda: _print_categories(client.list_categories(), args.keyword))
    print("\n=== 묶음배송 그룹 ===")
    _print_call(lambda: _print_bundle_groups(client.list_bundle_groups()))
    print("\n=== 상품정보제공고시 후보 ===")
    _print_call(
        lambda: _print_notices(
            client.list_notice_types(settings.leaf_category_id)
        )
    )
    print(
        "\n안경테는 보통 리프 카테고리와 함께 FASHION_ITEMS(패션잡화) 고시를 사용합니다. "
        "조회 결과의 last=true 인 안경테 번호를 LEAF_CATEGORY_ID에 넣으세요."
    )
    return 0


def _print_call(action) -> None:
    try:
        action()
    except NaverApiError as exc:
        print(f"조회 실패 ({exc.status}): {exc}")
        if exc.trace_id:
            print(f"trace: {exc.trace_id}")
        if exc.body:
            print(exc.body[:1500])
    except Exception as exc:
        print(f"조회 실패: {exc}")


def _print_addresses(body) -> None:
    books = list(_walk_addresses(body))
    if not books:
        print("주소록 항목을 찾지 못했습니다. 원본 응답 일부를 출력합니다.")
        print(_dump(body)[:2000])
        return
    for book in books:
        number = book.get("addressBookNo") or book.get("addressBookNumber") or book.get("id")
        address_type = book.get("addressType") or book.get("addressBookType") or ""
        name = book.get("name") or book.get("addressBookName") or ""
        base = book.get("baseAddress") or book.get("address") or ""
        print(f"- 번호 {number} | 유형 {address_type} | {name} | {base}")
    print("출고지는 SHIPPING_ADDRESS_ID, 반품·교환지는 RETURN_ADDRESS_ID에 넣습니다.")


def _print_categories(body, keyword: str) -> None:
    matches = []
    for item in _walk_categories(body):
        name = str(item.get("wholeCategoryName") or item.get("name") or "")
        if keyword and keyword not in name and keyword not in str(item.get("name") or ""):
            continue
        matches.append(item)
    leaves = [item for item in matches if item.get("last") is True]
    shown = leaves or matches
    if not shown:
        print(f"'{keyword}'가 들어간 카테고리가 없습니다. --keyword 값을 바꿔 보세요.")
        return
    for item in shown[:40]:
        leaf = "리프" if item.get("last") else "상위"
        print(f"- {item.get('id')} | {leaf} | {item.get('wholeCategoryName') or item.get('name')}")
    if len(shown) > 40:
        print(f"... 외 {len(shown) - 40}개")


def _print_bundle_groups(body) -> None:
    groups = list(_walk_groups(body))
    if not groups:
        print("묶음배송 그룹이 없거나 응답 형식이 다릅니다.")
        print(_dump(body)[:1500])
        return
    for group in groups:
        number = (
            group.get("deliveryBundleGroupId")
            or group.get("id")
            or group.get("groupId")
        )
        name = group.get("name") or group.get("groupName") or ""
        print(f"- 번호 {number} | {name}")
    print("사용할 번호가 있으면 DELIVERY_BUNDLE_GROUP_ID에 넣습니다. 없으면 비워 두세요.")


def _print_notices(body) -> None:
    text = _dump(body)
    if "FASHION_ITEMS" in text:
        print("이 조회에서 FASHION_ITEMS(패션잡화)를 찾았습니다. 프로젝트 기본 고시와 같습니다.")
    else:
        print("응답에 FASHION_ITEMS가 보이지 않습니다. 카테고리가 다른 고시를 요구할 수 있습니다.")
    print(text[:2000])


def _walk_addresses(obj):
    if isinstance(obj, dict):
        if any(key in obj for key in ("addressBookNo", "addressBookNumber")):
            yield obj
        for value in obj.values():
            yield from _walk_addresses(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_addresses(item)


def _walk_categories(obj):
    if isinstance(obj, dict):
        if "id" in obj and ("name" in obj or "wholeCategoryName" in obj):
            yield obj
        for value in obj.values():
            yield from _walk_categories(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_categories(item)


def _walk_groups(obj):
    if isinstance(obj, dict):
        if any(key in obj for key in ("deliveryBundleGroupId", "groupName")):
            yield obj
        for value in obj.values():
            yield from _walk_groups(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_groups(item)


def _dump(body) -> str:
    try:
        return json.dumps(body, ensure_ascii=False, indent=2)
    except TypeError:
        return str(body)


if __name__ == "__main__":
    raise SystemExit(main())
