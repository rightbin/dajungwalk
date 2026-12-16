"""원본 안경테 사진을 레퍼런스로 1:1 연출 사진 3장을 만듭니다."""

from __future__ import annotations

import base64
import logging
from io import BytesIO
from pathlib import Path

from PIL import Image

from config import Settings
from gemini_client import guess_mime, image_part, make_genai_client
from prompts import SHOTS, Shot, build_image_prompt

logger = logging.getLogger("listing")


class GeminiImageGenerator:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    def generate_images(
        self, source: Path, keywords: list[str], dest_dir: Path
    ) -> list[Path]:
        dest_dir.mkdir(parents=True, exist_ok=True)
        prompts = [(shot, build_image_prompt(shot, keywords)) for shot in SHOTS]
        (dest_dir / "image_prompts.txt").write_text(
            "\n\n-----\n\n".join(f"[{shot.title}]\n{prompt}" for shot, prompt in prompts),
            encoding="utf-8",
        )
        source_bytes = source.read_bytes()
        mime = guess_mime(source)
        saved: list[Path] = []
        for shot, prompt in prompts:
            logger.info("연출 사진 생성: %s / %s", source.name, shot.title)
            raw = self._generate_raw(prompt, source_bytes, mime, shot)
            destination = dest_dir / shot.filename
            normalize_square_jpeg(raw, destination, self.settings.output_image_size)
            saved.append(destination)
        return saved

    def _client_or_create(self):
        if self._client is None:
            self._client = make_genai_client(self.settings.gemini_api_key)
        return self._client

    def _generate_raw(self, prompt: str, source_bytes: bytes, mime: str, shot: Shot) -> bytes:
        from google.genai import types

        client = self._client_or_create()
        contents = [image_part(source_bytes, mime), prompt]
        last_error: Exception | None = None
        use_people_settings = True
        for _attempt in range(2):
            config = _image_config(
                types,
                self.settings.gemini_image_size,
                shot,
                use_people_settings,
            )
            try:
                response = client.models.generate_content(
                    model=self.settings.gemini_image_model,
                    contents=contents,
                    config=config,
                )
                return _image_bytes_from_response(response)
            except Exception as exc:
                last_error = exc
                if use_people_settings and _config_rejected(exc):
                    logger.warning(
                        "%s 이미지 설정이 거절되어 비율만 지정해 다시 요청합니다: %s",
                        shot.title,
                        exc,
                    )
                    use_people_settings = False
                    continue
                if _attempt == 0:
                    logger.warning("%s 이미지 응답이 없어 한 번 더 요청합니다: %s", shot.title, exc)
                    continue
                break
        raise RuntimeError(f"{shot.title} 이미지를 만들지 못했습니다: {last_error}")


def normalize_square_jpeg(raw: bytes, dest: Path, size: int = 1000) -> None:
    """스마트스토어 권장 1000x1000 JPEG로 맞춥니다."""
    with Image.open(BytesIO(raw)) as image:
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        square = _center_square(background)
        resized = square.resize((size, size), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    resized.save(dest, "JPEG", quality=90, optimize=True)


def _center_square(image: Image.Image) -> Image.Image:
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    return image.crop((left, top, left + side, top + side))


def _image_config(types, image_size: str, shot: Shot, use_people_settings: bool) -> object:
    image_kwargs: dict = {"aspect_ratio": "1:1", "image_size": image_size}
    fields = getattr(types.ImageConfig, "model_fields", {})
    if use_people_settings and "person_generation" in fields:
        image_kwargs["person_generation"] = shot.person_generation
    if use_people_settings and "prominent_people" in fields:
        image_kwargs["prominent_people"] = "BLOCK_PROMINENT_PEOPLE"
    return types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"],
        image_config=types.ImageConfig(**image_kwargs),
    )


def _config_rejected(exc: Exception) -> bool:
    text = str(exc).lower()
    markers = (
        "person generation",
        "persongeneration",
        "person_generation",
        "prominent",
        "image_config",
        "imageconfig",
        "unknown field",
        "extra inputs",
    )
    return any(marker in text for marker in markers)


def _image_bytes_from_response(response) -> bytes:
    parts = []
    candidates = getattr(response, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        if content is not None:
            parts = list(getattr(content, "parts", None) or [])
    if not parts:
        parts = list(getattr(response, "parts", None) or [])
    data = None
    for part in parts:
        if getattr(part, "thought", False):
            continue
        inline = getattr(part, "inline_data", None)
        if inline is None or not getattr(inline, "data", None):
            continue
        raw = inline.data
        if isinstance(raw, str):
            raw = base64.b64decode(raw)
        data = raw
    if not data:
        raise RuntimeError("이미지 응답에 그림 데이터가 없습니다.")
    return data
