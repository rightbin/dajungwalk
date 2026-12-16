"""google-genai 클라이언트와 이미지 파트 생성.

SDK는 실제로 호출할 때만 불러서, 키 없이 하는 단위 테스트가 설치 여부와 분리됩니다.
"""

from __future__ import annotations

from pathlib import Path

MIME_BY_SUFFIX = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def guess_mime(path: Path) -> str:
    mime = MIME_BY_SUFFIX.get(path.suffix.lower())
    if mime is None:
        raise RuntimeError(f"지원하지 않는 이미지 확장자입니다: {path.name}")
    return mime


def make_genai_client(api_key: str):
    if not api_key.strip():
        raise RuntimeError(
            "GEMINI_API_KEY가 비어 있습니다. .env.example을 .env로 복사한 뒤 키를 넣으세요."
        )
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=180_000),
    )


def image_part(data: bytes, mime: str):
    """원본 사진을 레퍼런스 파트로 붙입니다."""
    from google.genai import types

    if hasattr(types.Part, "from_bytes"):
        return types.Part.from_bytes(data=data, mime_type=mime)
    return types.Part(inline_data=types.Blob(mime_type=mime, data=data))
