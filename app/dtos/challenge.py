"""챌린지·실천 기록·게이미피케이션 DTO (API 명세서 v0.2 04 구역 32~37, 43, 43-1)."""

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.models.challenges import (
    ChallengeCategory,
    ChallengeCycle,
    ChallengeEndReason,
    ChecklistResult,
    ExerciseClass,
    ExerciseLogSource,
    GoalType,
    UserChallengeStatus,
    WeeklyResult,
)
from app.models.enums import Intensity, YesNoUnknown

# ── 32. 추천 ──


class RecommendedItem(BaseModel):
    challenge_id: int
    code: str
    category: ChallengeCategory
    title: str
    description: str
    challenge_cycle: ChallengeCycle
    goal_type: GoalType
    intensity: Intensity | None
    recommended_level: int
    target_value: float | None
    target_unit: str | None
    is_recommended: bool  # "함께 해 볼까요?" 표시. false면 직접 선택만
    is_preselected: bool  # DIT-10만 true (TBD-012 제안)
    is_physical: bool
    verify_method: str | None
    guide_anchor_key: str  # 챌린지 안내서 근거로 연결 (REQ-CHAL-010)
    evidence_refs: list[str]  # 근거 지침 코드 (예: G1, G2). 출처 문구는 안내서에 둔다
    priority_reason: str | None
    notice: str | None = None  # 의료진 식이 제한 등 (설계서 4.3)


class ExcludedItem(BaseModel):
    challenge_id: int
    code: str
    category: ChallengeCategory
    title: str
    is_physical: bool
    lock_kind: str  # RESTRICTION(운동 허용 범위) | BP(혈압 안전 제한)
    excluded_reason_code: str
    excluded_message: str
    guide_anchor_key: str
    evidence_refs: list[str]


class RecommendationResponse(BaseModel):
    max_selectable_count: int | None = None
    recommended_items: list[RecommendedItem]
    excluded_items: list[ExcludedItem]


# ── 33. 배정 ──


class ChallengeSelection(BaseModel):
    challenge_id: int
    level: Annotated[int, Field(ge=1, le=3)] = 1
    quit_intention: YesNoUnknown | None = None
    started_on: date | None = None


class AssignRequest(BaseModel):
    selections: Annotated[list[ChallengeSelection], Field(min_length=1, max_length=10)]


class AssignedItem(BaseModel):
    user_challenge_id: int
    challenge_id: int
    code: str
    title: str
    challenge_cycle: ChallengeCycle
    goal_type: GoalType
    started_on: date
    status: UserChallengeStatus
    current_level: int
    adjusted_target_value: float | None
    quit_intention: YesNoUnknown | None


class AssignResponse(BaseModel):
    assigned_items: list[AssignedItem]


# ── 34. 진행 현황 ──


class SmokingDay(BaseModel):
    log_date: date
    is_done: bool  # true 피우지 않았어요 / false 피웠어요


class ActiveItem(BaseModel):
    user_challenge_id: int
    challenge_id: int
    code: str
    category: ChallengeCategory
    title: str
    challenge_cycle: ChallengeCycle
    goal_type: GoalType
    status: UserChallengeStatus
    current_level: int
    week_level: int  # 이번 주 계산에 쓰는 단계 (단계 변경은 다음 주 월요일부터)
    target_value: float | None
    actual_value: float | None
    unit: str | None
    achievement_rate: int | None
    weekly_result: WeeklyResult
    is_physical: bool
    verify_method: str | None
    included_in_overall_avg: bool
    status_notice: str | None = None
    lock_reason_code: str | None = None
    # DIT-10
    weekly_recorded_days: int | None = None
    weekly_elapsed_days: int | None = None
    weekly_fish_count: int | None = None
    is_today_closed: bool | None = None
    # ACT
    weekly_rounds: int | None = None
    # SMK-10
    quit_intention: YesNoUnknown | None = None
    streak_days: int | None = None
    total_days: int | None = None
    best_streak_days: int | None = None
    today_is_done: bool | None = None
    started_on: date | None = None  # 이 날짜 전은 기록할 수 없다
    recent_days: list[SmokingDay] | None = None  # 기준일까지 최근 7일 중 기록한 날만 (출석부 표시용)
    show_quit_support: bool | None = None


class ActiveListResponse(BaseModel):
    reference_date: date
    week_start: date
    overall_weekly_rate: int | None
    overall_weekly_result: WeeklyResult
    mrs_monthly_prompt_due: bool | None = None  # MRS 이용 허락(TBD-032) 전에는 null
    items: list[ActiveItem]


# ── 34-1. 중단·멈춤·단계 변경·교체 ──


class ModifyAction(StrEnum):
    STOP = "STOP"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    CHANGE_LEVEL = "CHANGE_LEVEL"
    REPLACE = "REPLACE"


class ModifyRequest(BaseModel):
    action: ModifyAction
    new_level: Annotated[int | None, Field(ge=1, le=3)] = None
    new_challenge_id: int | None = None
    quit_intention: YesNoUnknown | None = None


class ModifyResponse(BaseModel):
    previous_user_challenge_id: int
    status: UserChallengeStatus
    end_reason: ChallengeEndReason | None
    current_level: int
    effective_from: date | None = None  # 단계 변경 적용 시작일 (다음 주 월요일)
    notice: str | None = None
    new_assigned_item: AssignedItem | None = None
    updated_at: datetime


# ── 35. 주간 결과·단계 조정 제안 ──


class SuggestionType(StrEnum):
    LEVEL_UP = "LEVEL_UP"
    LEVEL_DOWN = "LEVEL_DOWN"
    SWITCH = "SWITCH"
    MAINTAIN = "MAINTAIN"


class SuggestionStatus(StrEnum):
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"


class WeekResultItem(BaseModel):
    week_start: date
    level: int
    target_value: float | None
    actual_value: float | None
    achievement_rate: int | None
    result: WeeklyResult
    stamp_label: str | None
    message: str


class SuggestionItem(BaseModel):
    suggestion_id: int | None = None  # level_suggestions 테이블이 생기면 채운다
    user_challenge_id: int
    code: str
    title: str
    current_level: int
    suggestion_type: SuggestionType | None
    suggested_level: int | None
    message: str | None
    recent_weeks: list[WeekResultItem]


class TransitionListResponse(BaseModel):
    evaluated_week_start: date
    effective_from_monday: date
    items: list[SuggestionItem]


class TransitionDecision(BaseModel):
    suggestion_id: int | None = None
    user_challenge_id: int
    status: SuggestionStatus
    suggestion_type: SuggestionType | None = None


class TransitionRequest(BaseModel):
    decisions: Annotated[list[TransitionDecision], Field(min_length=1, max_length=20)]


class TransitionResponse(BaseModel):
    processed_count: int
    accepted_count: int
    effective_from_monday: date


# ── 35-1. 운동 종목 ──


class ExerciseTypeItem(BaseModel):
    exercise_type_id: int
    name: str
    exercise_class: ExerciseClass
    default_intensity: Intensity
    is_seated: bool


class ExerciseTypeListResponse(BaseModel):
    items: list[ExerciseTypeItem]


# ── 36·37. 실천·운동 기록 ──


class ActivityLogRequest(BaseModel):
    log_date: date
    source: ExerciseLogSource | None = None
    user_challenge_id: int | None = None
    exercise_type_id: int | None = None
    custom_name: Annotated[str | None, Field(max_length=30)] = None
    rounds: Annotated[int | None, Field(ge=0, le=300)] = None
    minutes: Annotated[int | None, Field(ge=0, le=300)] = None
    intensity: Intensity | None = None
    sets: Annotated[int | None, Field(ge=0, le=100)] = None
    reps: Annotated[int | None, Field(ge=0, le=1000)] = None
    is_done: bool | None = None
    has_exercise_discomfort: bool = False
    has_emergency_symptom: bool = False


class ActivityLogUpdateRequest(BaseModel):
    minutes: Annotated[int | None, Field(ge=1, le=300)] = None
    rounds: Annotated[int | None, Field(ge=1, le=300)] = None
    intensity: Intensity | None = None
    sets: Annotated[int | None, Field(ge=0, le=100)] = None
    reps: Annotated[int | None, Field(ge=0, le=1000)] = None
    custom_name: Annotated[str | None, Field(max_length=30)] = None
    is_done: bool | None = None


class MarbleEarned(BaseModel):
    marble_type: str  # GLASS | CIDER_GREEN | AMBER
    earned_count: int
    today_glass_count: int | None = None
    today_glass_limit: int | None = None


class UpdatedChallenge(BaseModel):
    user_challenge_id: int
    code: str
    actual_value: float | None
    target_value: float | None
    achievement_rate: int | None
    is_completed: bool
    streak_days: int | None = None
    total_days: int | None = None


class SafetyAlertInfo(BaseModel):
    alert_type: str
    message: str
    guidance: list[str]


class ActivityLogResponse(BaseModel):
    log_id: int | None
    log_type: str  # EXERCISE | CHALLENGE
    log_date: date
    source: ExerciseLogSource | None = None
    exercise_type_id: int | None = None
    custom_name: str | None = None
    rounds: int | None = None
    minutes: int | None = None
    intensity: Intensity | None = None
    sets: int | None = None
    reps: int | None = None
    is_done: bool | None = None
    weekly_total_added_minutes: int | None = None
    moderate_plus_aerobic_added_minutes: int | None = None
    marbles_earned: MarbleEarned | None = None
    updated_challenges: list[UpdatedChallenge] = []
    coaching_notice: str | None = None
    show_quit_support: bool | None = None
    safety_alert: SafetyAlertInfo | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── 36-1~36-3. 식단 확인 ──


class ChecklistItemsRequest(BaseModel):
    log_date: date
    kept_item_codes: Annotated[list[str], Field(max_length=6)] = []
    suggested_item_codes: Annotated[list[str], Field(max_length=6)] = []


class ChecklistCloseRequest(BaseModel):
    log_date: date


class ChecklistItemOut(BaseModel):
    item_code: str
    result: ChecklistResult
    was_suggested: bool


class ConfirmedMeal(BaseModel):
    meal_type: str
    food_names: list[str]


class ChecklistResponse(BaseModel):
    user_challenge_id: int
    log_date: date
    is_closed: bool
    checklist_closed_at: datetime | None
    kept_count: int | None = None
    evaluated_item_total: int = 5
    daily_achievement_rate: int | None
    weekly_fish_count: int
    marble_earned: MarbleEarned | None = None
    items: list[ChecklistItemOut]
    confirmed_meals: list[ConfirmedMeal] | None = None


# ── 43·43-1. 게이미피케이션 ──


class StreakOut(BaseModel):
    current_weeks: int
    best_weeks: int
    current_days: int
    best_days: int


class ReportCard(BaseModel):
    week_start: date
    overall_rate: int | None
    result: WeeklyResult
    stamp_label: str | None
    message: str
    continuous_week_threshold: int
    is_threshold_met: bool


class GamificationSummaryResponse(BaseModel):
    challenge_streak: StreakOut
    current_week_report_card: ReportCard
    total_collected_marbles: int
    earned_king_marbles: list[Any] = []


class MarbleByType(BaseModel):
    glass: int
    cider_green: int
    amber: int
    king_marbles_p2: int = 0


class TodayGlass(BaseModel):
    date: date
    earned_today: int
    daily_limit: int


class MarbleDay(BaseModel):
    date: date
    total_count: int
    glass: int
    cider_green: int
    amber: int


class MarblesResponse(BaseModel):
    total_collected_marbles: int
    by_type: MarbleByType
    today_glass_status: TodayGlass
    daily_history: list[MarbleDay]
    notice: str
