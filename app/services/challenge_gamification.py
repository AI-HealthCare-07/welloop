"""생활통지표·연속 주·구슬 주머니·단계 조정 제안 (API 35·43·43-1, REQ-GAME-001·002·004·005, 설계서 6.3~7장).

순위·포인트·금전 보상은 없다. 구슬은 돈·경품으로 바꿀 수 없는 비금전성 게임 재화다(12/8 팀 논의).
누적 획득 구슬은 실천 기록에서 계산하므로 기록을 지우지 않는 한 줄지 않는다(구슬치기·항아리 없음).
"""

from datetime import date, timedelta

from fastapi import status

from app.dtos.challenge import (
    GamificationSummaryResponse,
    MarbleByType,
    MarbleDay,
    MarblesResponse,
    ReportCard,
    StreakOut,
    SuggestionItem,
    SuggestionStatus,
    SuggestionType,
    TodayGlass,
    TransitionListResponse,
    TransitionRequest,
    TransitionResponse,
    WeekResultItem,
)
from app.models.challenges import GoalType, UserChallenge, UserChallengeStatus
from app.models.users import User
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
from app.services.challenge_service import ChallengeService

MARBLE_NOTICE = "모은 구슬은 실천을 기념하는 표시이며 금전이나 경품으로 교환되지 않습니다."
MAX_HISTORY_WEEKS = 104
MAX_MARBLE_RANGE_DAYS = 366

SUGGESTION_MESSAGE = {
    SuggestionType.LEVEL_UP: "2주 연속 목표를 채웠어요. 다음 주부터 한 단계 올려 볼까요?",
    SuggestionType.MAINTAIN: "습관이 됐어요. 유지 모드로 바꾸고 새 챌린지를 함께 해 볼까요?",
    SuggestionType.LEVEL_DOWN: "다음 주는 한 단계 가볍게 해 볼까요?",
    SuggestionType.SWITCH: "다른 챌린지를 먼저 해 보고, 이 챌린지는 잠시 쉬어 갈까요?",
}


class GamificationService:
    def __init__(self) -> None:
        self.repo = ChallengeRepository()

    # ── 43 ──
    async def summary(self, user: User) -> GamificationSummaryResponse:
        today = today_kst()
        now = now_kst()
        ctx = await UserChallengeContext(user.id, today).load()
        current_ws = rules.week_start_of(today)
        run = best = 0
        if ctx.ucs:
            # 기록한 날 = 챌린지 기록일 ∪ 운동 기록일 (알림 문구 fallback·리포트와 같은 기준)
            log_dates = {d for logs in ctx.logs.values() for d in logs} | {e.log_date for e in ctx.exercise_logs}
            first_ws = rules.week_start_of(min(uc.started_on for uc in ctx.ucs))
            first_ws = max(first_ws, current_ws - timedelta(days=7 * MAX_HISTORY_WEEKS))
            ws = first_ws
            while ws < current_ws:  # 끝난 주만 (연속 주는 미집계·60% 미만 주에서 멈춤, REQ-GAME-001)
                rate, result = ctx.overall(ws)
                run = run + 1 if rate is not None and rate >= rules.CONTINUOUS_WEEK_THRESHOLD else 0
                best = max(best, run)
                days = sum(1 for i in range(7) if ws + timedelta(days=i) in log_dates)
                await self.repo.upsert_weekly_summary(user.id, ws, rate, result, run, days, now)
                ws += timedelta(days=7)
        streak = await self.repo.get_or_create_streak(user.id)
        streak.current_weeks = run
        streak.best_weeks = max(streak.best_weeks, best)  # 최고 기록은 남긴다
        await streak.save()

        rate, result = ctx.overall(current_ws)
        total = sum(sum(v.values()) for v in ctx.marbles_by_date().values())
        return GamificationSummaryResponse(
            challenge_streak=StreakOut(
                current_weeks=streak.current_weeks,
                best_weeks=streak.best_weeks,
                current_days=streak.current_days,  # 연속 기록일은 P2 (REQ-GAME-001)
                best_days=streak.best_days,
            ),
            current_week_report_card=ReportCard(
                week_start=current_ws,
                overall_rate=rate,
                result=result,
                stamp_label=rules.STAMP_LABEL[result],
                message=rules.RESULT_MESSAGE[result],
                continuous_week_threshold=rules.CONTINUOUS_WEEK_THRESHOLD,
                is_threshold_met=rate is not None and rate >= rules.CONTINUOUS_WEEK_THRESHOLD,
            ),
            total_collected_marbles=total,
            earned_king_marbles=[],  # 왕구슬·배지는 P2
        )

    # ── 43-1 ──
    async def marbles(self, user: User, from_date: date | None, to_date: date | None) -> MarblesResponse:
        today = today_kst()
        end = to_date or today
        start = from_date or (end - timedelta(days=6))
        if start > end:
            raise validation_error("시작일이 종료일보다 늦어요.")
        if (end - start).days >= MAX_MARBLE_RANGE_DAYS:
            raise validation_error("한 번에 1년까지만 조회할 수 있어요.")
        ctx = await UserChallengeContext(user.id, today).load()
        by_date = ctx.marbles_by_date()
        glass = sum(v["glass"] for v in by_date.values())
        cider = sum(v["cider_green"] for v in by_date.values())
        amber = sum(v["amber"] for v in by_date.values())
        history = []
        d = end
        while d >= start:
            v = by_date.get(d, {"glass": 0, "cider_green": 0, "amber": 0})
            history.append(
                MarbleDay(
                    date=d,
                    total_count=v["glass"] + v["cider_green"] + v["amber"],
                    glass=v["glass"],
                    cider_green=v["cider_green"],
                    amber=v["amber"],
                )
            )
            d -= timedelta(days=1)
        today_v = by_date.get(today, {"glass": 0})
        return MarblesResponse(
            total_collected_marbles=glass + cider + amber,
            by_type=MarbleByType(glass=glass, cider_green=cider, amber=amber),
            today_glass_status=TodayGlass(
                date=today, earned_today=today_v["glass"], daily_limit=ctx.glass_cap_on(today)
            ),
            daily_history=history,
            notice=MARBLE_NOTICE,
        )

    # ── 35. 단계 조정 제안 (7장) ──
    @staticmethod
    def evaluated_week(today: date) -> date:
        """수정 기간이 끝난 화요일 0시 이후의 지난주 결과로 제안한다 (6.2 TBD-013 제안)."""
        current = rules.week_start_of(today)
        return current - timedelta(days=7 if today.weekday() >= 1 else 14)

    def _recent_weeks(
        self, ctx: UserChallengeContext, uc: UserChallenge, last_ws: date, n: int = 4
    ) -> list[WeekResultItem]:
        weeks: list[WeekResultItem] = []
        ws = last_ws
        first = rules.week_start_of(uc.started_on)
        while ws >= first and len(weeks) < n:
            p = ctx.progress(uc, ws)
            weeks.append(
                WeekResultItem(
                    week_start=ws,
                    level=p.level,
                    target_value=p.target,
                    actual_value=p.actual,
                    achievement_rate=p.rate,
                    result=p.result,
                    stamp_label=rules.STAMP_LABEL[p.result],
                    message=rules.RESULT_MESSAGE[p.result],
                )
            )
            ws -= timedelta(days=7)
        return weeks  # 최근 주가 앞

    @staticmethod
    def _suggest(uc: UserChallenge, weeks: list[WeekResultItem], max_level: int) -> tuple[SuggestionType, int] | None:
        if uc.status not in (UserChallengeStatus.ACTIVE, UserChallengeStatus.MAINTENANCE):
            return None  # 안전 제한·멈춘 챌린지에는 제안하지 않는다
        rates = [w.achievement_rate for w in weeks]
        level = uc.current_level

        def all_full(k: int) -> bool:
            return len(rates) >= k and all(r is not None and r >= 100 for r in rates[:k])

        def all_low(k: int) -> bool:  # 미집계 주는 40% 미만으로 보지 않는다
            return len(rates) >= k and all(r is not None and r < 40 for r in rates[:k])

        if level == 3 and all_full(4) and uc.status != UserChallengeStatus.MAINTENANCE:
            return SuggestionType.MAINTAIN, level
        if level < max_level and all_full(2):
            return SuggestionType.LEVEL_UP, level + 1
        if level == 1 and all_low(3):
            return SuggestionType.SWITCH, level
        if level > 1 and all_low(2):
            return SuggestionType.LEVEL_DOWN, level - 1
        return None

    async def _suggestions(self, user: User) -> tuple[UserChallengeContext, list[SuggestionItem]]:
        today = today_kst()
        ctx = await UserChallengeContext(user.id, today).load()
        q = await self.repo.latest_questionnaire(user.id)
        restriction = q.exercise_restriction if q else None
        last_ws = self.evaluated_week(today)
        items = []
        for uc in ctx.ucs:
            c = uc.challenge
            if uc.status == UserChallengeStatus.ENDED or c.goal_type == GoalType.STREAK:
                continue  # 금연은 단계 조정 없음
            weeks = self._recent_weeks(ctx, uc, last_ws)
            s = self._suggest(uc, weeks, rules.max_level_for(c.is_physical, restriction))
            items.append(
                SuggestionItem(
                    user_challenge_id=uc.id,
                    code=c.code,
                    title=c.title,
                    current_level=uc.current_level,
                    suggestion_type=s[0] if s else None,
                    suggested_level=s[1] if s else None,
                    message=SUGGESTION_MESSAGE[s[0]] if s else None,
                    recent_weeks=weeks,
                )
            )
        return ctx, items

    async def list_transitions(self, user: User) -> TransitionListResponse:
        today = today_kst()
        _, items = await self._suggestions(user)
        return TransitionListResponse(
            evaluated_week_start=self.evaluated_week(today),
            effective_from_monday=rules.week_start_of(today) + timedelta(days=7),
            items=items,
        )

    async def decide(self, user: User, data: TransitionRequest) -> TransitionResponse:
        """제안 수락은 사용자가 해야 바뀐다 (REQ-CHAL-002, IN-094). 새 단계는 다음 주 월요일부터."""
        await require_health_consent(user)
        today = today_kst()
        _, items = await self._suggestions(user)
        by_uc = {i.user_challenge_id: i for i in items}
        accepted = 0
        challenge_service = ChallengeService()
        for d in data.decisions:
            uc = await self.repo.get_user_challenge(user.id, d.user_challenge_id)
            if uc is None or uc.status == UserChallengeStatus.ENDED:
                raise not_found("진행 중인 챌린지를 찾을 수 없어요.")
            if d.status == SuggestionStatus.DECLINED:
                continue
            s = by_uc.get(uc.id)
            if s is None or s.suggestion_type is None:
                raise validation_error("지금 받을 수 있는 단계 조정 제안이 없어요.")
            if d.suggestion_type is not None and d.suggestion_type != s.suggestion_type:
                raise api_error(
                    status.HTTP_409_CONFLICT, "SUGGESTION_CHANGED", "제안 내용이 바뀌었어요. 다시 확인해 주세요."
                )
            if s.suggestion_type in (SuggestionType.LEVEL_UP, SuggestionType.LEVEL_DOWN):
                assert s.suggested_level is not None
                await challenge_service.change_level(user.id, uc, s.suggested_level, today)
            elif s.suggestion_type == SuggestionType.MAINTAIN:
                uc.status = UserChallengeStatus.MAINTENANCE
                await uc.save(update_fields=["status", "updated_at"])
            elif s.suggestion_type == SuggestionType.SWITCH:
                uc.status = UserChallengeStatus.PAUSED
                await uc.save(update_fields=["status", "updated_at"])
            accepted += 1
        return TransitionResponse(
            processed_count=len(data.decisions),
            accepted_count=accepted,
            effective_from_monday=rules.week_start_of(today) + timedelta(days=7),
        )
