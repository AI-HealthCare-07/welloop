"""음식명으로 식단 확인 항목 체크를 "제안"한다 (API 51-1, REQ-FOOD-003, 챌린지 설계서 v0.3 5.1).

- AI가 아니라 이 규칙이 정한다. 그래서 "고등어구이를 보고 골랐어요"처럼 근거 음식을 함께 돌려줄 수 있다.
- 제안일 뿐이다. 사용자가 켜거나 끈 체크만 기록하고(36-1번), 사진 결과로 달성을 확정하지 않는다.
- DIT-02(튀김·과자·빵 쉬는 날)는 하루 전체를 봐야 하고, DIT-06(국물 반만)은 먹기 전 사진으로 알 수 없어 제안하지 않는다.
- DIT-04(채소 반찬, 하루 두 끼)는 이 끼니에 채소 반찬이 있으면 제안하고, 두 끼째인지는 사용자가 정한다.
"""

FISH_BLUE = ("고등어", "꽁치", "삼치", "정어리", "전갱이", "청어", "방어", "참치")  # 등푸른 생선 (G1)
FISH_OTHER = (
    "연어", "갈치", "조기", "굴비", "가자미", "명태", "동태", "코다리", "황태", "북어", "대구",
    "광어", "우럭", "도미", "임연수", "전어", "생선",
)  # fmt: skip
LEGUME = (
    "두부",
    "청국장",
    "비지",
    "콩자반",
    "콩조림",
    "콩국",
)  # "콩나물"은 채소, 콩밥은 잡곡(DIT-03)으로만 본다 (#238 은지님)
LEAN_MEAT = ("닭가슴살", "살코기", "안심")
FATTY_MEAT = (
    "삼겹", "갈비", "족발", "보쌈", "곱창", "대창", "막창", "차돌", "치킨", "돈가스", "돈까스",
    "햄", "소시지", "베이컨", "스팸",
)  # fmt: skip
WHOLE_GRAIN = ("잡곡", "현미", "보리", "귀리", "흑미", "오곡", "통밀", "기장", "수수", "콩밥")
VEGETABLE = (
    "나물", "무침", "샐러드", "쌈", "겉절이", "김치", "깍두기", "시금치", "콩나물", "숙주", "브로콜리",
    "오이", "버섯", "호박", "가지", "상추", "깻잎", "미역", "톳", "우엉", "연근", "양배추", "배추",
    "파래", "고사리", "도라지", "채소", "야채", "묵은지", "고추",
)  # fmt: skip


# 글자 포함만으로는 엇나가는 경우를 끝말·가공식품 단어로 거른다 (#238 도엽님 리뷰)
SOUP_ENDINGS = ("찌개", "국", "탕", "전골")  # 김치찌개·미역국은 채소 "반찬"으로 세지 않는다
# 채소가 들어가도 반찬이 아닌 것: 밥·전·면·떡·빵 요리, 음료, 양념 (김치볶음밥·김치전·쌈장)
NOT_SIDE_ENDINGS = (
    *SOUP_ENDINGS,
    "밥",
    "죽",
    "전",
    "부침개",
    "김밥",
    "면",
    "국수",
    "만두",
    "떡",
    "빵",
    "차",
    "장",
    "소스",
    "주스",
)
DRINK_ENDINGS = ("차", "음료", "라떼", "주스", "식혜", "우유")  # 보리차는 잡곡 끼니가 아니다
FISH_PROCESSED = (
    "김밥",
    "마요",
    "통조림",
    "캔",
    "어묵",
    "맛살",
    "볶음밥",
)  # 참치김밥·참치마요는 생선 끼니로 보지 않는다
TUNA_DISHES = ("회", "구이", "스테이크", "뱃살")  # 참치는 대부분 통조림이라 이런 요리일 때만 생선으로 본다
# (#238 은지님 리뷰) 고기가 주재료인 요리는 채소가 들어가도 채소 반찬이 아니다 (보쌈·돼지김치찜·버섯불고기)
MEAT_WORDS = (*FATTY_MEAT, "돼지", "고기", "제육", "닭갈비", "닭볶음")
# 튀긴 생선은 "기름진 고기 대신"(DIT-01, 포화지방 줄이기)으로 보지 않는다. 등푸른 생선 횟수(DIT-05)는 센다
FRIED_WORDS = ("튀김", "가스", "까스", "커틀릿", "프라이", "후라이")


def _has(name: str, words: tuple[str, ...]) -> bool:
    return any(w in name for w in words)


def _is_fish(name: str, kinds: tuple[str, ...]) -> bool:
    if not _has(name, kinds) or _has(name, FISH_PROCESSED):
        return False
    if "참치" in name and not any(w in name for w in kinds if w != "참치"):
        return name == "참치" or _has(name, TUNA_DISHES)
    return True


def _is_whole_grain(name: str) -> bool:
    # 보리굴비(생선)·보리차(음료)처럼 곡물 이름이 앞에 붙은 다른 음식은 뺀다
    return _has(name, WHOLE_GRAIN) and not _has(name, FISH_BLUE + FISH_OTHER) and not name.endswith(DRINK_ENDINGS)


def _is_vegetable_side(name: str) -> bool:
    return _has(name, VEGETABLE) and not name.endswith(NOT_SIDE_ENDINGS) and not _has(name, MEAT_WORDS)


def suggest_items(food_names: list[str]) -> list[tuple[str, list[str]]]:
    """[(항목 코드, 근거 음식명들)] — 코드 순서(DIT-01→05). 띄어쓰기는 무시하고 본다."""
    names = [(n, "".join(n.split())) for n in food_names]
    fatty = any(_has(c, FATTY_MEAT) for _, c in names)

    def protein(c: str) -> bool:
        if _has(c, FRIED_WORDS):
            return False
        return _is_fish(c, FISH_BLUE + FISH_OTHER) or _has(c, LEGUME + LEAN_MEAT)

    rules: list[tuple[str, list[str]]] = [
        # DIT-01: 기름진 고기 대신 살코기·생선·콩. 같은 끼니에 기름진 고기가 있으면 "대신"이 아니므로 제안하지 않는다
        ("DIT-01", [] if fatty else [n for n, c in names if protein(c)]),
        ("DIT-03", [n for n, c in names if _is_whole_grain(c)]),
        ("DIT-04", [n for n, c in names if _is_vegetable_side(c)]),
        ("DIT-05", [n for n, c in names if _is_fish(c, FISH_BLUE)]),
    ]
    return [(code, basis) for code, basis in rules if basis]
