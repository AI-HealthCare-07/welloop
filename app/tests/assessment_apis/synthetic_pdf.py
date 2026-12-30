"""합성 건강검진 결과지 PDF 생성 (테스트·기술 검증 전용).

모든 라벨 배치와 값은 가상이며 실제 결과지의 텍스트를 옮긴 것이 아니다.
한글 폰트 파일 없이 텍스트 추출이 되도록 Type0(Identity-H) 폰트에 ToUnicode CMap만 넣는다.
글꼴 프로그램을 넣지 않으므로 화면 렌더링은 검증 대상이 아니다.
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from itertools import batched

from pypdf import PdfReader, PdfWriter

PAGE_WIDTH = 595
PAGE_HEIGHT = 842


@dataclass(frozen=True)
class TextRun:
    """페이지 좌표(x, y)에 놓이는 하나의 텍스트 객체."""

    x: float
    y: float
    text: str
    size: float = 9


@dataclass(frozen=True)
class Row:
    """결과지 표의 한 줄. value·reference가 None이면 해당 칸을 비운다."""

    label: str
    value: str | None
    reference: str | None = None


def default_rows(
    *,
    checkup_date: str | None = "2025.03.14",
    waist: str | None = "78",
    blood_pressure: str | None = "118 / 76",
    ldl: str | None = "128",
    tg: str | None = "142",
) -> list[Row]:
    """서비스 대상 6개 항목(검진일·허리둘레·수축기·이완기·LDL-C·TG 상태)과 범위 밖 항목이 섞인 가상 표."""
    return [
        Row("검진일", checkup_date),
        Row("허리둘레(cm)", waist, "85 미만"),
        Row("혈압(mmHg) (수축기/이완기)", blood_pressure, "120/80 미만"),
        Row("공복혈당(mg/dL)", "92", "100 미만"),
        Row("총콜레스테롤(mg/dL)", "190", "200 미만"),
        Row("고밀도 콜레스테롤(mg/dL)", "55", "60 이상"),
        Row("중성지방(mg/dL)", tg, "150 미만"),
        Row("저밀도 콜레스테롤(mg/dL)", ldl, "130 미만"),
    ]


def table_runs(rows: Sequence[Row], *, value_first: bool = False, top: float = 760) -> list[TextRun]:
    """라벨·값·참고치를 서로 다른 텍스트 객체로 배치한다.

    value_first=True면 화면 위치는 같게 두고 콘텐츠 스트림에서 값을 라벨보다 먼저 쓴다(추출 순서 검증용).
    """
    runs: list[TextRun] = [TextRun(60, top + 30, "일반건강검진 결과 (합성 예시)", 12)]
    for i, row in enumerate(rows):
        y = top - i * 22
        label = TextRun(60, y, row.label)
        cells = [TextRun(300, y, row.value)] if row.value is not None else []
        if row.reference is not None:
            cells.append(TextRun(420, y, row.reference))
        runs.extend([*cells, label] if value_first else [label, *cells])
    return runs


def _hex_text(text: str) -> str:
    # Identity-H: 문자 코드 = 유니코드 코드포인트(2바이트). 합성 텍스트는 BMP 문자만 쓴다.
    return "".join(f"{ord(ch):04X}" for ch in text)


def _content_stream(runs: Sequence[TextRun]) -> bytes:
    if not runs:
        # 텍스트 레이어 없는 페이지(이미지 기반 PDF 대용): 도형만 그린다.
        return b"0.8 g 60 600 300 150 re f\n"
    parts = [f"BT /F1 {r.size:g} Tf {r.x:.1f} {r.y:.1f} Td <{_hex_text(r.text)}> Tj ET\n" for r in runs]
    return "".join(parts).encode("ascii")


def _to_unicode_cmap(high_bytes: Sequence[int]) -> bytes:
    """사용한 문자의 상위 바이트 블록(256자 단위)만 매핑한다. 전체 범위를 넣으면 pypdf가 페이지마다 해석해 느려진다."""
    lines = [
        "/CIDInit /ProcSet findresource begin",
        "12 dict begin",
        "begincmap",
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
        "/CMapName /Adobe-Identity-UCS def",
        "/CMapType 2 def",
        "1 begincodespacerange",
        "<0000> <FFFF>",
        "endcodespacerange",
    ]
    for chunk in batched(high_bytes, 100):  # bfrange 블록당 최대 100개
        lines.append(f"{len(chunk)} beginbfrange")
        lines.extend(f"<{h:02X}00> <{h:02X}FF> <{h:02X}00>" for h in chunk)
        lines.append("endbfrange")
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    return "\n".join(lines).encode("ascii")


def _stream(data: bytes) -> bytes:
    return b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream"


def stroke_line(x0: float, y0: float, x1: float, y1: float, width: float = 0.5) -> str:
    """벡터 경계선(선 경로 m·l·S) 연산자 문자열."""
    return f"{width:g} w {x0:.2f} {y0:.2f} m {x1:.2f} {y1:.2f} l S\n"


def fill_rule(x: float, y: float, w: float, h: float) -> str:
    """얇은 채운 사각형(re·f)으로 그린 경계선 연산자 문자열."""
    return f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re f\n"


def translated(ops: str, dx: float, dy: float) -> str:
    """좌표 변환(cm)을 걸고 그린 연산자 문자열(q … Q)."""
    return f"q 1 0 0 1 {dx:.2f} {dy:.2f} cm\n{ops}Q\n"


BP_JUDGMENT = ("□정상 □고혈압 전단계 □고혈압 의심 □유질환자", "120/80 미만")


def bp_structure_page(  # noqa: PLR0913 — 합성 배치 매개변수 나열
    *,
    x0: float = 50,
    label_right: float = 200,
    result_right: float = 340,
    x1: float = 560,
    y: float = 716,
    half_height: float = 11,
    values: Sequence[tuple[float, float, str]] = ((10, 0, "118 / 76 mmHg"),),
    judgment: Sequence[str] = BP_JUDGMENT,
    label_x: float | None = None,
    style: str = "line",
    omit: frozenset[str] = frozenset(),
    frame_only: bool = False,
) -> tuple[list[TextRun], str]:
    """혈압 행이 세로 구분선으로 나뉜 가상 결과지(라벨 칸 | 결과 칸 | 판정 기준 칸)의 텍스트 객체와 벡터 경계선.

    라벨 칸: '고혈압' / '(수축기/이완기)' 두 줄. 결과 칸: values(결과 칸 왼쪽 경계 기준 dx, 행 기준선 기준 dy, 문자열).
    판정 기준 칸: 체크박스·기준 문구 두 줄. 다른 행은 default_rows 표 그대로 둔다(혈압 행만 바꿈).
    style: line(선 경로), thin(얇은 채운 사각형), cm(좌표 변환 뒤 그림). omit: top·bottom·x0·label_right·result_right·x1.
    frame_only=True면 표 바깥 테두리만 그린다. 모든 좌표는 가상 배치다.
    """
    default_bp_y = 760 - 2 * 22  # table_runs 기본 배치의 혈압 행(세 번째 행) — 이 행만 혈압 행 구조로 바꾼다
    runs = [r for r in table_runs(default_rows()) if r.y != default_bp_y]
    lx = x0 + 10 if label_x is None else label_x
    runs += [TextRun(lx, y + 5, "고혈압"), TextRun(lx, y - 5, "(수축기/이완기)")]
    runs += [TextRun(label_right + dx, y + dy, text) for dx, dy, text in values]
    runs += [TextRun(result_right + 10, y + 5 - 10 * i, text) for i, text in enumerate(judgment)]
    if frame_only:
        return runs, f"0.5 w {x0:.2f} {y - 70:.2f} {x1 - x0:.2f} 140 re S\n"
    top, bottom = y + half_height, y - half_height
    shift = (10.0, 5.0) if style == "cm" else (0.0, 0.0)
    ops = ""
    for name, yy in (("top", top), ("bottom", bottom)):
        if name in omit:
            continue
        a, b = yy - shift[1], x0 - shift[0]
        ops += fill_rule(b, a - 0.25, x1 - x0, 0.5) if style == "thin" else stroke_line(b, a, x1 - shift[0], a)
    for name, xx in (("x0", x0), ("label_right", label_right), ("result_right", result_right), ("x1", x1)):
        if name in omit:
            continue
        a, lo, hi = xx - shift[0], bottom - shift[1], top - shift[1]
        ops += fill_rule(a - 0.25, lo, 0.5, hi - lo) if style == "thin" else stroke_line(a, lo, a, hi)
    return runs, translated(ops, *shift) if style == "cm" else ops


TOP_COLUMNS = (50.0, 110.0, 200.0, 330.0, 560.0)  # 구분 | 목표질환 | 검사항목 | 결과 (참고치)
BLOOD_COLUMNS = (50.0, 230.0, 330.0, 450.0, 560.0)  # 검사항목 | 결과 | 참고치 | 판정
BP_JUDGMENT_CELL = ((5.0, 5.0, "□정상 □고혈압 전단계 □고혈압 의심"), (5.0, -5.0, "120/80 미만"))
BLOOD_ROWS = (
    ("공복혈당(mg/dL)", "92", "100 미만"),
    ("총콜레스테롤(mg/dL)", "190", "200 미만"),
    ("고밀도 콜레스테롤(mg/dL)", "55", "60 이상"),
    ("중성지방(mg/dL)", "142", "150 미만"),
    ("저밀도 콜레스테롤(mg/dL)", "128", "130 미만"),
)


def four_column_page(  # noqa: C901, PLR0913 — 합성 배치 매개변수 나열
    *,
    top: float = 760,
    row_height: float = 24,
    header_split: bool = False,
    merge: str | None = None,
    checkboxes: bool = False,
    fill_only: bool = False,
    blood: str | None = None,
    columns: Sequence[float] = TOP_COLUMNS,
    bp_value: str | Sequence[tuple[float, str]] = "118 / 76 mmHg",
    bp_value_dy: float = 0,
    judgment: Sequence[tuple[float, float, str]] = BP_JUDGMENT_CELL,
    extra_cell: Sequence[tuple[float, str]] = (),
    bp_separator: str = "all",
    neighbor_split: float | None = None,
    graphics: bool = True,
) -> tuple[list[TextRun], str]:
    """실제 결과지 표와 비슷한 구조(값·좌표는 모두 가상)의 텍스트 객체와 벡터 경계선.

    위 표: 구분 | 목표질환 | 검사항목 | 결과 (참고치). 혈압 라벨은 목표질환 열, 혈압 값은 검사항목 열, 판정 기준·체크박스는
    결과 (참고치) 칸에 둔다. 허리둘레는 값과 기준 문구가 같은 결과 칸에 있다. 행마다 세로선을 따로 그린다.
    header_split: '결과'와 '(참고치)'를 별도 객체로.
    merge: 체질량지수·혈압 행의 목표질환 칸 병합. 'continuous'(두 행의 모든 세로선을 이어 그림)·'per_row'(병합 칸 경계만
    이어 그리고 나머지 세로선은 행마다). checkboxes: 판정 칸에 벡터 체크박스(선 그리기 사각형).
    fill_only: 선 없이 행 배경 채우기만. blood: None(혈액검사 영역 없음)·'plain'(별도 머리글 없이 분리된 영역)·
    'header'(독립 머리글이 있는 영역, 교란 사례).
    columns: 위 표 열 경계(5개면 4열, 6개면 판정 칸 오른쪽에 칸 하나 추가). bp_value: 혈압 값 문자열 또는
    (검사항목 칸 왼쪽 경계 기준 dx, 문자열) 조각 목록(빈 문자열이면 비움). bp_value_dy: 혈압 행 기준선 대비 값의 높이.
    judgment: 판정 칸 (결과 (참고치) 칸 왼쪽 경계 기준 dx, dy, 문자열). extra_cell: 추가 칸 (dy, 문자열).
    bp_separator: 검사항목·결과 (참고치) 사이 세로선 'all'·'bp_row_missing'(혈압 행만 없음)·'table_missing'(표 전체 없음).
    neighbor_split: 체질량지수 행에만 이 x에 세로선 추가. graphics=False면 선을 그리지 않는다.
    """
    c0, c1, c2, c3 = columns[:4]
    c4 = columns[-1]
    runs = [TextRun(60, top + 30, "검진일 2025.03.14")]
    header = [(c0 + 5, "구분"), (c1 + 5, "목표질환"), (c2 + 5, "검사항목")]
    header += [(c3 + 5, "결과"), (c3 + 40, "(참고치)")] if header_split else [(c3 + 5, "결과 (참고치)")]
    runs += [TextRun(x, top, text) for x, text in header]
    waist, bmi, bp, vision = (top - row_height * (i + 1) for i in range(4))  # 각 행의 기준선
    runs += [TextRun(c0 + 5, waist, "비만"), TextRun(c1 + 5, waist, "복부비만"), TextRun(c2 + 5, waist, "허리둘레(cm)")]
    runs += [TextRun(c3 + 5, waist, "78"), TextRun(c3 + 60, waist, "85 미만")]
    runs += [TextRun(c0 + 5, bmi, "비만"), TextRun(c2 + 5, bmi, "체질량지수(kg/m2)")]
    runs += [TextRun(c3 + 5, bmi, "22.1"), TextRun(c3 + 60, bmi, "18.5~24.9")]
    # 혈압 라벨: 목표질환 칸 안에 '고혈압'·'(수축기/이완기)' 두 줄(합성 좌표). 값은 오른쪽 검사항목 칸.
    runs += [TextRun(c1 + 5, bp + 5, "고혈압"), TextRun(c1 + 5, bp - 5, "(수축기/이완기)")]
    value_runs = [(5.0, bp_value)] if isinstance(bp_value, str) else list(bp_value)
    runs += [TextRun(c2 + dx, bp + bp_value_dy, text) for dx, text in value_runs if text]
    runs += [TextRun(c3 + dx, bp + dy, text) for dx, dy, text in judgment]
    runs += [TextRun(columns[4] + 5, bp + dy, text) for dy, text in extra_cell]
    runs += [
        TextRun(c0 + 5, vision, "시각"),
        TextRun(c2 + 5, vision, "시력(좌/우)"),
        TextRun(c3 + 5, vision, "1.0 / 1.0"),
    ]
    half = row_height / 2
    bands = [(y - half, y + half) for y in (top, waist, bmi, bp, vision)]
    if fill_only:
        ops = "".join(f"0.9 g {c0:.2f} {lo:.2f} {c4 - c0:.2f} {hi - lo:.2f} re f\n" for lo, hi in bands)
    elif not graphics:
        ops = ""
    else:
        ops = "".join(stroke_line(c0, hi, c4, hi) for lo, hi in bands if not (merge and lo == bp - half))
        ops += stroke_line(c0, bands[-1][0], c4, bands[-1][0])
        if merge:  # 병합: 체질량지수·혈압 행 사이 가로선을 목표질환 칸에서 끊는다
            ops += stroke_line(c0, bp + half, c1, bp + half) + stroke_line(c2, bp + half, c4, bp + half)
        joined = {"continuous": tuple(columns), "per_row": (c1, c2)}.get(merge or "", ())
        ops += "".join(stroke_line(x, bp - half, x, bmi + half) for x in joined)
        for lo, hi in bands:
            skip = joined if lo in (bmi - half, bp - half) else ()
            if bp_separator == "table_missing" or (bp_separator == "bp_row_missing" and lo == bp - half):
                skip = (*skip, c3)
            ops += "".join(stroke_line(x, lo, x, hi) for x in columns if x not in skip)
        if neighbor_split is not None:
            ops += stroke_line(neighbor_split, bmi - half, neighbor_split, bmi + half)
        if checkboxes:
            ops += "".join(f"0.5 w {c3 + 5 + 60 * i:.2f} {bp + 2:.2f} 6 6 re S\n" for i in range(3))
    if blood is not None:
        rows: list[tuple[str, ...]] = [("검사항목", "결과", "참고치", "판정")] if blood == "header" else []
        rows += [(label, value, reference, "정상") for label, value, reference in BLOOD_ROWS]
        first = bands[-1][0] - 30  # 위 표와 떨어진 별도 영역의 위쪽 경계
        for i, cells in enumerate(rows):
            y = first - half - row_height * i
            runs += [TextRun(x + 5, y, text) for x, text in zip(BLOOD_COLUMNS, cells, strict=False)]
            if not fill_only and graphics:
                ops += stroke_line(BLOOD_COLUMNS[0], y - half, BLOOD_COLUMNS[-1], y - half)
                ops += "".join(stroke_line(x, y - half, x, y + half) for x in BLOOD_COLUMNS)
        if not fill_only and graphics:
            ops += stroke_line(BLOOD_COLUMNS[0], first, BLOOD_COLUMNS[-1], first)
    return runs, ops


def build_pdf(pages: Sequence[Sequence[TextRun]], graphics: Sequence[str] | None = None) -> bytes:
    """페이지별 텍스트 객체 목록으로 비암호화 PDF 바이트를 만든다. 빈 페이지 목록은 도형만 있는 페이지가 된다.

    graphics: 페이지별 벡터 그림 연산자 문자열(선택). 주지 않으면 이전과 같은 바이트를 만든다.
    """
    used_high_bytes = sorted({ord(ch) >> 8 for runs in pages for run in runs for ch in run.text})
    font_objects = [
        b"<< /Type /Font /Subtype /Type0 /BaseFont /WelloopSynthetic /Encoding /Identity-H "
        b"/DescendantFonts [4 0 R] /ToUnicode 5 0 R >>",
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /WelloopSynthetic "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
        b"/FontDescriptor 6 0 R /DW 1000 /CIDToGIDMap /Identity >>",
        _stream(_to_unicode_cmap(used_high_bytes)),
        b"<< /Type /FontDescriptor /FontName /WelloopSynthetic /Flags 4 /FontBBox [0 -200 1000 900] "
        b"/ItalicAngle 0 /Ascent 900 /Descent -200 /CapHeight 700 /StemV 80 >>",
    ]
    first_page_num = 3 + len(font_objects)  # 1 Catalog, 2 Pages, 3~6 폰트
    page_nums = [first_page_num + 2 * i for i in range(len(pages))]
    kids = " ".join(f"{n} 0 R" for n in page_nums)

    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"),
        *font_objects,
    ]
    for index, (page_num, runs) in enumerate(zip(page_nums, pages, strict=True)):
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_num + 1} 0 R >>".encode("ascii")
        )
        drawing = graphics[index].encode("ascii") if graphics is not None and graphics[index] else b""
        objects.append(_stream(drawing + _content_stream(runs)))

    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")
    out += b"".join(f"{off:010d} 00000 n \n".encode("ascii") for off in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    return bytes(out)


def build_checkup_pdf(rows: Sequence[Row] | None = None, *, value_first: bool = False, pages: int = 1) -> bytes:
    """가상 결과지 표를 pages장 반복한 PDF."""
    runs = table_runs(rows if rows is not None else default_rows(), value_first=value_first)
    return build_pdf([runs] * pages)


def encrypt_pdf(raw: bytes, password: str, algorithm: str = "AES-256") -> bytes:
    """pypdf로 사용자 비밀번호 암호화. algorithm: RC4-128, AES-128, AES-256 등 pypdf 지원 값."""
    writer = PdfWriter(clone_from=PdfReader(BytesIO(raw)))
    writer.encrypt(user_password=password, owner_password=secrets.token_hex(8), algorithm=algorithm)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()
