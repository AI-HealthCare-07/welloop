"""챌린지 추천·배정·진행 현황·중단·식단 확인 (REQ-CHAL-001~010, 설계서 v0.3 4~6장)."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import status

from app.dtos.challenge import (
    ActiveItem,
    ActiveListResponse,
    AssignedItem,
    AssignRequest,
    AssignResponse,
    ChecklistCloseRequest,
    ChecklistItemOut,
    ChecklistItemsRequest,
    ChecklistResponse,
    ConfirmedMeal,
    ExcludedItem,
    MarbleEarned,
    ModifyAction,
    ModifyRequest,
    ModifyResponse,
    RecommendationResponse,
    RecommendedItem,
    SmokingDay,
)
from app.models.assessments import ExerciseRestriction, Questionnaire, SmokingStatus
from app.models.challenges import (
    Challenge,
    ChallengeEndReason,
    ChallengeLog,
    ChecklistResult,
    GoalType,
    MealLog,
    UserChallenge,
    UserChallengeStatus,
)
from app.models.enums import YesNoUnknown
from app.models.health_logs import AlertType, SafetyAlert
from app.models.users import Sex, User
from app.repositories.challenge_repository import ChallengeRepository
from app.services import challenge_rules as rules
from app.services.challenge_consent import (
    api_error,
    not_found,
    now_kst,
    require_health_consent,
    today_kst,
    validation_error,
)
from app.services.challenge_progress import UserChallengeContext

try:  # 혈압 안전 제한은 건강 기록 도메인이 계산한다 (SR-035)
    from app.services.bp_safety import get_bp_hold
except ImportError:  # pragma: no cover - 모듈이 아직 없을 때만

    async def get_bp_hold(user_id: int) -> dict:  # type: ignore[misc]
        return {"held": False, "reason": None, "since": None}


SMK_START_MAX_FUTURE_DAYS = 30

# 그만두기·쉬기·바꾸기는 미달성으로 치지 않는다 (REQ-CHAL-008, SR-034)
MODIFY_NOTICE = {
    ModifyAction.STOP: "챌린지를 그만뒀어요. 미달성으로 치지 않고, 지금까지의 기록과 구슬은 그대로 남아요.",
    ModifyAction.PAUSE: "잠시 쉬어 가요. 미달성으로 치지 않아요.",
    ModifyAction.CHANGE_LEVEL: "새 단계는 다음 주 월요일부터 적용돼요.",
    ModifyAction.REPLACE: "챌린지를 바꿨어요. 이전 챌린지는 미달성으로 치지 않아요.",
}


async def current_safety_hold(user_id: int) -> dict:
    """혈압 안전 제한(bp_safety.get_bp_hold) + 풀리지 않은 챌린지 제한 안전 알림(응급 의심 등).

    응급 의심은 의료진 재개 확인(cleared_at)으로만 풀린다 (설계서 4.3 제안 4, SR-035).
    """
    bp = await get_bp_hold(user_id)
    if bp.get("held"):
        return bp
    alert = (
        await SafetyAlert.filter(user_id=user_id, restricts_challenge=True, cleared_at__isnull=True)
        .order_by("-created_at", "-id")
        .first()
    )
    if alert:
        reason = "EMERGENCY" if alert.alert_type == AlertType.EMERGENCY_119 else "HIGH"
        return {"held": True, "reason": reason, "since": alert.created_at}
    return bp


def _evidence(challenge: Challenge) -> list[str]:
    return [g.strip() for g in (challenge.clinical_guideline_ref or "").split(",") if g.strip()]


def _unit(challenge: Challenge) -> str | None:
    if challenge.level_targets and isinstance(challenge.level_targets.get("unit"), str):
        return str(challenge.level_targets["unit"])
    return "일" if challenge.goal_type == GoalType.STREAK else None


def _assigned(uc: UserChallenge, adjusted: float | None) -> AssignedItem:
    c = uc.challenge
    return AssignedItem(
        user_challenge_id=uc.id,
        challenge_id=c.id,
        code=c.code,
        title=c.title,
        challenge_cycle=c.challenge_cycle,
        goal_type=c.goal_type,
        started_on=uc.started_on,
        status=uc.status,
        current_level=uc.current_level,
        adjusted_target_value=adjusted,
        quit_intention=uc.quit_intention,
    )


class ChallengeService:
    def __init__(self) -> None:
        self.repo = ChallengeRepository()

    # ── 공통: 안전 상태 ──
    async def safety_inputs(self, user_id: int) -> tuple[Questionnaire | None, ExerciseRestriction | None, dict]:
        q = await self.repo.latest_questionnaire(user_id)
        restriction = q.exercise_restriction if q else None
        return q, restriction, await current_safety_hold(user_id)

    async def sync_safety_states(self, user: User) -> None:
        """안전 조건이 바뀐 진행 중 신체활동 챌린지를 그날 바로 멈춘다 (설계서 4.3 제안 3·4, REQ-CHAL-008).

        - 운동 허용 범위 밖이 되면 PAUSED (풀려도 자동으로 다시 켜지 않음).
        - 이상 혈압·응급 의심이면 SAFETY_HOLD, 제한이 풀리면 다시 ACTIVE.
        멈춘 기간은 미달성으로 치지 않는다(날 비율로 목표를 줄여 계산).
        """
        _, restriction, bp = await self.safety_inputs(user.id)
        for uc in await self.repo.list_user_challenges(user.id, open_only=True):
            c = uc.challenge
            if not c.is_physical:
                continue
            lock = rules.physical_lock(c.code, True, restriction, bp)
            if uc.status in (UserChallengeStatus.ACTIVE, UserChallengeStatus.MAINTENANCE):
                if lock and lock.kind == rules.LOCK_KIND_RESTRICTION:
                    uc.status = UserChallengeStatus.PAUSED
                    await uc.save(update_fields=["status", "updated_at"])
                elif lock and lock.kind == rules.LOCK_KIND_BP:
                    uc.status = UserChallengeStatus.SAFETY_HOLD
                    await uc.save(update_fields=["status", "updated_at"])
            elif uc.status == UserChallengeStatus.SAFETY_HOLD and (
                lock is None or lock.kind == rules.LOCK_KIND_RESTRICTION
            ):
                uc.status = UserChallengeStatus.ACTIVE if lock is None else UserChallengeStatus.PAUSED
                await uc.save(update_fields=["status", "updated_at"])

    # ── 32. 추천 ──
    async def recommendations(self, user: User) -> RecommendationResponse:
        await require_health_consent(user)
        q, restriction, bp = await self.safety_inputs(user.id)
        if q is None:
            raise not_found("완료된 초기 건강 평가가 없어요. 건강 평가를 먼저 마쳐 주세요.")
        r = restriction or ExerciseRestriction.UNKNOWN
        suggested_act = rules.SUGGESTED_ACT_BY_RESTRICTION.get(r, ())
        is_smoker = q.smoking_status == SmokingStatus.CURRENT
        central_obesity = await self._central_obesity(user, q)

        recommended: list[tuple[int, RecommendedItem]] = []
        excluded: list[ExcludedItem] = []
        for idx, c in enumerate(await self.repo.list_active_challenges()):
            if c.code == rules.SMK_10 and not is_smoker:
                continue  # 흡연자에게만 보인다 (설계서 4.1 ②)
            lock = rules.physical_lock(c.code, c.is_physical, r, bp)
            evidence = _evidence(c)
            if lock:
                excluded.append(
                    ExcludedItem(
                        challenge_id=c.id,
                        code=c.code,
                        category=c.category,
                        title=c.title,
                        is_physical=c.is_physical,
                        lock_kind=lock.kind,
                        excluded_reason_code=lock.reason_code,
                        excluded_message=lock.message,
                        guide_anchor_key=c.code,
                        evidence_refs=evidence,
                    )
                )
                continue
            is_recommended = c.code in (rules.DIT_10, rules.SMK_10) or c.code in suggested_act
            notice = None
            if c.code == rules.DIT_10 and q.diet_restriction in (YesNoUnknown.YES, YesNoUnknown.UNKNOWN):
                notice = rules.DIET_RESTRICTION_NOTICE
            item = RecommendedItem(
                challenge_id=c.id,
                code=c.code,
                category=c.category,
                title=c.title,
                description=c.description,
                challenge_cycle=c.challenge_cycle,
                goal_type=c.goal_type,
                intensity=c.intensity,
                recommended_level=1,
                target_value=rules.level_target(c.level_targets, 1),
                target_unit=_unit(c),
                is_recommended=is_recommended,
                is_preselected=c.code == rules.DIT_10,
                is_physical=c.is_physical,
                verify_method=c.verify_method,
                guide_anchor_key=c.code,
                evidence_refs=evidence,
                priority_reason=rules.REASON_BY_CODE.get(c.code),
                notice=notice,
            )
            # 정렬: ① DIT-10 ② SMK-10 ③ 집 운동 (복부비만·BMI 25 이상이면 ACT-11 먼저) (설계서 4.1 ③)
            if c.code == rules.DIT_10:
                rank = 0
            elif c.code == rules.SMK_10:
                rank = 1
            elif c.code == rules.ACT_11 and central_obesity:
                rank = 2
            else:
                rank = 10 + (0 if is_recommended else 50) + idx
            recommended.append((rank, item))
        recommended.sort(key=lambda x: x[0])
        return RecommendationResponse(recommended_items=[i for _, i in recommended], excluded_items=excluded)

    async def _central_obesity(self, user: User, q: Questionnaire) -> bool:
        """실측 허리둘레 여성 85cm·남성 90cm 이상, 또는 BMI 25 이상 (SR-021, DR-023). 순서에만 쓴다."""
        waist = await self.repo.latest_waist(user.id)
        cut = Decimal(85) if user.sex == Sex.FEMALE else Decimal(90)
        if waist is not None and waist >= cut:
            return True
        if q.height and q.weight and q.height > 0:
            bmi = float(q.weight) / (float(q.height) / 100) ** 2
            return bmi >= 25
        return False

    # ── 33. 배정 ──
    async def assign(self, user: User, data: AssignRequest) -> AssignResponse:
        await require_health_consent(user)
        today = today_kst()
        _, restriction, bp = await self.safety_inputs(user.id)
        seen: set[int] = set()
        plans: list[tuple[Challenge, int, YesNoUnknown | None, date]] = []
        for sel in data.selections:
            if sel.challenge_id in seen:
                raise validation_error("같은 챌린지를 두 번 고를 수 없어요.")
            seen.add(sel.challenge_id)
            c = await self.repo.get_challenge(sel.challenge_id)
            if c is None or not c.is_active:
                raise not_found("챌린지를 찾을 수 없어요.")
            plans.append(
                self._validate_selection(c, sel.level, sel.quit_intention, sel.started_on, restriction, bp, today)
            )
        for c, *_ in plans:
            if await self.repo.has_open_challenge(user.id, c.id):
                raise api_error(status.HTTP_409_CONFLICT, "ALREADY_ACTIVE", f"이미 진행 중인 챌린지예요: {c.title}")

        items = []
        for c, level, quit_intention, started_on in plans:
            uc = await self.repo.create_user_challenge(
                user_id=user.id,
                challenge_id=c.id,
                current_level=level,
                status=UserChallengeStatus.ACTIVE,
                started_on=started_on,
                quit_intention=quit_intention,
            )
            items.append(_assigned(uc, self._adjusted_for(uc, today)))
        return AssignResponse(assigned_items=items)

    def _validate_selection(
        self,
        c: Challenge,
        level: int,
        quit_intention: YesNoUnknown | None,
        started_on: date | None,
        restriction: ExerciseRestriction | None,
        bp: dict,
        today: date,
    ) -> tuple[Challenge, int, YesNoUnknown | None, date]:
        if c.code == rules.SMK_10:
            if quit_intention is None:
                raise validation_error("금연 출석부를 시작하려면 금연 의향을 골라 주세요.")
            start = started_on or today
            if start < today - timedelta(days=1) or start > today + timedelta(days=SMK_START_MAX_FUTURE_DAYS):
                raise validation_error("금연 시작일은 어제부터 30일 뒤까지 고를 수 있어요.")
            return c, 1, quit_intention, start  # 단계 없음, 저장값 1
        if quit_intention is not None or started_on is not None:
            raise validation_error("금연 의향과 시작일은 금연 출석부에서만 받아요.")
        lock = rules.physical_lock(c.code, c.is_physical, restriction, bp)
        if lock:
            raise api_error(status.HTTP_400_BAD_REQUEST, "SAFETY_EXCLUDED", lock.message)
        if level > rules.max_level_for(c.is_physical, restriction):
            raise validation_error("운동 제한이 있으면 집 운동은 2단계까지 고를 수 있어요.")
        return c, level, None, today

    @staticmethod
    def _adjusted_for(uc: UserChallenge, today: date) -> float | None:
        c = uc.challenge
        ws = rules.week_start_of(max(today, uc.started_on))
        base = rules.level_target(c.level_targets, uc.current_level)
        return rules.adjusted_target(base, c.goal_type, ws, uc.started_on, ws + timedelta(days=6))

    # ── 34. 진행 현황 ──
    async def active_list(self, user: User, reference: date | None) -> ActiveListResponse:
        today = today_kst()
        ref = reference or today
        if ref > today:
            raise validation_error("미래 날짜는 조회할 수 없어요.")
        await self.sync_safety_states(user)
        _, restriction, bp = await self.safety_inputs(user.id)
        ctx = await UserChallengeContext(user.id, today).load()
        ws = rules.week_start_of(ref)
        items: list[ActiveItem] = []
        for uc in ctx.ucs:
            if uc.status == UserChallengeStatus.ENDED:
                continue
            items.append(self._active_item(ctx, uc, ws, ref, restriction, bp))
        overall_rate, overall_result = ctx.overall(ws, ref)
        return ActiveListResponse(
            reference_date=ref,
            week_start=ws,
            overall_weekly_rate=overall_rate,
            overall_weekly_result=overall_result,
            items=items,
        )

    def _active_item(
        self,
        ctx: UserChallengeContext,
        uc: UserChallenge,
        ws: date,
        ref: date,
        restriction: ExerciseRestriction | None,
        bp: dict,
    ) -> ActiveItem:
        c = uc.challenge
        p = ctx.progress(uc, ws, ref)
        notice = None
        lock_code = None
        if uc.status in (UserChallengeStatus.PAUSED, UserChallengeStatus.SAFETY_HOLD):
            lock = rules.physical_lock(c.code, c.is_physical, restriction, bp)
            notice = lock.message + " 미달성으로 치지 않아요." if lock else rules.PAUSED_NOTICE
            lock_code = lock.reason_code if lock else None
        item = ActiveItem(
            user_challenge_id=uc.id,
            challenge_id=c.id,
            code=c.code,
            category=c.category,
            title=c.title,
            challenge_cycle=c.challenge_cycle,
            goal_type=c.goal_type,
            status=uc.status,
            current_level=uc.current_level,
            week_level=p.level,
            target_value=p.target,
            actual_value=p.actual,
            unit=_unit(c),
            achievement_rate=p.rate,
            weekly_result=p.result,
            is_physical=c.is_physical,
            verify_method=c.verify_method,
            included_in_overall_avg=p.rate is not None,
            status_notice=notice,
            lock_reason_code=lock_code,
            **p.extra,
        )
        if c.code == rules.SMK_10:
            done = ctx.smoking_map(uc)
            streak, total = rules.smoking_streak(done, ref)
            item.quit_intention = uc.quit_intention
            item.streak_days = streak
            item.total_days = total
            item.best_streak_days = rules.best_smoking_streak(done)
            item.today_is_done = done.get(ref)
            item.started_on = uc.started_on
            item.recent_days = [
                SmokingDay(log_date=d, is_done=v)
                for d, v in sorted(done.items())
                if ref - timedelta(days=6) <= d <= ref
            ]
            item.show_quit_support = rules.show_quit_support(done, ref)
        return item

    # ── 34-1. 중단·멈춤·다시 시작·단계 변경·교체 ──
    async def modify(self, user: User, user_challenge_id: int, data: ModifyRequest) -> ModifyResponse:
        await require_health_consent(user)
        uc = await self.repo.get_user_challenge(user.id, user_challenge_id)
        if uc is None or uc.status == UserChallengeStatus.ENDED:
            raise not_found("진행 중인 챌린지를 찾을 수 없어요.")
        today = today_kst()
        _, restriction, bp = await self.safety_inputs(user.id)
        c = uc.challenge
        effective_from: date | None = None
        new_item: AssignedItem | None = None

        if data.action == ModifyAction.STOP:
            await self._end(uc, today)
        elif data.action == ModifyAction.PAUSE:
            await self._set_status(uc, UserChallengeStatus.PAUSED)
        elif data.action == ModifyAction.RESUME:
            if uc.status not in (UserChallengeStatus.PAUSED, UserChallengeStatus.MAINTENANCE):
                raise validation_error("멈춘 챌린지만 다시 시작할 수 있어요.")
            lock = rules.physical_lock(c.code, c.is_physical, restriction, bp)
            if lock:
                raise api_error(status.HTTP_400_BAD_REQUEST, "SAFETY_EXCLUDED", lock.message)
            await self._set_status(uc, UserChallengeStatus.ACTIVE)
        elif data.action == ModifyAction.CHANGE_LEVEL:
            effective_from = await self._change_level_action(user, uc, data.new_level, restriction, today)
        elif data.action == ModifyAction.REPLACE:
            new_item = await self._replace(user, uc, data, restriction, bp, today)

        await uc.refresh_from_db()
        notice = MODIFY_NOTICE.get(data.action)
        return ModifyResponse(
            previous_user_challenge_id=uc.id,
            status=uc.status,
            end_reason=uc.end_reason,
            current_level=uc.current_level,
            effective_from=effective_from,
            notice=notice,
            new_assigned_item=new_item,
            updated_at=uc.updated_at,
        )

    @staticmethod
    async def _set_status(uc: UserChallenge, new_status: UserChallengeStatus) -> None:
        uc.status = new_status
        await uc.save(update_fields=["status", "updated_at"])

    async def _change_level_action(
        self,
        user: User,
        uc: UserChallenge,
        new_level: int | None,
        restriction: ExerciseRestriction | None,
        today: date,
    ) -> date:
        c = uc.challenge
        if c.goal_type == GoalType.STREAK:
            raise validation_error("금연 출석부는 단계가 없어요.")
        if new_level is None:
            raise validation_error("바꿀 단계를 골라 주세요.")
        if new_level > rules.max_level_for(c.is_physical, restriction):
            raise validation_error("운동 제한이 있으면 집 운동은 2단계까지 고를 수 있어요.")
        return await self.change_level(user.id, uc, new_level, today)

    async def _replace(
        self,
        user: User,
        uc: UserChallenge,
        data: ModifyRequest,
        restriction: ExerciseRestriction | None,
        bp: dict,
        today: date,
    ) -> AssignedItem:
        """다른 챌린지로 바꾸기 = 기존 종료 + 새 챌린지 시작 (설계서 6.2)."""
        if data.new_challenge_id is None or data.new_challenge_id == uc.challenge.id:
            raise validation_error("바꿀 챌린지를 골라 주세요.")
        new_c = await self.repo.get_challenge(data.new_challenge_id)
        if new_c is None or not new_c.is_active:
            raise not_found("챌린지를 찾을 수 없어요.")
        if await self.repo.has_open_challenge(user.id, new_c.id):
            raise api_error(status.HTTP_409_CONFLICT, "ALREADY_ACTIVE", f"이미 진행 중인 챌린지예요: {new_c.title}")
        _, level, quit_intention, started_on = self._validate_selection(
            new_c, data.new_level or 1, data.quit_intention, None, restriction, bp, today
        )
        await self._end(uc, today)
        new_uc = await self.repo.create_user_challenge(
            user_id=user.id,
            challenge_id=new_c.id,
            current_level=level,
            status=UserChallengeStatus.ACTIVE,
            started_on=started_on,
            quit_intention=quit_intention,
        )
        return _assigned(new_uc, self._adjusted_for(new_uc, today))

    @staticmethod
    async def _end(uc: UserChallenge, today: date) -> None:
        uc.status = UserChallengeStatus.ENDED
        uc.end_reason = ChallengeEndReason.USER_STOPPED
        uc.ended_on = today
        await uc.save(update_fields=["status", "end_reason", "ended_on", "updated_at"])

    async def change_level(self, user_id: int, uc: UserChallenge, new_level: int, today: date) -> date:
        """단계 변경은 다음 주 월요일부터 — 이번 주까지의 주간 결과 행에 지금 단계를 남긴 뒤 바꾼다 (설계서 6.2·7장)."""
        ctx = await UserChallengeContext(user_id, today).load()
        target_uc = next(u for u in ctx.ucs if u.id == uc.id)
        await ctx.snapshot_weeks(target_uc, rules.week_start_of(today), now_kst())
        uc.current_level = new_level
        await uc.save(update_fields=["current_level", "updated_at"])
        return rules.week_start_of(today) + timedelta(days=7)

    # ── 36-1~36-3. 식단 확인 (DIT-10) ──
    async def _diet_uc(self, user: User, user_challenge_id: int, allow_ended: bool = False) -> UserChallenge:
        uc = await self.repo.get_user_challenge(user.id, user_challenge_id)
        if uc is None or uc.challenge.code != rules.DIT_10:
            raise not_found("식단 챌린지를 찾을 수 없어요.")
        if not allow_ended and uc.status == UserChallengeStatus.ENDED:
            raise not_found("진행 중인 식단 챌린지를 찾을 수 없어요.")
        return uc

    @staticmethod
    def _check_diet_date(uc: UserChallenge, log_date: date) -> None:
        if not rules.is_editable_date(log_date, today_kst()):
            raise validation_error("기록은 오늘과 어제만 입력·수정할 수 있어요.")
        if log_date < uc.started_on:
            raise validation_error("챌린지를 시작하기 전 날짜는 기록할 수 없어요.")

    @staticmethod
    def _validate_codes(codes: list[str]) -> set[str]:
        bad = [c for c in codes if c not in rules.DIET_ITEM_CODES]
        if bad:
            raise validation_error(f"알 수 없는 확인 항목이에요: {', '.join(bad)}")
        return set(codes)

    async def save_checklist_items(
        self, user: User, user_challenge_id: int, data: ChecklistItemsRequest
    ) -> ChecklistResponse:
        """체크 상태 임시 저장. 제안(was_suggested)만으로 달성을 확정하지 않는다 (REQ-FOOD-003)."""
        await require_health_consent(user)
        uc = await self._diet_uc(user, user_challenge_id)
        self._check_diet_date(uc, data.log_date)
        kept = self._validate_codes(data.kept_item_codes)
        suggested = self._validate_codes(data.suggested_item_codes)
        log = await self.repo.get_or_create_log(uc.id, data.log_date)
        if log.checklist_closed_at:
            # 확인을 마친 날도 수정 기간 안에는 고칠 수 있다. 체크하지 않은 항목은 "못 지켰어요"
            results = {
                code: ChecklistResult.KEPT if code in kept else ChecklistResult.NOT_KEPT
                for code in rules.DIET_ITEM_CODES
            }
        else:
            results = {code: ChecklistResult.KEPT for code in rules.DIET_ITEM_CODES if code in kept}
        await self.repo.replace_items(log, results, suggested)
        return await self._checklist_response(user, uc, log)

    async def close_checklist(
        self, user: User, user_challenge_id: int, data: ChecklistCloseRequest
    ) -> ChecklistResponse:
        """「오늘 확인 마치기」 — 미체크 항목은 NOT_KEPT, 지킨 수와 관계없이 사이다 구슬 1개 (설계서 5.1·6.6)."""
        await require_health_consent(user)
        uc = await self._diet_uc(user, user_challenge_id)
        self._check_diet_date(uc, data.log_date)
        log = await self.repo.get_or_create_log(uc.id, data.log_date)
        items = {i.item_code: i for i in await self.repo.items_of(log)}
        newly_closed = log.checklist_closed_at is None
        results = {
            code: (
                ChecklistResult.KEPT
                if code in items and items[code].result == ChecklistResult.KEPT
                else ChecklistResult.NOT_KEPT
            )
            for code in rules.DIET_ITEM_CODES
        }
        suggested = {code for code, i in items.items() if i.was_suggested}
        await self.repo.replace_items(log, results, suggested)
        if newly_closed:
            log.checklist_closed_at = now_kst()
            await log.save(update_fields=["checklist_closed_at", "updated_at"])
        resp = await self._checklist_response(user, uc, log)
        resp.marble_earned = MarbleEarned(marble_type="CIDER_GREEN", earned_count=1 if newly_closed else 0)
        return resp

    async def get_checklist(self, user: User, user_challenge_id: int, log_date: date) -> ChecklistResponse:
        uc = await self._diet_uc(user, user_challenge_id, allow_ended=True)
        log = await self.repo.get_log(uc.id, log_date)
        resp = await self._checklist_response(user, uc, log, log_date)
        meals = await MealLog.filter(user_id=user.id, meal_date=log_date).prefetch_related("items").order_by("eaten_at")
        grouped: dict[str, list[str]] = {}
        for m in meals:
            grouped.setdefault(m.meal_type.value, []).extend(i.food_name for i in m.items)  # type: ignore[attr-defined]
        resp.confirmed_meals = [ConfirmedMeal(meal_type=k, food_names=v) for k, v in grouped.items()]
        return resp

    async def _checklist_response(
        self, user: User, uc: UserChallenge, log: ChallengeLog | None, log_date: date | None = None
    ) -> ChecklistResponse:
        items = await self.repo.items_of(log) if log else []
        closed = bool(log and log.checklist_closed_at)
        kept = {i.item_code for i in items if i.result == ChecklistResult.KEPT}
        d = log.log_date if log else log_date
        assert d is not None
        ctx = await UserChallengeContext(user.id, today_kst()).load()
        target_uc = next(u for u in ctx.ucs if u.id == uc.id)
        p = ctx.progress(
            target_uc, rules.week_start_of(d), max(d, min(today_kst(), rules.week_start_of(d) + timedelta(days=6)))
        )
        return ChecklistResponse(
            user_challenge_id=uc.id,
            log_date=d,
            is_closed=closed,
            checklist_closed_at=log.checklist_closed_at if log else None,
            kept_count=sum(1 for c in rules.DIET_DAILY_ITEM_CODES if c in kept) if closed else None,
            daily_achievement_rate=int(rules.diet_day_rate(kept) * 100) if closed else None,
            weekly_fish_count=p.extra.get("weekly_fish_count", 0),
            items=[
                ChecklistItemOut(item_code=i.item_code, result=i.result, was_suggested=i.was_suggested) for i in items
            ],
        )
