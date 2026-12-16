"""연출 사진 3종과 상세글에 넣는 지시문.

이미지 지시문은 코드가 고정해서 만듭니다. 모델이 브랜드 문장을 끼워 넣지 못하게 하기 위해서입니다.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Shot:
    key: str
    filename: str
    title: str
    alt: str
    instruction: str
    person_generation: str


PRESERVE = """
The attached photo is the only reference for this eyeglass frame.
Keep the full rim silhouette, the color family, the bridge, the temples, and the nose pads.
Do not redesign the frame, do not recolor it, and do not add decorations that are absent from the reference.
Do not draw logos, monograms, hallmarks, engraved letters, or readable words.
Do not imitate a commercial brand, a designer, or a house.
No watermark, no packaging, no second pair of glasses.
Photorealistic square 1:1 catalog photo, with the frame in sharp focus.
""".strip()


SHOTS: tuple[Shot, ...] = (
    Shot(
        key="studio",
        filename="01_studio.jpg",
        title="스튜디오 컷",
        alt="화이트와 그레이 배경의 안경테 스튜디오 사진",
        instruction=(
            "Clean studio product photo on a seamless background that fades from white to light gray. "
            "Soft even light. Center the frame. Show the entire front, with both temples slightly open "
            "so the silhouette is easy to read."
        ),
        person_generation="DONT_ALLOW",
    ),
    Shot(
        key="detail",
        filename="02_detail.jpg",
        title="디테일 컷",
        alt="힌지와 코받침을 보여주는 안경테 근접 사진",
        instruction=(
            "Tight close-up of the hinge and the nose pad of this same frame. "
            "Keep enough of the rim visible that the shape and color still match the reference. "
            "Use a neutral light gray background and soft light."
        ),
        person_generation="DONT_ALLOW",
    ),
    Shot(
        key="wearing",
        filename="03_wearing.jpg",
        title="자연광 착용 컷",
        alt="자연광에서 성인 모델이 안경테를 착용한 사진",
        instruction=(
            "One fictional adult wearing this same frame in soft natural daylight, beside a window or outdoors. "
            "The wearer is an adult, not a child or a teenager, and is not a celebrity or a real identifiable person. "
            "Neutral catalog expression and ordinary clothing. No readable clothing marks, no brand backdrop, "
            "and no sexualized pose. Show the face and the frame together."
        ),
        person_generation="ALLOW_ADULT",
    ),
)


def build_image_prompt(shot: Shot, keywords: list[str]) -> str:
    if keywords:
        hint = (
            "Seller filename hints about shape, color, or general appearance only: "
            + ", ".join(keywords)
            + ". If a hint disagrees with the reference photo, follow the photo."
        )
    else:
        hint = "There are no filename hints. Follow the reference photo only."
    return "\n\n".join([PRESERVE, shot.instruction, hint])


def build_copy_prompt(keywords: list[str], earlier_hits: list[str] | None = None) -> str:
    hints = ", ".join(keywords) if keywords else "없음"
    retry = ""
    if earlier_hits:
        joined = ", ".join(earlier_hits[:12])
        retry = (
            f"\n이전 응답에 금지 표현이 있었습니다: {joined}. "
            "그 단어와 같은 뜻의 브랜드 비유 없이 다시 작성하세요.\n"
        )
    return f"""당신은 안경테 스마트스토어 상세를 쓰는 작성자입니다. 첨부 사진은 판매할 안경테 원본입니다.
{retry}
파일명에서 걸러 낸 형태·색·외관 단어: {hints}
이 단어는 판매자가 파일명에 적어 둔 힌트입니다. 사진과 다르면 사진을 따릅니다.

작성 규칙:
1. 상품명, 문장, 태그에는 타사 브랜드, 디자이너, 로고, 매장 이름을 넣지 않습니다. 다른 제품을 떠올리게 하는 접미 표현도 넣지 않습니다. '스타일'이라는 단어와 '풍'으로 끝나는 비유를 쓰지 않습니다.
2. 형태, 색감, 두께, 광택처럼 사진에서 보이는 특징과 일반적인 착용 팁만 씁니다.
3. 원산지, 무게, 특수 코팅, 블루라이트, 변색, 편광, 도수, 렌즈 굴절, 합금 이름, 가격은 쓰지 않습니다. 금속 광택이나 플라스틱처럼 눈에 보이는 인상만 적습니다.
4. 시력 교정, 의료 효과, 순위, 최저가, 품절 임박 같은 문구를 쓰지 않습니다.
5. 평이한 한국어 문장으로 씁니다. HTML과 마크다운 기호를 넣지 않습니다.
6. 상품명 후보는 서로 다르게 3개입니다. 각 이름은 100자 이하이며 형태와 색 위주입니다.
7. 태그는 10개 이하의 짧은 단어입니다.
8. 얼굴형 안내는 모든 사람에게 같다는 단정 없이, 일반적인 착용 팁으로 씁니다.
"""
