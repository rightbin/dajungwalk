"""하루 최대 3개의 안경테를 검수 산출물로 저장하거나 스마트스토어에 등록합니다."""

from __future__ import annotations

import argparse
import sys

from config import load_settings
from pipeline import run_daily


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio()
    parser = argparse.ArgumentParser(
        description="input_products의 안경테 사진을 최대 3개까지 처리합니다. 실등록 여부는 .env의 DRY_RUN이 결정합니다."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="이번에 처리할 개수. 1에서 3까지. 생략하면 .env 또는 3.",
    )
    args = parser.parse_args(argv)
    settings = load_settings()
    if args.limit is not None:
        settings.max_products = max(1, min(3, args.limit))
    try:
        return run_daily(settings)
    except Exception as exc:
        print(f"실행을 마치지 못했습니다: {exc}", file=sys.stderr)
        return 2


def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except Exception:
            continue


if __name__ == "__main__":
    raise SystemExit(main())
