"""상세글 구조와 판매자 메모 구조."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field


class ProductCopy(BaseModel):
    """모델이 돌려주는 상세글. 화면 HTML은 이 값을 조립해서 만듭니다."""

    model_config = ConfigDict(extra="ignore")

    name_candidates: list[str] = Field(
        default_factory=list,
        description="서로 다른 안경테 상품명 3개. 형태, 색, 보이는 분위기만 적는다.",
    )
    intro: str = Field(default="", description="감성 소개. 2문장에서 4문장.")
    material_design_summary: str = Field(
        default="",
        description="사진에서 보이는 형태, 색, 두께, 광택을 정리한 문장.",
    )
    face_and_wearing_tips: str = Field(
        default="",
        description="일반적인 얼굴형 안내와 착용 팁. 의료 효과를 쓰지 않는다.",
    )
    visible_color: str = Field(default="", description="사진에서 보이는 색 한 줄.")
    visible_shape: str = Field(default="", description="사진에서 보이는 테 형태 한 줄.")
    caution: str = Field(default="", description="열, 충격, 보관에 대한 짧은 주의.")
    seller_tags: list[str] = Field(
        default_factory=list,
        description="브랜드가 없는 검색 태그. 10개 이하.",
    )


@dataclass
class CopyResult:
    copy: ProductCopy
    replaced_fields: list[str] = field(default_factory=list)


@dataclass
class ProductMeta:
    filename: str
    price: int | None = None
    stock: int | None = None
    material: str = ""
    color: str = ""
    size_note: str = ""
    memo: str = ""
    seller_code: str = ""
