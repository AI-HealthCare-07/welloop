from enum import StrEnum

from tortoise import fields, models

from app.models.enums import Intensity, YesNoUnknown
from app.models.users import User


class ChallengeCategory(StrEnum):
    DIET = "DIET"
    ACTIVITY = "ACTIVITY"
    WAIST = "WAIST"  # 챌린지 없음, 건강 기록 영역 켜기·끄기용
    SMOKING = "SMOKING"
    ALCOHOL = "ALCOHOL"  # MVP 제외, 값만 유지
    OUTDOOR = "OUTDOOR"  # v0.3 MVP 챌린지 없음, 값만 유지
    REST = "REST"  # v0.3 MVP 챌린지 없음, 값만 유지


class ChallengeCycle(StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"


class GoalType(StrEnum):
    WEEKLY_DAYS = "WEEKLY_DAYS"
    WEEKLY_COUNT = "WEEKLY_COUNT"  # v0.3 MVP 사용 챌린지 없음
    WEEKLY_TOTAL = "WEEKLY_TOTAL"  # ACT-11 판 시간 + 유산소 10분 이상 기록
    ONCE = "ONCE"
    EVENT_RATIO = "EVENT_RATIO"
    TOOL = "TOOL"  # v0.3 MVP 사용 챌린지 없음
    DAILY_CHECKLIST = "DAILY_CHECKLIST"  # DIT-10, 항목 결과는 challenge_log_items
    STREAK = "STREAK"  # SMK-10, 단계 없음


class UserChallengeStatus(StrEnum):
    ACTIVE = "ACTIVE"
    MAINTENANCE = "MAINTENANCE"
    PAUSED = "PAUSED"
    SAFETY_HOLD = "SAFETY_HOLD"  # 안전 제한 (SR-035), 실천 독려 알림 제외
    ENDED = "ENDED"


class ChallengeEndReason(StrEnum):
    USER_STOPPED = "USER_STOPPED"
    ADMIN_DEACTIVATED = "ADMIN_DEACTIVATED"
    SAFETY_EXCLUDED = "SAFETY_EXCLUDED"
    COMPLETED = "COMPLETED"


class EventResult(StrEnum):
    NO_EVENT = "NO_EVENT"
    KEPT = "KEPT"
    NOT_KEPT = "NOT_KEPT"


class ChecklistResult(StrEnum):
    KEPT = "KEPT"  # 분자·분모
    NOT_KEPT = "NOT_KEPT"  # 분모만. 항목 단위 미기록·해당 없음은 두지 않음


class WeeklyResult(StrEnum):
    ACHIEVED = "ACHIEVED"
    ALMOST = "ALMOST"
    STARTED = "STARTED"
    RESTED = "RESTED"
    NO_RECORD = "NO_RECORD"  # 0%와 구분 (REQ-DASH-005)


class ExerciseClass(StrEnum):
    AEROBIC = "AEROBIC"
    STRENGTH = "STRENGTH"
    FLEXIBILITY = "FLEXIBILITY"


class ExerciseLogSource(StrEnum):
    TIMER = "TIMER"  # 집 운동 "그만하기" 자동 생성, minutes = rounds × 1분
    MANUAL = "MANUAL"  # 직접 입력 (IN-062)


class MealType(StrEnum):
    BREAKFAST = "BREAKFAST"
    LUNCH = "LUNCH"
    DINNER = "DINNER"
    SNACK = "SNACK"


class DietInputSource(StrEnum):
    DIRECT = "DIRECT"  # REQ-FOOD-002
    PHOTO_CONFIRMED = "PHOTO_CONFIRMED"  # REQ-FOOD-001, P1


class Challenge(models.Model):
    """ERD v3.0 challenges — 챌린지 마스터 (챌린지 설계서 v0.3 3·5장, REQ-CHAL-002·010, REQ-ADMIN-007).

    관리자는 노출 여부·안내 문구만 바꿀 수 있고 목표·추천·제외 조건은 설계서 개정으로만 변경.
    MVP 초기 데이터 5개(DIT-10, ACT-11~13, SMK-10)는 마이그레이션 2_20261209200000_core_mvp에서 넣는다.
    """

    id = fields.BigIntField(primary_key=True, source_field="challenge_id")
    code = fields.CharField(max_length=10, unique=True)  # 예: ACT-11
    category = fields.CharEnumField(enum_type=ChallengeCategory)
    title = fields.CharField(max_length=20)
    description = fields.CharField(max_length=255)  # 문구 표준표 금지어 검사
    challenge_cycle = fields.CharEnumField(enum_type=ChallengeCycle, default=ChallengeCycle.WEEKLY)
    goal_type = fields.CharEnumField(enum_type=GoalType)
    level_targets = fields.JSONField[dict[str, int | str]](
        null=True
    )  # {"level_1": 60, "level_2": 100, "level_3": 150, "unit": "분"}
    intensity = fields.CharEnumField(enum_type=Intensity, null=True)  # 신체활동만
    is_core = fields.BooleanField(default=True)
    is_high_volume = fields.BooleanField(default=False)  # v0.3 MVP 대상 없음
    recommend_rule = fields.CharField(max_length=20, null=True)  # 예: R-ACT
    safety_exclusion_rules = fields.JSONField[list[str]](null=True)  # Exercise_restriction 값 배열
    clinical_guideline_ref = fields.CharField(max_length=50, null=True)  # 예: G7,G1,G5,G6
    source_label = fields.CharField(max_length=255, null=True)  # 챌린지 안내서 출처 문구 (TBD-025)
    verify_method = fields.CharField(max_length=50, null=True)  # 예: CAMERA,TIMER,BUTTON
    is_physical = fields.BooleanField(default=False)  # 운동 허용 범위·이상 혈압 안전 제한 대상
    is_active = fields.BooleanField(default=True)
    updated_by: fields.ForeignKeyNullableRelation[User] = fields.ForeignKeyField(
        "models.User",
        related_name="updated_challenges",
        source_field="updated_by",
        null=True,
        on_delete=fields.SET_NULL,
    )
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "challenges"


class UserChallenge(models.Model):
    """ERD v3.0 user_challenges — 사용자가 수락한 챌린지 (REQ-CHAL-002·006·008, IN-050·094).

    연속·누적 일수 원본은 challenge_logs, streak_days 등은 계산 캐시. 동시 진행 수 제한은 TBD-012.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="user_challenges", source_field="user_id"
    )
    challenge: fields.ForeignKeyRelation[Challenge] = fields.ForeignKeyField(
        "models.Challenge", related_name="user_challenges", source_field="challenge_id", on_delete=fields.RESTRICT
    )
    current_level = fields.IntField(default=1)  # 1~3 (SMK-10은 1로 저장, 화면 표시 안 함)
    status = fields.CharEnumField(enum_type=UserChallengeStatus, default=UserChallengeStatus.ACTIVE)
    started_on = fields.DateField()
    ended_on = fields.DateField(null=True)
    end_reason = fields.CharEnumField(enum_type=ChallengeEndReason, null=True)  # status = ENDED일 때만
    quit_intention = fields.CharEnumField(enum_type=YesNoUnknown, null=True)  # SMK-10 시작 때만 (IN-050)
    streak_days = fields.IntField(null=True)
    total_days = fields.IntField(null=True)
    best_streak_days = fields.IntField(null=True)
    streak_confirmed_until = fields.DateField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "user_challenges"
        indexes = (("user_id", "status"),)


class ChallengeLog(models.Model):
    """ERD v3.0 challenge_logs — 챌린지 일별 기록 (REQ-CHAL-004·006, 챌린지 설계서 v0.3 5.1·6장).

    행이 없는 날 = 미기록(0과 구분). 당일·전날까지만 입력·수정. WEEKLY_TOTAL 분은 exercise_logs에서 계산.
    """

    id = fields.BigIntField(primary_key=True)
    user_challenge: fields.ForeignKeyRelation[UserChallenge] = fields.ForeignKeyField(
        "models.UserChallenge", related_name="logs", source_field="user_challenge_id"
    )
    log_date = fields.DateField()
    is_done = fields.BooleanField(null=True)  # WEEKLY_DAYS·WEEKLY_COUNT·ONCE·TOOL·STREAK
    event_result = fields.CharEnumField(enum_type=EventResult, null=True)  # EVENT_RATIO
    exercise_log: fields.ForeignKeyNullableRelation["ExerciseLog"] = fields.ForeignKeyField(
        "models.ExerciseLog",
        related_name="challenge_logs",
        source_field="exercise_log_id",
        null=True,
        on_delete=fields.SET_NULL,
    )
    checklist_closed_at = fields.DatetimeField(null=True)  # DAILY_CHECKLIST 「오늘 확인 마치기」
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "challenge_logs"
        unique_together = (("user_challenge_id", "log_date"),)


class ChallengeLogItem(models.Model):
    """ERD v3.0 challenge_log_items — DIT-10 확인 항목 결과 (REQ-FOOD-003, 챌린지 설계서 v0.3 5.1·9장).

    ERD 복합 PK (challenge_log_id, item_code)는 대리 키 id + 고유 제약으로 구현.
    """

    id = fields.BigIntField(primary_key=True)
    challenge_log: fields.ForeignKeyRelation[ChallengeLog] = fields.ForeignKeyField(
        "models.ChallengeLog", related_name="items", source_field="challenge_log_id"
    )
    item_code = fields.CharField(max_length=6)  # DIT-01~06
    result = fields.CharEnumField(enum_type=ChecklistResult)
    was_suggested = fields.BooleanField(default=False)  # 제안만으로 달성 확정 금지
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "challenge_log_items"
        unique_together = (("challenge_log_id", "item_code"),)


class WeeklyChallengeResult(models.Model):
    """ERD v3.0 weekly_challenge_results — 챌린지별 주간 결과 (REQ-CHAL-004, REQ-DASH-005).

    ERD 복합 PK (user_challenge_id, week_start)는 대리 키 id + 고유 제약으로 구현.
    """

    id = fields.BigIntField(primary_key=True)
    user_challenge: fields.ForeignKeyRelation[UserChallenge] = fields.ForeignKeyField(
        "models.UserChallenge", related_name="weekly_results", source_field="user_challenge_id"
    )
    week_start = fields.DateField()  # 월요일 (KST)
    level = fields.IntField()
    target_value = fields.DecimalField(max_digits=6, decimal_places=1)  # 일할 조정 후
    actual_value = fields.DecimalField(max_digits=6, decimal_places=1, null=True)
    achievement_rate = fields.IntField(null=True)  # 0~100, 미집계 null
    result = fields.CharEnumField(enum_type=WeeklyResult)
    computed_at = fields.DatetimeField()

    class Meta:
        table = "weekly_challenge_results"
        unique_together = (("user_challenge_id", "week_start"),)


class WeeklySummary(models.Model):
    """ERD v3.0 weekly_summaries — 주간 요약 (REQ-NOTI-004, REQ-DASH-002).

    건강지표 수치·예측 결과는 넣지 않음. ERD 복합 PK (user_id, week_start)는 대리 키 id + 고유 제약.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="weekly_summaries", source_field="user_id"
    )
    week_start = fields.DateField()
    overall_rate = fields.IntField(null=True)  # 기록 없는 주 null
    result = fields.CharEnumField(enum_type=WeeklyResult)
    recorded_days = fields.IntField(default=0)
    streak_weeks = fields.IntField(default=0)
    computed_at = fields.DatetimeField()

    class Meta:
        table = "weekly_summaries"
        unique_together = (("user_id", "week_start"),)


class UserCategory(models.Model):
    """ERD v3.0 user_categories — 사용자별 관리·기록 카테고리 (API 30·31, REQ-CHAL-001).

    ERD 복합 PK (user_id, category)는 대리 키 id + 고유 제약으로 구현.
    priority는 추천 순서(1이 먼저)이며 모델 예측값·SHAP은 쓰지 않음.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="categories", source_field="user_id"
    )
    category = fields.CharEnumField(enum_type=ChallengeCategory)
    priority = fields.IntField(null=True)
    is_active = fields.BooleanField(default=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "user_categories"
        unique_together = (("user_id", "category"),)


class UserStreak(models.Model):
    """ERD v3.0 user_streaks — 서비스 전체 연속 기록 (REQ-GAME-001). TOOL 챌린지 제외.

    ERD PK user_id는 대리 키 id + user_id 고유(1:1)로 구현.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.OneToOneRelation[User] = fields.OneToOneField(
        "models.User", related_name="streak", source_field="user_id"
    )
    current_weeks = fields.IntField(default=0)
    best_weeks = fields.IntField(default=0)
    current_days = fields.IntField(default=0)
    best_days = fields.IntField(default=0)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "user_streaks"


class ExerciseType(models.Model):
    """ERD v3.0 exercise_types — 운동 종목 (챌린지 설계서 v0.3 5.2·5.2.1, REQ-LOG-001).

    집 운동 3종(제자리 걷기 11·스쿼트 12·앉아서 하는 운동 13)과 5.2.1 종목 초안은 마이그레이션에서 넣는다.
    """

    id = fields.BigIntField(primary_key=True)
    name = fields.CharField(max_length=50, unique=True)
    exercise_class = fields.CharEnumField(enum_type=ExerciseClass)
    default_intensity = fields.CharEnumField(enum_type=Intensity)
    is_seated = fields.BooleanField(default=False)  # SEATED_ONLY 허용 판정 (ACT-13)
    sort_order = fields.IntField(null=True)
    is_active = fields.BooleanField(default=True)

    class Meta:
        table = "exercise_types"


class ExerciseLog(models.Model):
    """ERD v3.0 exercise_logs — 운동 기록 (IN-062, REQ-LOG-001, REQ-CHAL-005, 챌린지 설계서 v0.3 5.2.1·6.6).

    신체활동 챌린지 실적은 여기서 계산. 칼로리 저장 안 함. 당일·전날까지만 입력·수정.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="exercise_logs", source_field="user_id"
    )
    log_date = fields.DateField()
    exercise_type: fields.ForeignKeyRelation[ExerciseType] = fields.ForeignKeyField(
        "models.ExerciseType", related_name="logs", source_field="exercise_type_id", on_delete=fields.RESTRICT
    )
    custom_name = fields.CharField(max_length=30, null=True)  # 기타 종목 직접 입력
    minutes = fields.IntField()  # 1~300, TIMER는 rounds × 1분 고정
    intensity = fields.CharEnumField(enum_type=Intensity)  # 사용자가 고른 체감 강도
    source = fields.CharEnumField(enum_type=ExerciseLogSource, default=ExerciseLogSource.MANUAL)
    rounds = fields.IntField(null=True)  # TIMER만, 1분 채운 판 수 (유리구슬 원본)
    sets = fields.IntField(null=True)
    reps = fields.IntField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "exercise_logs"
        indexes = (("user_id", "log_date"),)


class MealLog(models.Model):
    """ERD v3.0 meal_logs — 식단 기록 (P1, REQ-FOOD-001~003, IN-081·084·085, SR-018·039).

    사진 원본·이미지 경로는 저장하지 않음. 식사 등급·칼로리 없음. 챌린지 달성 자동 확정 금지.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="meal_logs", source_field="user_id"
    )
    eaten_at = fields.DatetimeField()  # 실제 섭취 일시, 신규 과거 기록은 최근 7일
    meal_date = fields.DateField()  # eaten_at의 KST 날짜 (조회용)
    meal_type = fields.CharEnumField(enum_type=MealType)
    input_source = fields.CharEnumField(enum_type=DietInputSource)
    feedback_content = fields.TextField(null=True)  # 금지어 검사 통과 문구만 (API 52·53)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "meal_logs"
        indexes = (("user_id", "meal_date"),)


class MealItem(models.Model):
    """ERD v3.0 meal_items — 식단 음식명 (IN-082). 칼로리·영양성분·섭취량 없음 (IN-083 폐기)."""

    id = fields.BigIntField(primary_key=True)
    meal_log: fields.ForeignKeyRelation[MealLog] = fields.ForeignKeyField(
        "models.MealLog", related_name="items", source_field="meal_log_id"
    )
    food_name = fields.CharField(max_length=100)  # 사용자가 확인·수정한 값
    # ERD의 food_id(→ foods, 영양소 분석 REQ-FOOD-004)는 #234 제안이라 아직 두지 않는다.
    # 하루 영양 합계 API(TBD-036)에 food_id가 들어가면 foods 모델과 함께 마이그레이션으로 추가.

    class Meta:
        table = "meal_items"
