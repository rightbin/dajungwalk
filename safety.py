"""상품명, 상세글, 파일명에서 브랜드와 추측 스펙을 걸러 냅니다."""

from __future__ import annotations

import re

# 프롬프트가 1차 방지선이고, 이 목록은 결과가 새어 나가지 않게 하는 그물입니다.
# 짧은 이름은 문장 한가운데 다른 단어와 겹치지 않게 토큰으로만 찾습니다.
BRANDS: tuple[str, ...] = (
    "ray-ban",
    "rayban",
    "레이밴",
    "레이반",
    "레이벤",
    "oakley",
    "오클리",
    "gentle monster",
    "gentlemonster",
    "젠틀몬스터",
    "cartier",
    "까르띠에",
    "카르티에",
    "chanel",
    "샤넬",
    "gucci",
    "구찌",
    "dior",
    "디올",
    "prada",
    "프라다",
    "tom ford",
    "tomford",
    "톰포드",
    "lindberg",
    "린드버그",
    "moscot",
    "모스콧",
    "oliver peoples",
    "oliverpeoples",
    "올리버피플스",
    "mykita",
    "마이키타",
    "ic berlin",
    "icberlin",
    "아이씨베를린",
    "maui jim",
    "mauijim",
    "마우이짐",
    "persol",
    "페르솔",
    "burberry",
    "버버리",
    "louis vuitton",
    "louisvuitton",
    "루이비통",
    "celine",
    "셀린느",
    "셀린",
    "saint laurent",
    "saintlaurent",
    "생로랑",
    "balenciaga",
    "발렌시아가",
    "bottega veneta",
    "bottegaveneta",
    "보테가",
    "versace",
    "베르사체",
    "giorgio armani",
    "조르지오아르마니",
    "armani",
    "아르마니",
    "carrera",
    "까레라",
    "카레라",
    "nike",
    "나이키",
    "adidas",
    "아디다스",
    "supreme",
    "슈프림",
    "chrome hearts",
    "chromehearts",
    "크롬하츠",
    "montblanc",
    "몽블랑",
    "tiffany",
    "티파니",
    "fendi",
    "펜디",
    "loewe",
    "로에베",
    "jacquemus",
    "자크뮈스",
    "miu miu",
    "miumiu",
    "미우미우",
    "thom browne",
    "톰브라운",
    "garrett leight",
    "가렛라이트",
    "matsuda",
    "마츠다",
    "eyevan",
    "아이반",
    "owndays",
    "온데이즈",
    "포나인즈",
    "silhouettesunglasses",
    "ysl",
    "lv",
    "jins",
    "진스",
    "zoff",
    "조프",
    "police",
    "폴리스",
)

# 파일명에서 형태, 색, 눈에 보이는 외관만 꺼냅니다. 합금명이나 코팅은 넣지 않습니다.
ALLOWLIST: dict[str, str] = {
    "오버사이즈": "오버사이즈",
    "oversized": "오버사이즈",
    "웰링턴": "웰링턴",
    "wellington": "웰링턴",
    "하금테": "하금테",
    "반무테": "반무테",
    "캣아이": "캣아이",
    "cateye": "캣아이",
    "cat-eye": "캣아이",
    "cat eye": "캣아이",
    "보스턴": "보스턴",
    "boston": "보스턴",
    "스퀘어": "스퀘어",
    "square": "스퀘어",
    "직사각": "직사각",
    "라운드": "라운드",
    "round": "라운드",
    "원형": "원형",
    "타원": "타원",
    "oval": "타원",
    "사각": "사각",
    "풀테": "풀테",
    "무테": "무테",
    "와이드": "와이드",
    "wide": "와이드",
    "슬림": "슬림",
    "slim": "슬림",
    "두꺼운": "두꺼운",
    "얇은": "얇은",
    "thick": "두꺼운",
    "thin": "얇은",
    "콤비": "콤비",
    "플라스틱": "플라스틱",
    "plastic": "플라스틱",
    "메탈": "메탈",
    "metal": "메탈",
    "금속": "금속",
    "아이보리": "아이보리",
    "ivory": "아이보리",
    "버건디": "버건디",
    "burgundy": "버건디",
    "클리어": "클리어",
    "clear": "클리어",
    "transparent": "투명",
    "브라운": "브라운",
    "brown": "브라운",
    "네이비": "네이비",
    "navy": "네이비",
    "베이지": "베이지",
    "beige": "베이지",
    "올리브": "올리브",
    "olive": "올리브",
    "블랙": "블랙",
    "black": "블랙",
    "화이트": "화이트",
    "white": "화이트",
    "그레이": "그레이",
    "grey": "그레이",
    "gray": "그레이",
    "실버": "실버",
    "silver": "실버",
    "골드": "골드",
    "gold": "골드",
    "그린": "그린",
    "green": "그린",
    "블루": "블루",
    "blue": "블루",
    "와인": "와인",
    "퍼플": "퍼플",
    "purple": "퍼플",
    "핑크": "핑크",
    "pink": "핑크",
    "카키": "카키",
    "khaki": "카키",
    "레드": "레드",
    "red": "레드",
    "옐로": "옐로",
    "yellow": "옐로",
    "오렌지": "오렌지",
    "orange": "오렌지",
    "호피": "호피",
    "토터스": "토터스",
    "tortoise": "토터스",
    "데미": "데미",
    "demi": "데미",
    "투명": "투명",
    "매트": "매트",
    "matte": "매트",
    "무광": "무광",
    "유광": "유광",
    "광택": "광택",
    "좁은": "좁은",
}

STEM_STRIPS: tuple[str, ...] = (
    "블루라이트",
    "자외선차단",
    "자외선",
    "변색렌즈",
    "변색",
    "편광",
    "도수",
    "코팅",
    "uv400",
    "uv",
)

HYPE_PHRASES: tuple[str, ...] = (
    "1위",
    "국내최고",
    "세계최고",
    "최저가",
    "품절임박",
    "레플리카",
    "짝퉁",
    "미러급",
    "이미테이션",
    "정품",
    "병행수입",
)

SPEC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\d+(?:\.\d+)?\s*(?:g|그램)\b", re.IGNORECASE), "무게"),
    (re.compile(r"도수|디옵터|\bSPH\b|\bCYL\b", re.IGNORECASE), "도수"),
    (
        re.compile(
            r"블루라이트|자외선\s*차단|무반사|변색렌즈|변색\s*렌즈|광변색|편광|"
            r"UV\s*400|특수\s*코팅|발수\s*코팅|하드\s*코팅",
            re.IGNORECASE,
        ),
        "코팅·렌즈",
    ),
    (
        re.compile(
            r"원산지\s*[:는은]\s*(?:한국|대한민국|중국|일본|이탈리아|프랑스|독일|미국|베트남|국산|수입)"
        ),
        "원산지",
    ),
    (
        re.compile(
            r"티타늄|베타티탄|울템|TR-?90|아세테이트|셀룰로이드|스테인리스|"
            r"스테인레스|금도금|은도금|형상기억|메모리\s*메탈",
            re.IGNORECASE,
        ),
        "특정 소재명",
    ),
    (re.compile(r"\d[\d,]*\s*원"), "가격"),
    (re.compile(r"시력\s*교정|의료기기|치료\s*효과"), "의료 표현"),
)

_STYLE_ATTACHED = re.compile(r"[가-힣A-Za-z0-9]{2,}풍(?![가-힣])")
_STYLE_STANDALONE = re.compile(r"(?<![가-힣A-Za-z])풍(?![가-힣A-Za-z])")

_PATTERNS: list[tuple[str, re.Pattern[str]]] | None = None


def _brand_pattern(brand: str) -> re.Pattern[str]:
    compact = re.sub(r"[\s\-]+", "", brand)
    # lv, ysl처럼 짧은 영문만 단어 경계로 찾습니다. 한글 브랜드와 긴 영문은 붙어 있어도 찾습니다.
    if compact.isascii() and len(compact) <= 3:
        return re.compile(
            rf"(?<![0-9A-Za-z]){re.escape(brand)}(?![0-9A-Za-z])",
            re.IGNORECASE,
        )
    body = r"[\s\-_]*".join(re.escape(char) for char in compact)
    return re.compile(body, re.IGNORECASE)


def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    global _PATTERNS
    if _PATTERNS is None:
        _PATTERNS = [(brand, _brand_pattern(brand)) for brand in BRANDS]
    return _PATTERNS


def find_brand_hits(text: str) -> list[str]:
    if not text:
        return []
    return [brand for brand, pattern in _patterns() if pattern.search(text)]


def strip_brands(text: str) -> str:
    for _, pattern in _patterns():
        text = pattern.sub(" ", text)
    return text


def find_style_hits(text: str) -> list[str]:
    if not text:
        return []
    hits: list[str] = []
    if "스타일" in text:
        hits.append("스타일")
    hits.extend(match.group(0) for match in _STYLE_ATTACHED.finditer(text))
    hits.extend(match.group(0) for match in _STYLE_STANDALONE.finditer(text))
    return hits


def find_hype_hits(text: str) -> list[str]:
    if not text:
        return []
    folded = text.lower()
    return [phrase for phrase in HYPE_PHRASES if phrase.lower() in folded]


def find_spec_hits(text: str) -> list[str]:
    if not text:
        return []
    return [label for pattern, label in SPEC_PATTERNS if pattern.search(text)]


def violations(text: str) -> list[str]:
    """모델이 쓴 문장에서 막아야 하는 표현."""
    return _unique(
        find_brand_hits(text) + find_style_hits(text) + find_hype_hits(text) + find_spec_hits(text)
    )


def seller_text_issues(text: str) -> list[str]:
    """판매자가 직접 적은 값에서는 브랜드와 과장만 막고, 소재 서술은 남깁니다."""
    return _unique(find_brand_hits(text) + find_style_hits(text) + find_hype_hits(text))


def keywords_from_stem(stem: str) -> list[str]:
    """파일명에서 형태·색·외관 단어만 고릅니다. 브랜드와 코팅 단어는 버립니다."""
    working = stem
    for word in sorted(STEM_STRIPS, key=len, reverse=True):
        working = re.sub(re.escape(word), " ", working, flags=re.IGNORECASE)
    working = strip_brands(working)
    found: list[str] = []
    items = sorted(ALLOWLIST.items(), key=lambda item: len(item[0]), reverse=True)
    for key, label in items:
        if _allowlist_hit(working, key):
            if label not in found:
                found.append(label)
            working = re.sub(re.escape(key), " ", working, flags=re.IGNORECASE)
        if len(found) >= 8:
            break
    return found


def _allowlist_hit(text: str, key: str) -> bool:
    if key.isascii() and len(key) <= 3:
        tokens = {token.lower() for token in re.split(r"[\s_\-+.,/]+", text) if token}
        return key.lower() in tokens
    return re.search(re.escape(key), text, flags=re.IGNORECASE) is not None


def clean_seller_field(text: str) -> tuple[str, bool]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return "", False
    if seller_text_issues(cleaned):
        return "", True
    return cleaned, False


def clean_seller_memo(text: str) -> tuple[str, bool]:
    raw = text.strip()
    if not raw:
        return "", False
    pieces = re.split(r"(?<=[\.!?。])\s+|\n+", raw)
    kept: list[str] = []
    dropped = False
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        if seller_text_issues(piece):
            dropped = True
            continue
        kept.append(piece)
    return " ".join(kept).strip(), dropped


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return ordered
