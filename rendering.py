"""검수 화면, 스마트스토어 상세 HTML, 마크다운 백업."""

from __future__ import annotations

import html
from pathlib import Path

from models import ProductCopy

DISCLAIMER = (
    "원산지, 무게, 특수 코팅, 도수와 렌즈 사양은 사진만으로 판단하지 않아 적지 않았습니다. "
    "판매자가 따로 적어 둔 내용만 아래 판매자 입력에 표시합니다."
)
TIP_NOTE = "얼굴형 안내는 일반적인 착용 팁이며, 의료적 효과를 뜻하지 않습니다."


def build_detail_html(
    copy: ProductCopy,
    name: str,
    images: list[tuple[str, str]],
    seller_rows: list[tuple[str, str]],
) -> str:
    image_html = "\n".join(
        f'<figure style="margin:0 0 16px;"><img src="{html.escape(src, quote=True)}" '
        f'alt="{html.escape(alt, quote=True)}" style="width:100%;height:auto;display:block;"></figure>'
        for src, alt in images
    )
    seller_html = _seller_table(seller_rows)
    return f"""<div style="max-width:860px;margin:0 auto;color:#222;font-family:Arial,'Noto Sans KR',sans-serif;line-height:1.7;">
{_paragraphs(copy.intro)}
{image_html}
<h2 style="font-size:18px;margin:28px 0 8px;">보이는 특징</h2>
{_paragraphs(copy.material_design_summary)}
<p style="margin:8px 0;"><strong>색:</strong> {html.escape(copy.visible_color)}</p>
<p style="margin:8px 0;"><strong>형태:</strong> {html.escape(copy.visible_shape)}</p>
<h2 style="font-size:18px;margin:28px 0 8px;">착용 팁</h2>
{_paragraphs(copy.face_and_wearing_tips)}
<p style="margin:8px 0;color:#555;">{html.escape(TIP_NOTE)}</p>
<h2 style="font-size:18px;margin:28px 0 8px;">취급 시 주의</h2>
{_paragraphs(copy.caution)}
<h2 style="font-size:18px;margin:28px 0 8px;">사진으로 확정하지 않은 항목</h2>
<p style="margin:8px 0;">{html.escape(DISCLAIMER)}</p>
{seller_html}
<p style="margin:24px 0 0;color:#777;font-size:13px;">상품명: {html.escape(name)}</p>
</div>
"""


def build_markdown(
    copy: ProductCopy,
    name: str,
    candidates: list[str],
    images: list[tuple[str, str]],
    seller_rows: list[tuple[str, str]],
) -> str:
    lines = [
        f"# {name}",
        "",
        "## 상품명 후보",
    ]
    for index, candidate in enumerate(candidates, start=1):
        mark = " (등록에 사용)" if index == 1 else ""
        lines.append(f"{index}. {candidate}{mark}")
    lines.extend(["", "## 소개", "", copy.intro.strip(), "", "## 사진", ""])
    for src, alt in images:
        lines.append(f"![{alt}]({src})")
        lines.append("")
    lines.extend(
        [
            "## 보이는 특징",
            "",
            copy.material_design_summary.strip(),
            "",
            f"- 색: {copy.visible_color.strip()}",
            f"- 형태: {copy.visible_shape.strip()}",
            "",
            "## 착용 팁",
            "",
            copy.face_and_wearing_tips.strip(),
            "",
            TIP_NOTE,
            "",
            "## 취급 시 주의",
            "",
            copy.caution.strip(),
            "",
            "## 사진으로 확정하지 않은 항목",
            "",
            DISCLAIMER,
            "",
        ]
    )
    if seller_rows:
        lines.append("## 판매자 입력")
        lines.append("")
        for label, value in seller_rows:
            lines.append(f"- {label}: {value}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_preview_html(
    *,
    dry_run: bool,
    source_name: str,
    original_name: str,
    shots: list[tuple[str, str, str]],
    candidates: list[str],
    detail_html: str,
    sale_price: int | None,
    stock: int,
    warnings: list[str],
) -> str:
    if dry_run:
        banner = "검수용 미리보기입니다. 스마트스토어에는 등록하지 않았습니다."
        banner_color = "#fff4d6"
    else:
        banner = "등록 요청까지 마친 기록입니다. 스마트스토어 상품 목록에서 한 번 더 확인하세요."
        banner_color = "#e7f5ee"
    price_text = f"{sale_price:,}원" if sale_price is not None else "미입력"
    warning_html = ""
    if warnings:
        items = "".join(f"<li>{html.escape(item)}</li>" for item in warnings)
        warning_html = f'<ul style="margin:8px 0 0;padding-left:18px;">{items}</ul>'
    cards = [
        f"""<figure style="margin:0;">
  <img src="{html.escape(original_name, quote=True)}" alt="원본 사진" style="width:100%;display:block;">
  <figcaption style="padding:8px 0;color:#555;">원본</figcaption>
</figure>"""
    ]
    for filename, title, _alt in shots:
        cards.append(
            f"""<figure style="margin:0;">
  <img src="{html.escape(filename, quote=True)}" alt="{html.escape(title, quote=True)}" style="width:100%;display:block;">
  <figcaption style="padding:8px 0;color:#555;">{html.escape(title)}</figcaption>
</figure>"""
        )
    name_items = []
    for index, candidate in enumerate(candidates, start=1):
        label = "등록에 사용할 이름" if index == 1 else "후보"
        name_items.append(
            f"<li><strong>{label}.</strong> {html.escape(candidate)}</li>"
        )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(candidates[0] if candidates else source_name)} 검수</title>
</head>
<body style="margin:0;background:#f6f6f4;color:#222;font-family:Arial,'Noto Sans KR',sans-serif;">
  <main style="max-width:980px;margin:0 auto;padding:24px;">
    <p style="background:{banner_color};padding:12px 14px;border-radius:8px;">{banner}</p>
    <p style="color:#555;">원본 파일: {html.escape(source_name)} · 판매가 {html.escape(price_text)} · 재고 {stock}</p>
    {warning_html}
    <h1 style="font-size:22px;">연출 사진과 원본을 나란히 보세요</h1>
    <p>림 형태, 색 계열, 브릿지, 템플, 코받침이 원본과 같은지 확인한 뒤에 실등록으로 넘기세요.</p>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;">
      {''.join(cards)}
    </div>
    <h2 style="font-size:18px;">상품명 후보</h2>
    <ol>{''.join(name_items)}</ol>
    <h2 style="font-size:18px;">상세 본문</h2>
    <section style="background:#fff;padding:20px;border-radius:12px;">
      {detail_html}
    </section>
  </main>
</body>
</html>
"""


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _paragraphs(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    return "".join(
        f'<p style="margin:8px 0;">{html.escape(line)}</p>' for line in lines
    )


def _seller_table(rows: list[tuple[str, str]]) -> str:
    if not rows:
        return ""
    body = "".join(
        "<tr>"
        f'<th style="text-align:left;padding:8px;border-bottom:1px solid #eee;width:120px;">{html.escape(label)}</th>'
        f'<td style="padding:8px;border-bottom:1px solid #eee;">{html.escape(value)}</td>'
        "</tr>"
        for label, value in rows
    )
    return (
        '<h2 style="font-size:18px;margin:28px 0 8px;">판매자 입력</h2>'
        '<table style="width:100%;border-collapse:collapse;">'
        f"{body}</table>"
    )
