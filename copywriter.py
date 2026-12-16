"""원본 사진과 파일명 힌트로 상품명 후보와 상세글을 만듭니다."""

from __future__ import annotations

import logging
from pathlib import Path

from config import Settings
from gemini_client import guess_mime, image_part, make_genai_client
from models import CopyResult, ProductCopy
from prompts import build_copy_prompt
from safety import keywords_from_stem, violations

logger = logging.getLogger("listing")

DEFAULT_CAUTION = "강한 열과 충격을 피하고, 렌즈 면을 세게 문지르지 마세요. 착용감은 사람마다 다를 수 있습니다."
DEFAULT_INTRO = (
    "사진 속 안경테의 형태와 색을 기준으로 정리한 소개입니다. "
    "보이는 윤곽과 색감 외의 사양은 적지 않았습니다."
)
DEFAULT_SUMMARY = "전체 테 형태와 색감은 등록 전 원본 사진과 함께 확인해 주세요."
DEFAULT_TIPS = (
    "얼굴이 각진 편이면 곡선이 있는 테가 부드러워 보일 수 있고, "
    "얼굴이 둥근 편이면 각진 테가 윤곽을 정리해 주는 느낌이 들 수 있습니다. "
    "콧대와 관자놀이 폭에 맞춰 착용해 보고, 흘러내리면 코받침과 템플 끝을 판매자에게 문의하세요. "
    "이 안내는 일반적인 착용 팁이며 의료적 효과를 뜻하지 않습니다."
)
DEFAULT_COLOR = "색상은 원본 사진을 기준으로 확인해 주세요."
DEFAULT_SHAPE = "테 형태는 원본 사진을 기준으로 확인해 주세요."


class GeminiCopywriter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    def generate_copy(self, source: Path, keywords: list[str]) -> CopyResult:
        earlier: list[str] = []
        last_raw: ProductCopy | None = None
        for attempt in range(2):
            prompt = build_copy_prompt(keywords, earlier or None)
            try:
                last_raw = self._call(source, prompt)
            except Exception as exc:
                logger.warning("상세글 생성 실패, 안전 문장으로 대체할 수 있습니다: %s", exc)
                earlier = ["응답 형식"]
                continue
            hits = _collect_hits(last_raw)
            if not hits:
                return coerce_copy(last_raw, keywords)
            logger.info("상세글 금지 표현 재작성: %s", ", ".join(hits[:8]))
            earlier = hits
            if attempt == 1:
                break
        if last_raw is None:
            logger.info("상세글 모델을 쓰지 못하고 기본 문장을 사용합니다: %s", source.name)
            return CopyResult(copy=fallback_copy(keywords), replaced_fields=["전체"])
        return coerce_copy(last_raw, keywords)

    def _call(self, source: Path, prompt: str) -> ProductCopy:
        from google.genai import types

        if self._client is None:
            self._client = make_genai_client(self.settings.gemini_api_key)
        response = self._client.models.generate_content(
            model=self.settings.gemini_text_model,
            contents=[image_part(source.read_bytes(), guess_mime(source)), prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=ProductCopy.model_json_schema(),
                temperature=0.4,
            ),
        )
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, ProductCopy):
            return parsed
        if isinstance(parsed, dict):
            return ProductCopy.model_validate(parsed)
        text = getattr(response, "text", None) or ""
        if not text.strip():
            raise RuntimeError("상세글 응답이 비어 있습니다.")
        return ProductCopy.model_validate_json(text)


def fallback_copy(keywords: list[str] | None = None) -> ProductCopy:
    keywords = keywords or keywords_from_stem("")
    summary = DEFAULT_SUMMARY
    if keywords:
        summary = (
            "파일명 힌트: "
            + ", ".join(keywords)
            + ". 정확한 소재명과 치수는 사진만으로 단정하지 않습니다."
        )
    return ProductCopy(
        name_candidates=fallback_names(keywords),
        intro=DEFAULT_INTRO,
        material_design_summary=summary,
        face_and_wearing_tips=DEFAULT_TIPS,
        visible_color=DEFAULT_COLOR,
        visible_shape=DEFAULT_SHAPE,
        caution=DEFAULT_CAUTION,
        seller_tags=_fallback_tags(keywords),
    )


def fallback_names(keywords: list[str]) -> list[str]:
    base = " ".join(keywords[:3]).strip() or "베이직"
    names = [
        f"{base} 안경테",
        f"{base} 프레임",
        f"일상 착용 {base} 안경테",
    ]
    unique: list[str] = []
    for name in names:
        cleaned = " ".join(name.split())[:100]
        if cleaned not in unique:
            unique.append(cleaned)
    while len(unique) < 3:
        unique.append(f"안경테 {len(unique) + 1}")
    return unique[:3]


def coerce_copy(raw: ProductCopy, keywords: list[str]) -> CopyResult:
    """금지 표현이 남은 칸만 기본 문장으로 바꿉니다."""
    fallback = fallback_copy(keywords)
    replaced: list[str] = []

    names = []
    for name in raw.name_candidates:
        cleaned = " ".join(name.split())[:100]
        if cleaned and not violations(cleaned):
            names.append(cleaned)
    if len(names) < 3:
        replaced.append("name_candidates")
        for candidate in fallback.name_candidates:
            if candidate not in names:
                names.append(candidate)
            if len(names) == 3:
                break
    names = names[:3]

    def pick(field: str, value: str, fallback_value: str) -> str:
        cleaned = value.strip()
        if cleaned and not violations(cleaned):
            return cleaned[:800]
        replaced.append(field)
        return fallback_value

    tags = []
    for tag in raw.seller_tags:
        cleaned = " ".join(tag.split())[:30]
        if cleaned and not violations(cleaned) and cleaned not in tags:
            tags.append(cleaned)
        if len(tags) == 10:
            break
    if not tags:
        replaced.append("seller_tags")
        tags = fallback.seller_tags

    copy = ProductCopy(
        name_candidates=names,
        intro=pick("intro", raw.intro, fallback.intro),
        material_design_summary=pick(
            "material_design_summary",
            raw.material_design_summary,
            fallback.material_design_summary,
        ),
        face_and_wearing_tips=pick(
            "face_and_wearing_tips",
            raw.face_and_wearing_tips,
            fallback.face_and_wearing_tips,
        ),
        visible_color=pick("visible_color", raw.visible_color, fallback.visible_color),
        visible_shape=pick("visible_shape", raw.visible_shape, fallback.visible_shape),
        caution=pick("caution", raw.caution, fallback.caution),
        seller_tags=tags[:10],
    )
    return CopyResult(copy=copy, replaced_fields=replaced)


def _fallback_tags(keywords: list[str]) -> list[str]:
    tags = ["안경테"]
    for keyword in keywords:
        if keyword not in tags:
            tags.append(keyword)
    return tags[:10]


def _collect_hits(copy: ProductCopy) -> list[str]:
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
    hits: list[str] = []
    for text in texts:
        for hit in violations(text):
            if hit not in hits:
                hits.append(hit)
    return hits
