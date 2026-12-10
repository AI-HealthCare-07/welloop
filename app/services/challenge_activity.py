"""실천·운동 기록 (API 36·37·37-1·35-1, REQ-LOG-001·005, REQ-CHAL-004~006, SR-020·033·035).

- 카메라 게임(TIMER): 1분을 채운 판(rounds)만 받고 minutes = rounds. 영상·관절 좌표는 받지 않는다(SR-039).
- 직접 입력(MANUAL): 챌린지 달성에는 반영하지만 유리구슬은 주지 않는다(REQ-GAME-005).
- 금연 출석(SMK-10): 하루 한 번 "피우지 않았어요(true) / 피웠어요(false)".
- 기록은 당일·전날까지만 입력·수정·삭제(TBD-013 제안). 수정·삭제는 값 없이 메타데이터만 30일 보관(REQ-LOG-005).
"""

from datetime import date

from fastapi import HTTPException, status

from app.dtos.challenge import (
    ActivityLogRequest,
    ActivityLogResponse,
    ActivityLogUpdateRequest,
    ExerciseTypeItem,
    ExerciseTypeListResponse,
    MarbleEarned,
    SafetyAlertInfo,
    UpdatedChallenge,
)
from app.models.assessments import RecordChangeType
from app.models.challenges import (
    ChallengeLog,
    ExerciseClass,
    ExerciseLog,
    ExerciseLogSource,
    ExerciseType,
    UserChallenge,
    UserChallengeStatus,
)
from app.models.health_logs import AlertSource, AlertType, SafetyAlert
from app.models.users import User
from app.repositories.challenge_repository import ChallengeRepository
from app.services import challenge_rules as rules
from app.services.challenge_consent import (
    not_found,
    now_kst,
    require_health_consent,
    today_kst,
    validation_error,
)
from app.services.challenge_progress import UserChallengeContext, counts_for_act11
from app.services.challenge_service import ChallengeService

LOG_TYPE_EXERCISE = "EXERCISE"
LOG_TYPE_CHALLENGE = "CHALLENGE"

# MSG-021 119 안내 (설계서 4.3, 질병관리청 G16 대응요령). 문구 표준표 확정 전 초안
EMERGENCY_MESSAGE = "지금 바로 119에 도움을 요청하세요."
EMERGENCY_GUIDANCE = [
    "지체 없이 119에 도움을 요청하세요",
    "환자가 직접 운전하는 것은 위험해요",
    "가족이 올 때까지 기다리지 마세요",
    "증상이 그냥 지나갈 거라고 생각하지 마세요",
    "야간이나 주말이라고 외래 진료 시까지 기다리지 마세요",
]
DISCOMFORT_NOTICE = "운동을 멈추고 쉬어 가요. 불편함이 계속되면 의료진과 상의해 보세요."
HOME_MANY_MINUTES_NOTICE = "오늘 많이 움직였어요. 쉬어 가도 좋아요"
QUIT_SUPPORT_NOTICE = "괜찮아요, 내일 다시 출석해요. 금연 상담을 받아 볼까요?"
SMOKED_NOTICE = "괜찮아요, 내일 다시 출석해요"

# "기타(직접 입력)" 종목 — 마이그레이션 3_20261209230000_exercise_other 에서 넣는다. id 대신 이름으로 찾는다
# (테스트 DB는 모델로 만들어 초기 데이터가 없다).
OTHER_EXERCISE_NAME = "기타"


def is_other_exercise(et: ExerciseType) -> bool:
    return et.name == OTHER_EXERCISE_NAME


def checked_custom_name(et: ExerciseType, custom_name: str | None) -> str | None:
    """'기타'면 직접 입력 종목명 필수(앞뒤 공백 제거), 목록 종목이면 저장하지 않는다(None) (설계서 5.2.1, IN-062)."""
    if not is_other_exercise(et):
        return None
    name = (custom_name or "").strip()
    if not name:
        raise validation_error("목록에 없는 운동은 종목 이름을 직접 입력해 주세요.")
    return name


class ActivityLogService:
    def __init__(self) -> None:
        self.repo = ChallengeRepository()
        self.challenges = ChallengeService()

    # ── 35-1 ──
    async def exercise_types(self) -> ExerciseTypeListResponse:
        return ExerciseTypeListResponse(
            items=[
                ExerciseTypeItem(
                    exercise_type_id=t.id,
                    name=t.name,
                    exercise_class=t.exercise_class,
                    default_intensity=t.default_intensity,
                    is_seated=t.is_seated,
                )
                for t in await self.repo.list_exercise_types()
            ]
        )

    # ── 36 ──
    async def create(self, user: User, data: ActivityLogRequest) -> tuple[ActivityLogResponse, int]:
        await require_health_consent(user)
        alert: SafetyAlertInfo | None = None
        if data.has_emergency_symptom:
            # 응급 의심 증상은 기록값 검증보다 먼저 처리한다 (SR-033, SR-035)
            alert = await self._raise_emergency(user, data)
        try:
            resp = await self._create(user, data)
        except HTTPException as err:
            if alert and err.status_code == status.HTTP_400_BAD_REQUEST:
                log_type = LOG_TYPE_CHALLENGE if data.source is None else LOG_TYPE_EXERCISE
                return (
                    ActivityLogResponse(log_id=None, log_type=log_type, log_date=data.log_date, safety_alert=alert),
                    status.HTTP_200_OK,
                )
            raise
        resp.safety_alert = alert
        return resp, status.HTTP_201_CREATED

    async def _raise_emergency(self, user: User, data: ActivityLogRequest) -> SafetyAlertInfo:
        await SafetyAlert.create(
            user_id=user.id,
            alert_type=AlertType.EMERGENCY_119,
            reason_code="EMERGENCY_SYMPTOM",
            source=AlertSource.EXERCISE_LOG if data.source else AlertSource.CHALLENGE_LOG,
            restricts_challenge=True,
        )
        await self.challenges.sync_safety_states(user)  # 신체활동 챌린지 SAFETY_HOLD
        return SafetyAlertInfo(
            alert_type=AlertType.EMERGENCY_119.value, message=EMERGENCY_MESSAGE, guidance=EMERGENCY_GUIDANCE
        )

    async def _create(self, user: User, data: ActivityLogRequest) -> ActivityLogResponse:
        today = today_kst()
        if not rules.is_editable_date(data.log_date, today):
            raise validation_error("기록은 오늘과 어제만 입력할 수 있어요.")
        if data.source is None:
            return await self._create_smoking(user, data, today)
        return await self._create_exercise(user, data, today)

    async def _own_open_uc(self, user: User, user_challenge_id: int) -> UserChallenge:
        uc = await self.repo.get_user_challenge(user.id, user_challenge_id)
        if uc is None or uc.status == UserChallengeStatus.ENDED:
            raise not_found("진행 중인 챌린지를 찾을 수 없어요.")
        return uc

    async def _create_smoking(self, user: User, data: ActivityLogRequest, today: date) -> ActivityLogResponse:
        if data.is_done is None or data.user_challenge_id is None:
            raise validation_error("금연 출석은 챌린지와 「피우지 않았어요 / 피웠어요」를 함께 보내 주세요.")
        if any(v is not None for v in (data.exercise_type_id, data.rounds, data.minutes, data.intensity)):
            raise validation_error("금연 출석에는 운동 항목을 보내지 않아요.")
        uc = await self._own_open_uc(user, data.user_challenge_id)
        if uc.challenge.code != rules.SMK_10:
            raise validation_error("「피우지 않았어요 / 피웠어요」는 금연 출석부에서만 기록해요.")
        if data.log_date < uc.started_on:
            raise validation_error("금연 시작일 전 날짜는 기록할 수 없어요.")
        before = await UserChallengeContext(user.id, today).load()
        amber_before = sum(v["amber"] for v in before.marbles_by_date().values())

        log = await self.repo.get_log(uc.id, data.log_date)
        if log is None:
            log = await ChallengeLog.create(user_challenge_id=uc.id, log_date=data.log_date, is_done=data.is_done)
        else:
            if log.is_done is not None and log.is_done != data.is_done:
                await self.repo.add_change_log(
                    user.id, "challenge_logs", log.id, RecordChangeType.UPDATE, ["is_done"], now_kst()
                )
            log.is_done = data.is_done
            await log.save(update_fields=["is_done", "updated_at"])
        return await self._smoking_response(user, uc, log, today, amber_before)

    async def _smoking_response(
        self, user: User, uc: UserChallenge, log: ChallengeLog, today: date, amber_before: int
    ) -> ActivityLogResponse:
        ctx = await UserChallengeContext(user.id, today).load()
        uc_ctx = next(u for u in ctx.ucs if u.id == uc.id)
        done = ctx.smoking_map(uc_ctx)
        streak, total = rules.smoking_streak(done, today)
        uc.streak_days, uc.total_days, uc.best_streak_days = streak, total, rules.best_smoking_streak(done)
        await uc.save(update_fields=["streak_days", "total_days", "best_streak_days", "updated_at"])
        amber_after = sum(v["amber"] for v in ctx.marbles_by_date().values())
        quit_support = rules.show_quit_support(done, today)
        p = ctx.progress(uc_ctx, rules.week_start_of(log.log_date))
        notice = None
        if log.is_done is False:
            notice = QUIT_SUPPORT_NOTICE if quit_support else SMOKED_NOTICE
        return ActivityLogResponse(
            log_id=log.id,
            log_type=LOG_TYPE_CHALLENGE,
            log_date=log.log_date,
            is_done=log.is_done,
            marbles_earned=(
                MarbleEarned(marble_type="AMBER", earned_count=amber_after - amber_before)
                if amber_after != amber_before
                else None
            ),
            updated_challenges=[
                UpdatedChallenge(
                    user_challenge_id=uc.id,
                    code=rules.SMK_10,
                    actual_value=None,
                    target_value=None,
                    achievement_rate=p.rate,
                    is_completed=False,
                    streak_days=streak,
                    total_days=total,
                )
            ],
            coaching_notice=notice,
            show_quit_support=quit_support,
            created_at=log.created_at,
            updated_at=log.updated_at,
        )

    async def _validate_exercise(self, user: User, data: ActivityLogRequest) -> ExerciseType:
        if data.is_done is not None:
            raise validation_error("운동 기록에는 금연 출석 값을 보내지 않아요.")
        if data.exercise_type_id is None or data.minutes is None or data.intensity is None:
            raise validation_error("종목, 시간, 체감 강도를 모두 입력해 주세요.")
        if not 1 <= data.minutes <= 300:
            raise validation_error("운동 시간은 1분부터 300분까지 입력할 수 있어요.")
        et = await self.repo.get_exercise_type(data.exercise_type_id)
        if et is None:
            raise validation_error("운동 종목을 찾을 수 없어요.")
        # "기타(직접 입력)": 종목명 필수, 체감 강도는 위에서 필수 검사. 카메라 게임(TIMER)은 집 운동 3종만 허용
        data.custom_name = checked_custom_name(et, data.custom_name)
        if data.source == ExerciseLogSource.TIMER:
            await self._validate_timer(user, data, et)
        else:
            if data.rounds is not None:
                raise validation_error("직접 입력한 운동에는 판 수를 보내지 않아요.")
            if data.user_challenge_id is not None:
                await self._own_open_uc(user, data.user_challenge_id)
        return et

    async def _validate_timer(self, user: User, data: ActivityLogRequest, et: ExerciseType) -> None:
        """카메라 게임 판: 1분 채운 판만, minutes = rounds, 운동 허용 범위·안전 제한 밖이면 거절 (SR-020, SR-035)."""
        if not data.rounds or data.rounds < 1:
            raise validation_error("카메라 게임 기록에는 1분을 채운 판 수(1판 이상)가 필요해요.")
        if data.minutes != data.rounds:
            raise validation_error("카메라 게임 시간은 판 수 × 1분이에요.")
        code = rules.HOME_CODE_BY_EXERCISE_TYPE.get(et.id)
        if code is None:
            raise validation_error("카메라 게임은 집 운동 3종에서만 기록해요.")
        _, restriction, bp = await self.challenges.safety_inputs(user.id)
        lock = rules.physical_lock(code, True, restriction, bp)
        # 응급 의심을 알린 이번 판은 이미 한 운동이라 기록은 남긴다 (제한은 방금 걸림)
        if lock and not (data.has_emergency_symptom and lock.kind == rules.LOCK_KIND_BP):
            raise validation_error(lock.message)
        if data.user_challenge_id is not None:
            uc = await self._own_open_uc(user, data.user_challenge_id)
            if uc.challenge.code != code:
                raise validation_error("챌린지와 운동 종목이 맞지 않아요.")

    async def _create_exercise(self, user: User, data: ActivityLogRequest, today: date) -> ActivityLogResponse:
        et = await self._validate_exercise(user, data)
        before = await UserChallengeContext(user.id, today).load()
        rounds_before = before.today_rounds(data.log_date)
        home_before = self._home_minutes(before, data.log_date)
        log = await ExerciseLog.create(
            user_id=user.id,
            log_date=data.log_date,
            exercise_type_id=et.id,
            custom_name=data.custom_name,
            minutes=data.minutes,
            intensity=data.intensity,
            source=data.source,
            rounds=data.rounds if data.source == ExerciseLogSource.TIMER else None,
            sets=data.sets,
            reps=data.reps,
        )
        await log.fetch_related("exercise_type")
        resp = await self._exercise_response(user, log, today)
        if data.source == ExerciseLogSource.TIMER:
            ctx = await UserChallengeContext(user.id, today).load()
            cap = ctx.glass_cap_on(data.log_date)
            rounds_after = ctx.today_rounds(data.log_date)
            resp.marbles_earned = MarbleEarned(
                marble_type="GLASS",
                earned_count=min(rounds_after, cap) - min(rounds_before, cap),
                today_glass_count=min(rounds_after, cap),
                today_glass_limit=cap,
            )
            home_after = self._home_minutes(ctx, data.log_date)
            if home_before <= rules.HOME_DAILY_NOTICE_MINUTES < home_after:
                resp.coaching_notice = HOME_MANY_MINUTES_NOTICE
        if data.has_exercise_discomfort:
            resp.coaching_notice = DISCOMFORT_NOTICE
        return resp

    @staticmethod
    def _home_minutes(ctx: UserChallengeContext, d: date) -> int:
        return sum(e.minutes for e in ctx.exercise_logs if e.log_date == d and e.source == ExerciseLogSource.TIMER)

    async def _exercise_response(self, user: User, log: ExerciseLog, today: date) -> ActivityLogResponse:
        ctx = await UserChallengeContext(user.id, today).load()
        ws = rules.week_start_of(log.log_date)
        updated = []
        for uc in ctx.ucs:
            if uc.status == UserChallengeStatus.ENDED or uc.challenge.code not in rules.ACT_CODES:
                continue
            p = ctx.progress(uc, ws)
            updated.append(
                UpdatedChallenge(
                    user_challenge_id=uc.id,
                    code=uc.challenge.code,
                    actual_value=p.actual,
                    target_value=p.target,
                    achievement_rate=p.rate,
                    is_completed=p.rate is not None and p.rate >= 100,
                )
            )
        is_aerobic = log.exercise_type.exercise_class == ExerciseClass.AEROBIC
        return ActivityLogResponse(
            log_id=log.id,
            log_type=LOG_TYPE_EXERCISE,
            log_date=log.log_date,
            source=log.source,
            exercise_type_id=log.exercise_type_id,  # type: ignore[attr-defined]
            custom_name=log.custom_name,
            rounds=log.rounds,
            minutes=log.minutes,
            intensity=log.intensity,
            sets=log.sets,
            reps=log.reps,
            weekly_total_added_minutes=log.minutes if counts_for_act11(log) else 0,
            moderate_plus_aerobic_added_minutes=rules.moderate_plus_minutes(is_aerobic, log.intensity, log.minutes),
            updated_challenges=updated,
            created_at=log.created_at,
            updated_at=log.updated_at,
        )

    @staticmethod
    def _editable_fields(log: ExerciseLog, sent: dict) -> tuple[str, ...]:
        if "is_done" in sent:
            raise validation_error("운동 기록에는 금연 출석 값을 보내지 않아요.")
        if log.source == ExerciseLogSource.TIMER:
            # 카메라 게임 기록은 시간 고정, 체감 강도·횟수만 수정 (REQ-CHAL-005, #99)
            if ("minutes" in sent and sent["minutes"] != log.minutes) or (
                "rounds" in sent and sent["rounds"] != log.rounds
            ):
                raise validation_error("카메라 게임 기록은 시간과 판 수를 바꿀 수 없어요.")
            return ("intensity", "reps")
        if "rounds" in sent:
            raise validation_error("직접 입력한 운동에는 판 수가 없어요.")
        return ("minutes", "intensity", "sets", "reps", "custom_name")

    # ── 37 ──
    async def update(
        self, user: User, log_id: int, log_type: str, data: ActivityLogUpdateRequest
    ) -> ActivityLogResponse:
        await require_health_consent(user, allow_restricted=True)  # 정정 권리 (SR-037)
        today = today_kst()
        sent = data.model_dump(exclude_unset=True)
        if not sent:
            raise validation_error("바꿀 항목을 보내 주세요.")
        if log_type == LOG_TYPE_CHALLENGE:
            return await self._update_smoking(user, log_id, data, sent, today)
        log = await self.repo.get_exercise_log(user.id, log_id)
        if log is None:
            raise not_found()
        if not rules.is_editable_date(log.log_date, today):
            raise validation_error("기록은 오늘과 어제만 수정할 수 있어요.")
        if "custom_name" in sent:  # 목록 종목이면 None 이 되어 아래에서 무시된다
            await log.fetch_related("exercise_type")
            sent["custom_name"] = checked_custom_name(log.exercise_type, sent["custom_name"])
        changed = []
        for key in self._editable_fields(log, sent):
            if key in sent and sent[key] is not None and getattr(log, key) != sent[key]:
                setattr(log, key, sent[key])
                changed.append(key)
        if changed:
            await log.save(update_fields=[*changed, "updated_at"])
            await self.repo.add_change_log(
                user.id, "exercise_logs", log.id, RecordChangeType.UPDATE, changed, now_kst()
            )
        return await self._exercise_response(user, log, today)

    async def _update_smoking(
        self, user: User, log_id: int, data: ActivityLogUpdateRequest, sent: dict, today: date
    ) -> ActivityLogResponse:
        log = await self.repo.get_log_by_id_for_user(user.id, log_id)
        if log is None:
            raise not_found()
        uc = log.user_challenge
        if uc.challenge.code != rules.SMK_10:
            raise validation_error("식단 확인은 식사 확인 표에서 고쳐 주세요.")
        if set(sent) - {"is_done"} or data.is_done is None:
            raise validation_error("금연 출석은 「피우지 않았어요 / 피웠어요」만 고칠 수 있어요.")
        if not rules.is_editable_date(log.log_date, today):
            raise validation_error("기록은 오늘과 어제만 수정할 수 있어요.")
        before = await UserChallengeContext(user.id, today).load()
        amber_before = sum(v["amber"] for v in before.marbles_by_date().values())
        if log.is_done != data.is_done:
            log.is_done = data.is_done
            await log.save(update_fields=["is_done", "updated_at"])
            await self.repo.add_change_log(
                user.id, "challenge_logs", log.id, RecordChangeType.UPDATE, ["is_done"], now_kst()
            )
        return await self._smoking_response(user, uc, log, today, amber_before)

    # ── 37-1 ──
    async def delete(self, user: User, log_id: int, log_type: str) -> None:
        """본인 기록 삭제 권리 행사라 동의 확인을 하지 않는다 (SR-037). 그날 구슬도 다시 계산된다."""
        today = today_kst()
        if log_type == LOG_TYPE_CHALLENGE:
            clog = await self.repo.get_log_by_id_for_user(user.id, log_id)
            if clog is None:
                raise not_found()
            if clog.user_challenge.challenge.code != rules.SMK_10:
                raise validation_error("식단 확인은 식사 확인 표에서 고쳐 주세요.")
            if not rules.is_editable_date(clog.log_date, today):
                raise validation_error("기록은 오늘과 어제만 삭제할 수 있어요.")
            uc = clog.user_challenge
            await clog.delete()
            await self.repo.add_change_log(user.id, "challenge_logs", log_id, RecordChangeType.DELETE, None, now_kst())
            ctx = await UserChallengeContext(user.id, today).load()
            uc_ctx = next(u for u in ctx.ucs if u.id == uc.id)
            done = ctx.smoking_map(uc_ctx)
            streak, total = rules.smoking_streak(done, today)
            uc.streak_days, uc.total_days, uc.best_streak_days = streak, total, rules.best_smoking_streak(done)
            await uc.save(update_fields=["streak_days", "total_days", "best_streak_days", "updated_at"])
            return
        log = await self.repo.get_exercise_log(user.id, log_id)
        if log is None:
            raise not_found()
        if not rules.is_editable_date(log.log_date, today):
            raise validation_error("기록은 오늘과 어제만 삭제할 수 있어요.")
        await log.delete()
        await self.repo.add_change_log(user.id, "exercise_logs", log_id, RecordChangeType.DELETE, None, now_kst())
