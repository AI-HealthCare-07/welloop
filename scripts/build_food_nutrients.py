"""식약처 음식 영양성분 자료로 app/data/food_nutrients.json을 만든다 (REQ-FOOD-004, 챌린지 설계서 v0.3 5.1, TBD-036 ②·⑧).

원본: 전국통합식품영양성분정보(음식) 표준데이터 https://www.data.go.kr/data/15100070/standard.do (이용허락범위 제한 없음)
      원본은 커밋하지 않는다. 포털에서 JSON을 받아 아래처럼 실행한다. 파일을 여러 개로 나눠 받았으면 모두 적는다.
      우유·요거트·두유·두부는 음식 자료에 없어 전국통합식품영양성분정보(가공식품) 표준데이터에서 만든다.
      https://www.data.go.kr/data/15100066/standard.do (포털에서 CSV로 받는다)
      과일·견과류·생채소는 전국통합식품영양성분정보(원재료성식품) 표준데이터에서 만든다.
      https://www.data.go.kr/data/15100065/standard.do (JSON으로 받는다. 음식 자료와 함께 적으면 알아서 나눈다)
사용: uv run python -m scripts.build_food_nutrients 음식.json [...] 원재료.json 가공식품.csv

1인분 값 = 함량 × (식품중량 ÷ 영양성분함량기준량). 자료의 "1인(회)분량 참고량"이 모두 비어 있어 식품중량을 1인분으로 본다.
같은 이름이 여러 개면 SOURCES 순서로 고른다. 실제로 분석한 값이 먼저고, 재료로 계산한 값은 그다음이다.
- 뺀 것: 업체 제공(식이섬유·칼슘 값이 없음), 초등학교급식(어린이 분량), 간편조리세트(여러 명 분량)
- 국·탕·찌개·면·국밥은 1kg이 넘어도 그대로 쓴다. 식약처 「외식 영양성분 자료집」의 1회 제공량이 음식점 72곳의 1인분이고
  (제3권 2015), 울면 1,000g·부대찌개 600g처럼 국물까지 잰 중량이다(제2권 2013). 재료량으로 계산한 중량도 잰 중량과 비슷하다
- 500g 이상인 찜만 나눠 먹는 분량으로 보고 줄인다(STEAMED_SERVING)
- 외식(분석)의 "100g"은 1인분이 아니라 분석 단위라 쓰지 않는다. 피자·치킨처럼 한 판·한 마리 중량인 것도 뺀다.
"""

import csv
import json
import re
import statistics
import sys
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple

from app.services.food_names import food_key

OUT = Path(__file__).resolve().parents[1] / "app" / "data" / "food_nutrients.json"
SOURCES = ("가정식(분석", "외식(분석", "산업체급식", "외식(재료량", "중고등학교급식")
# 표에 넣는 순서. app/services/diet_nutrition.py Food의 순서와 같다.
COLUMNS = ("ENERC", "PROT", "FIBTG", "CA", "FASAT", "NAT", "CHOLE")
SHARED_MAX = {"튀김류": 300, "빵 및 과자류": 300}  # 외식(분석)에서 이보다 무거우면 여럿이 먹는 분량

# 찜은 자료집에도 1인분이 아니라 접시로 적힌 것이 많아, 500g 이상이면 여럿이 나눠 먹는 분량으로 보고 줄여 계산한다.
# 200g은 같은 자료의 가정식(분석) 찜의 중앙값이다. 공식 기준이 아니라 웰루프가 정한 값이다. (#300 시윤 리뷰)
STEAMED_FROM = 500
STEAMED_SERVING = 200

# 값을 믿기 어려워 쓰지 않는 행
EXCLUDED = {
    "오이무침",  # 나트륨이 1인분에 3mg뿐이라 양념이 빠진 값으로 보임. 별칭으로 가정식 분석값을 쓴다
    "양파장아찌",  # 나트륨이 100g에 6,000mg을 넘어 간장만큼 짬
}

# 식이섬유가 같은 음식의 다른 값보다 3배 넘게 많아 쓰지 않는 행 (100g당). 다른 출처나 비슷한 음식의 값을 쓴다
EXCLUDED_CODES = {
    "D303-174500000-0001",  # 칼국수_해물 5.0g, 다른 출처 0.5g
    "D303-144360000-0001",  # 냉면_열무냉면 5.1g, 물냉면_열무 1.4g
    "D303-151000000-0001",  # 만두국 4.6g, 다른 만두국 1.1~1.9g
    "D110-481090000-0001",  # 소고기볶음_고추장 8.8g, 다른 출처 0.6g
}

# 자료에 1인분 중량이 없는 기본 음식. 같은 자료의 비슷한 가정식 중량을 빌린다.
SERVING_FIXES: dict[str, float] = {
    "쌀밥": 200,  # 가정식 잡곡밥·보리밥 200g
    "달걀_삶은것": 60,  # 가정식 달걀부침 60g
    **dict.fromkeys(
        ("배추김치", "백김치", "총각김치", "파김치", "열무김치", "갓김치"), 50
    ),  # 가정식 깍두기·부추김치 50g
}

# 흔히 적는 이름 → 자료의 이름. 같은 음식이거나 그 음식의 기본형일 때만 넣는다.
ALIASES = {
    "밥": "쌀밥", "흰밥": "쌀밥", "흰쌀밥": "쌀밥", "백미밥": "쌀밥", "공기밥": "쌀밥", "공깃밥": "쌀밥",
    "현미잡곡밥": "잡곡밥", "콩밥": "검정콩밥", "김치": "배추김치", "포기김치": "배추김치", "볶음김치": "김치볶음",
    "달걀프라이": "달걀부침(달걀후라이)", "달걀": "달걀_삶은것", "삶은달걀": "달걀_삶은것",
    "시금치": "시금치나물", "시금치무침": "시금치나물", "시금치나물무침": "시금치나물", "콩나물": "콩나물무침",
    "콩나물나물": "콩나물무침", "고사리": "고사리나물", "무나물무침": "무나물", "멸치": "멸치볶음", "잔멸치볶음": "멸치볶음",
    "고등어": "고등어구이", "갈치": "갈치구이", "삼치": "삼치구이", "연어": "연어구이", "삼겹살": "삼겹살구이",
    "불고기": "소불고기", "돼지불고기": "돼지불고기_간장", "닭갈비": "닭볶음(닭갈비)", "수육": "제육(돼지고기 수육)",
    "보쌈": "제육(돼지고기 수육)", "돼지고기수육": "제육(돼지고기 수육)", "제육": "제육볶음",
    "치킨": "닭튀김", "프라이드치킨": "닭튀김", "양념치킨": "닭튀김_양념", "된장국": "된장국_두부",
    "순두부찌개": "순두부찌개_김치", "냉면": "물냉면", "만두": "고기만두", "찐만두": "고기만두",
    "파스타": "스파게티", "토마토파스타": "스파게티_토마토소스", "토마토스파게티": "스파게티_토마토소스",
    "크림파스타": "스파게티_크림소스", "크림스파게티": "스파게티_크림소스", "오일파스타": "스파게티_오일소스",
    "고구마": "고구마_찐고구마", "감자": "감자_찐감자", "김": "김구이_조미김", "김구이": "김구이_조미김", "조미김": "김구이_조미김",
    "커피": "커피_아메리카노", "라떼": "커피_카페라떼", "카페라테": "커피_카페라떼", "샐러드": "샐러드_양상추",
    "채소샐러드": "샐러드_양상추", "양상추샐러드": "샐러드_양상추", "카레": "카레라이스", "카레밥": "카레라이스",
    "초밥": "초밥_모듬", "두부찌개": "두부찌개_고추장", "소고기국": "무국_소고기", "소고기무국": "무국_소고기",
    "시래기국": "된장국_시래기", "아욱국": "된장국_아욱", "황태국": "북어국", "뼈해장국": "해장국_뼈다귀",
    "돼지국밥": "국밥_돼지고기", "샤브샤브": "샤브샤브_소고기", "물김치": "나박김치", "갈치조림": "갈치조림_무",
    "굴비": "굴비구이", "장어구이": "장어구이_양념", "진미채": "오징어채볶음", "도라지무침": "도라지나물무침",
    "가지볶음": "가지볶음_가지", "호박볶음": "애호박볶음", "버섯볶음": "버섯볶음_느타리버섯", "감자채볶음": "감자볶음",
    "콩자반": "콩조림(콩자반)", "소시지야채볶음": "소시지볶음_채소", "도토리묵": "도토리묵무침", "두부구이": "두부부침",
    "오이무침": "오이무침_부추", "빈대떡": "녹두빈대떡", "동그랑땡": "완자전_소고기(동그랑땡/육원전)",
    "돼지갈비": "돼지갈비구이", "갈비구이": "갈비구이_소고기", "갈비찜": "갈비찜_소고기", "LA갈비": "갈비구이_소고기_양념",
    "찜닭": "닭찜_간장", "오리고기": "오리고기구이", "오리구이": "오리고기구이", "스테이크": "스테이크_소등심",
    "곱창구이": "곱창구이_소고기", "메밀국수": "메밀국수_온면", "소바": "메밀소바", "알리오올리오": "스파게티_오일소스",
    "돈가스": "돈가스_돼지등심", "김말이": "김말이튀김", "김치만두": "만두_김치만두", "케이크": "케이크_생크림케이크",
    "송편": "송편_깨", "절편": "절편_쑥", "찹쌀떡": "찹쌀떡_팥", "쿠키": "비스킷/쿠키/크래커", "군고구마": "고구마_찐고구마",
    # 재료량으로 계산한 값보다 실제로 잰 값을 쓴다
    "우럭매운탕": "매운탕_우럭", "광어매운탕": "매운탕_광어", "메기매운탕": "매운탕_메기", "해물매운탕": "매운탕_해물",
    "소고기샤브샤브": "샤브샤브_소고기", "해물칼국수": "칼국수_해물", "만두국": "만두국_사골", "열무냉면": "물냉면_열무",
    "옥수수": "옥수수_찐옥수수", "단호박": "단호박찜", "아메리카노": "커피_아메리카노", "믹스커피": "커피(타먹는커피)",
    "과일주스": "과ㆍ채주스_혼합과일주스", "토스트": "식빵", "장조림": "소고기 장조림", "청국장": "청국장찌개", "겉절이": "겉절이_배추", "어묵탕": "어묵국(어묵탕)", "제육덮밥": "덮밥_돼지고기(제육)",
}  # fmt: skip


class Processed(NamedTuple):
    """가공식품 자료의 여러 제품을 한 음식으로 묶는 규칙. 값은 제품들의 중앙값이다."""

    kind: str  # 식품소분류명
    basis: str  # 영양성분함량기준량
    serving: float  # 자료의 1회 섭취참고량 (요거트는 떠먹는 것 100g)
    name: str  # 제품 이름에 있어야 하는 말
    without: str = "^$"  # 제품 이름에 있으면 빼는 말
    dairy: bool = False
    aliases: tuple[str, ...] = ()


# 맛을 내거나 영양소를 더한 제품은 기본 음식의 값이 아니라서 뺀다
FLAVORED = (
    "딸기|바나나|초코|초콜|커피|멜론|망고|베리|복숭아|사과|파인애플|포도|과일|바닐라|꿀|카페|라떼|말차|녹차|고구마|옥수수|밤"
    "|단백|프로틴|비타민|칼슘|DHA|흑임자|콜라겐|귀리|그래놀라|토핑|유자|레몬|코코넛|치즈"
)
YOGURT = "요거트|요구르트"
TOFU_DISHES = "유부|튀|구이|부침|동그랑|면|볼|스테이크|텐더|과자"
PROCESSED = {
    "우유": Processed("우유", "100ml", 200, "", FLAVORED + "|저지방|무지방|로우|라이트|LowFat|1%|2%|0%", True, ("흰우유", "생우유", "멸균우유")),
    "저지방우유": Processed("우유", "100ml", 200, "저지방", FLAVORED + "|무지방", True, ("저지방흰우유",)),
    "플레인요거트": Processed("발효유", "100g", 100, "플레인|무가당", FLAVORED + "|그릭|드링", True, ("요거트", "플레인요구르트", "떠먹는요구르트", "떠먹는요거트", "무가당요거트")),
    "그릭요거트": Processed("발효유", "100g", 100, "그릭", FLAVORED + "|드링", True, ("그릭요구르트", "플레인그릭요거트")),
    "두유": Processed("두유", "100ml", 200, "두유", FLAVORED, aliases=("검은콩두유", "콩두유")),
    "두부": Processed("두부", "100g", 80, "두부", TOFU_DISHES + "|순두부|연두부", aliases=("생두부", "손두부", "데친두부", "찐두부")),
    "순두부": Processed("두부", "100g", 80, "순두부|연두부", TOFU_DISHES, aliases=("연두부",)),
}  # fmt: skip


class RawFood(NamedTuple):
    """원재료성식품 자료(100g당 값)에서 그대로 먹는 음식 하나."""

    row: str  # 자료의 식품명
    serving: float
    aliases: tuple[str, ...] = ()


# 1인 1회 분량: 식약처 「노인 영양지수 교육자료」(출처: 한국인 영양소 섭취기준)의 과일 100g(참외 150g), 채소 70g, 땅콩 10g.
# 교육자료에 이름이 없는 과일·견과류·채소도 같은 묶음의 분량을 쓴다. 깻잎·고추처럼 70g을 한 번에 먹기 어려운 채소는 넣지 않는다.
FRUIT, NUTS, VEGETABLE = 100, 10, 70
RAW_FOODS = {
    "사과": RawFood("사과_생것", FRUIT), "배": RawFood("배_생것", FRUIT), "바나나": RawFood("바나나_생것", FRUIT),
    "귤": RawFood("귤_온주밀감_생것", FRUIT, ("감귤", "밀감")), "한라봉": RawFood("귤_한라봉_생것", FRUIT),
    "천혜향": RawFood("귤_천혜향_생것", FRUIT), "레드향": RawFood("귤_레드향_생것", FRUIT),
    "오렌지": RawFood("오렌지_생것", FRUIT), "딸기": RawFood("딸기_개량종_생것", FRUIT),
    "포도": RawFood("포도_캠벨얼리_생것", FRUIT, ("캠벨포도",)), "거봉": RawFood("포도_거봉_생것", FRUIT),
    "샤인머스켓": RawFood("포도_청포도(샤인머스켓)_껍질 포함_생것", FRUIT, ("샤인머스캣", "청포도")),
    "참외": RawFood("참외_씨 포함_생것", 150), "수박": RawFood("수박_적육질_생것", FRUIT),
    "멜론": RawFood("멜론_머스크_생것", FRUIT), "복숭아": RawFood("복숭아_백도_생것", FRUIT, ("백도",)),
    "황도": RawFood("복숭아_황도_생것", FRUIT), "천도복숭아": RawFood("복숭아_천도_생것", FRUIT),
    "자두": RawFood("자두_후무사_생것", FRUIT), "살구": RawFood("살구_생것", FRUIT), "체리": RawFood("체리_생것", FRUIT),
    "단감": RawFood("감_단감_생것", FRUIT, ("감",)), "연시": RawFood("감_연시_생것", FRUIT, ("홍시",)),
    "키위": RawFood("키위_그린_생것", FRUIT, ("그린키위", "참다래")), "골드키위": RawFood("키위_골드_생것", FRUIT),
    "블루베리": RawFood("블루베리_생것", FRUIT), "파인애플": RawFood("파인애플_생것", FRUIT),
    "망고": RawFood("망고_생것", FRUIT), "석류": RawFood("석류_생것", FRUIT), "무화과": RawFood("무화과_승정도후인_생것", FRUIT),
    "아보카도": RawFood("아보카도_생것", FRUIT),
    "아몬드": RawFood("아몬드_볶은것", NUTS), "호두": RawFood("호두_말린것", NUTS), "땅콩": RawFood("땅콩_볶은것", NUTS),
    "잣": RawFood("잣_볶은것", NUTS), "피스타치오": RawFood("피스타치오넛_볶은것", NUTS), "피칸": RawFood("피칸_말린것", NUTS),
    "해바라기씨": RawFood("해바라기씨_볶은것", NUTS), "호박씨": RawFood("호박씨_말린것", NUTS),
    "토마토": RawFood("토마토_생것", VEGETABLE), "방울토마토": RawFood("토마토_방울토마토_생것", VEGETABLE),
    "상추": RawFood("상추_잎상추_적상추_생것", VEGETABLE, ("적상추", "상추쌈")),
    "양상추": RawFood("상추_완전결구상추(양상추)_청상추_생것", VEGETABLE),
    "오이": RawFood("오이_개량종_생것", VEGETABLE, ("생오이",)), "당근": RawFood("당근_뿌리_생것", VEGETABLE, ("생당근",)),
    "양배추": RawFood("양배추_생것", VEGETABLE), "찐양배추": RawFood("양배추_삶은것", VEGETABLE, ("삶은양배추", "양배추쌈")),
    "파프리카": RawFood("파프리카(착색단고추)_빨간색_생것", VEGETABLE),
    "브로콜리": RawFood("브로콜리_데친것", VEGETABLE, ("데친브로콜리", "삶은브로콜리")),
}  # fmt: skip
PROCESSED_COLUMNS = (
    "에너지(kcal)", "단백질(g)", "식이섬유(g)", "칼슘(mg)", "포화지방산(g)", "나트륨(mg)", "콜레스테롤(mg)",
)  # fmt: skip


def number(value: str | None) -> float | None:
    try:
        return float(value or "")
    except ValueError:
        return None  # 값이 없는 영양소는 0으로 바꾸지 않는다


def grams(value: str | None) -> tuple[float, str] | None:
    m = re.fullmatch(r"([\d.]+)\s*(g|ml)", (value or "").strip(), re.IGNORECASE)
    return (float(m[1]), m[2].lower()) if m else None


def rows(paths: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        out += data["records"] if isinstance(data, dict) else data
    return out


def processed_foods(path: str) -> tuple[dict[str, list[Any]], str]:
    """가공식품 CSV에서 PROCESSED의 1인분 값을 낸다. (코드 → 값, 자료 기준일)"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        products = list(csv.DictReader(f))
    foods: dict[str, list[Any]] = {}
    for name, rule in PROCESSED.items():
        same = [
            p
            for p in products
            if rule.kind in p["식품소분류명"]
            and "콩기름" not in p["식품소분류명"]
            and p["영양성분함량기준량"] == rule.basis
            and re.search(rule.name, p["식품명"])
            and not re.search(rule.without, p["식품명"])
        ]
        amount = grams(rule.basis)
        assert amount
        values: list[float | None] = []
        counts = []
        for column in PROCESSED_COLUMNS:
            known = [v for p in same if (v := number(p[column])) is not None]
            counts.append(len(known))
            if rule.dairy and column == "식이섬유(g)":
                # 식이섬유는 식물에 든 성분이다. 값을 적은 유제품은 몇 개뿐이고 식이섬유를 넣은 제품이 섞여 0으로 둔다
                values.append(0.0)
            else:
                values.append(round(statistics.median(known) * rule.serving / amount[0], 2) if known else None)
        print(
            f"{name}: 제품 {len(same)}개, 값이 있는 제품 수 {dict(zip(COLUMNS, counts, strict=True))}, 1인분 {values}"
        )
        foods[f"P-{name}"] = [name, rule.serving, *values]
    return foods, max(p["데이터기준일자"] for p in products)


def raw_foods(raw: list[dict[str, Any]]) -> dict[str, list[Any]]:
    """원재료성식품 자료에서 RAW_FOODS의 1인분 값을 낸다. (코드 → 값)"""
    by_name = {row["FOOD_NM"]: row for row in raw}
    foods: dict[str, list[Any]] = {}
    for name, rule in RAW_FOODS.items():
        row = by_name.get(rule.row)
        if row is None or row["NUT_CON_SRTR_QUA"] != "100g":
            raise SystemExit(f"원재료 자료에 100g당 값이 있는 '{rule.row}'이 없어요.")
        values = [number(row[c]) for c in COLUMNS]
        if None in values:
            raise SystemExit(f"원재료 '{rule.row}'에 빈 값이 있어요.")
        foods[f"R-{name}"] = [name, rule.serving, *(round((v or 0) * rule.serving / 100, 2) for v in values)]
    return foods


def add_names(index: dict[str, str], prefix: str, rules: Mapping[str, Processed | RawFood]) -> None:
    for name, rule in rules.items():
        for word in (name, *rule.aliases):
            key = food_key(word)
            if key in index:
                raise SystemExit(f"'{word}'이 음식 자료에 이미 있어요.")
            index[key] = f"{prefix}-{name}"


def is_shared(row: dict[str, Any], size: float) -> bool:
    return row["FOOD_LV3_NM"] == "찜류" and size >= STEAMED_FROM


def serving(row: dict[str, Any], rank: int) -> float | None:
    """1인분 중량(자료 단위 그대로 g 또는 ml). 쓸 수 없으면 None."""
    fixed = SERVING_FIXES.get(row["FOOD_NM"])
    size, basis = grams(row["FOOD_SIZE"]), grams(row["NUT_CON_SRTR_QUA"])
    if fixed is not None:
        return fixed if SOURCES[rank] == "외식(분석" and basis and basis[1] == "g" else None
    if size is None or basis is None or size[1] != basis[1]:
        return None
    if is_shared(row, size[0]):
        return STEAMED_SERVING
    if SOURCES[rank] == "외식(분석" and (size[0] == 100 or size[0] > SHARED_MAX.get(row["FOOD_LV3_NM"], 9999)):
        return None
    return size[0]


def pick(candidates: list[tuple[int, dict[str, Any], float]]) -> tuple[dict[str, Any], float]:
    """가장 앞선 출처 안에서 1인분 열량이 가운데인 행."""
    best = min(c[0] for c in candidates)
    same = [(row, size) for rank, row, size in candidates if rank == best]
    same.sort(key=lambda c: ((number(c[0]["ENERC"]) or 0) * c[1], c[0]["FOOD_CD"]))
    return same[(len(same) - 1) // 2]


def keys_of(name: str) -> list[str]:
    """자료의 "된장국_시금치"를 "시금치된장국"으로도, "냉면_물냉면"을 "물냉면"으로도 찾게 한다."""
    parts = name.split("_")
    out = [food_key(name)]
    if len(parts) == 2:
        base, kind = food_key(parts[0]), food_key(parts[1])
        out.append(food_key(kind if kind.endswith(base) else kind + base))
    return out


def build(records: list[dict[str, Any]], processed_csv: str) -> dict[str, Any]:
    raw = [row for row in records if row["DATA_CD"] != "R"]
    materials = [row for row in records if row["DATA_CD"] == "R"]
    groups: dict[str, list[tuple[int, dict[str, Any], float]]] = defaultdict(list)
    for row in raw:
        rank = next((i for i, s in enumerate(SOURCES) if row["FOOD_ORIGIN_NM"].startswith(s)), None)
        if (
            rank is None
            or "간편조리세트" in row["FOOD_NM"]
            or "액상커피" in row["FOOD_NM"]
            or row["FOOD_NM"] in EXCLUDED
            or row["FOOD_CD"] in EXCLUDED_CODES
        ):
            continue
        size = serving(row, rank)
        if size:
            # 중량을 어림한 행은 같은 이름의 실제 1인분 중량이 없을 때만 쓴다
            original = grams(row["FOOD_SIZE"])
            estimated = original is not None and is_shared(row, original[0])
            groups[row["FOOD_NM"]].append((rank + len(SOURCES) * estimated, row, size))

    foods: dict[str, list[Any]] = {}
    index: dict[str, str] = {}
    chosen = {name: pick(c) for name, c in groups.items()}
    for name, (row, size) in chosen.items():
        basis = grams(row["NUT_CON_SRTR_QUA"])
        assert basis
        values = [number(row[c]) for c in COLUMNS]
        foods[row["FOOD_CD"]] = [name, size, *(None if v is None else round(v * size / basis[0], 2) for v in values)]
    # 이름이 그대로 맞는 것이 먼저, 뒤집은 이름은 빈자리에만, 별칭은 마지막에 덮어쓴다.
    for position in (0, 1):
        for name, (row, _) in sorted(chosen.items()):
            keys = keys_of(name)
            if position < len(keys):
                index.setdefault(keys[position], row["FOOD_CD"])
    for alias, target in ALIASES.items():
        if target not in chosen:
            raise SystemExit(f"별칭 '{alias}'의 대상 '{target}'이 자료에 없어요.")
        index[food_key(alias)] = chosen[target][0]["FOOD_CD"]
    processed, processed_version = processed_foods(processed_csv)
    foods |= processed | raw_foods(materials)
    add_names(index, "P", PROCESSED)
    add_names(index, "R", RAW_FOODS)
    version = max(row["CRTR_YMD"] for row in raw)
    return {
        "source": "식품의약품안전처(음식·가공식품), 농촌진흥청·국립수산과학원(원재료성식품), 전국통합식품영양성분정보 표준데이터",
        "url": "https://www.data.go.kr/data/15100070/standard.do",
        "processed_url": "https://www.data.go.kr/data/15100066/standard.do",
        "raw_url": "https://www.data.go.kr/data/15100065/standard.do",
        "data_version": version,
        "processed_data_version": processed_version,
        "raw_data_version": max(row["CRTR_YMD"] for row in materials),
        "columns": ["name", "serving", *COLUMNS],
        "foods": dict(sorted(foods.items())),
        "index": dict(sorted(index.items())),
    }


def dump(table: dict[str, Any]) -> str:
    """음식 하나를 한 줄로 적어 자료가 바뀌면 바뀐 음식만 보이게 한다."""
    head = {k: v for k, v in table.items() if k not in ("foods", "index")}
    lines = [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in head.items()]
    for part in ("foods", "index"):
        body = ",\n".join(
            f"    {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}"
            for k, v in table[part].items()
        )
        lines.append(f'  "{part}": {{\n{body}\n  }}')
    return "{\n" + ",\n".join(lines) + "\n}\n"


if __name__ == "__main__":
    sheets = [p for p in sys.argv[1:] if p.endswith(".csv")]
    records = [p for p in sys.argv[1:] if not p.endswith(".csv")]
    if not records or len(sheets) != 1:
        raise SystemExit(__doc__)
    result = build(rows(records), sheets[0])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(dump(result), encoding="utf-8")
    energy = [f[2] for f in result["foods"].values()]
    print(
        f"음식 {len(result['foods'])}개, 이름 {len(result['index'])}개, 1인분 열량 중앙값 {statistics.median(energy)}"
    )
