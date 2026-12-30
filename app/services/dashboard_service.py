"""건강 추적 대시보드 통합 조회 (API 29, REQ-DASH-001~003·005, SR-012·028~029·040).

다른 도메인 모델은 읽기만 한다. 기록이 없는 지표는 0이 아니라 null·has_records=false로 내려준다(REQ-DASH-005).
예측 요약(latest_prediction)은 실측 추이·챌린지 달성률과 분리된 별도 블록이며 등급·점수로 바꾸지 않는다.
"""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from dateutil.relativedelta import relativedelta

from app.core import config
from app.models.challenges import ExerciseClass, ExerciseLog
from app.models.enums import Intensity
from app.models.health_logs import BloodPressureLog
from app.models.predictions import DeterminationStatus, ModelBranch, ModelDetermination
from app.models.users import Sex, User
from app.repositories.engagement_repository import EngagementReadRepository
from app.services.engagement_consent import ensure_health_access, to_kst, today_kst, validation_error, week_start_of

PERIODS: dict[str, relativedelta] = {
    "1m": relativedelta(months=1),
    "3m": relativedelta(months=3),
    "6m": relativedelta(months=6),
    "1y": relativedelta(years=1),
}
DEFAULT_PERIOD = "3m"

# 가정혈압 주간 평균 (챌린지 설계서 v0.3 8장, G9 표 5): 한 주(월~일)에 잰 날이 5일 이상일 때만,
# 그 주 첫 측정일 값은 빼고 나머지 날의 모든 측정값(같은 날 여러 번·다시 잰 값 포함) 평균.
# 프론트 logic/bpStats.ts weeklyHomeBp 와 같은 기준이다. 바꾸면 두 곳을 같이 고친다 (#275 후속).
BP_WEEKLY_MIN_DAYS = 5
BP_REFERENCE = {"systolic": 135, "diastolic": 85}  # 가정혈압 일반 기준선 (챌린지 설계서 8장) — 진단 아님
WAIST_REFERENCE_CM = {Sex.FEMALE: 85.0, Sex.MALE: 90.0}  # 국내 허리둘레 기준선 — 판정 표시 아님
MODERATE_PLUS_AEROBIC_REFERENCE_MIN = 150

PREDICTION_DISCLAIMERS = [
    "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
    "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
    "기준 LDL-C 검사일로부터 3년 이내 기준입니다(서비스 이용일부터가 아님).",
    "확률 값이 실제보다 높게 잡혀 있을 수 있어요.",
]
STAGE_UNCERTAINTY_NOTICE = "이 단계는 값이 크게 달라질 수 있어요"  # MSG-019
UNCERTAIN_STAGES = {"LATE_PERI", "POST"}
DASHBOARD_DISCLAIMER = (
    "실제 검사 수치, 건강지표 기록, 챌린지 달성률 및 연구용 모델 예측은 각각 별도의 참고 지표이며, "
    "생활습관 달성률 향상이나 지표 변화가 질환 예방·치료 효과를 보장하지 않습니다."
)


def _num(value: Decimal | float | int | None) -> float | None:
    return None if value is None else float(value)


class DashboardService:
    def __init__(self) -> None:
        self.repo = EngagementReadRepository()

    async def get_dashboard(self, user: User, period: str | None) -> dict[str, Any]:
        period = period or DEFAULT_PERIOD
        if period not in PERIODS:
            raise validation_error("period는 1m, 3m, 6m, 1y 중 하나여야 해요.")
        await ensure_health_access(user)

        today = today_kst()
        start = today - PERIODS[period]
        determination = await self.repo.latest_determination(user.id)
        return {
            "period": period,
            "current_determination": await self._determination_block(determination),
            "latest_prediction": await self._prediction_block(determination),
            "lipid_checkup_trends": await self._lipid_trends(user.id),
            "health_metric_trends": {
                "home_bp_weekly_avg": await self._bp_weekly(user.id, start, today),
                "waist_size_trends": await self._waist_trends(user, start, today),
                "weekly_exercise_minutes": await self._exercise_weekly(user.id, start, today),
            },
            "challenge_achievement_trends": await self._challenge_trends(user.id, start, today),
            "disclaimer": DASHBOARD_DISCLAIMER,
        }

    # ── 판정·예측 (REQ-DASH-003) ──

    async def _determination_block(self, det: ModelDetermination | None) -> dict[str, Any] | None:
        if det is None:
            return None
        return {
            "status": det.status,
            "branch": det.branch,
            "care_track": det.care_track,
            "applied_model": det.applied_model,
            "model_version": getattr(det, "model_version_id", None),
            "prediction_horizon_years": 3 if det.branch == ModelBranch.B else None,
            "provision_status": det.provision_status,
            "reason_codes": await self.repo.determination_reason_codes(det.id),
            "determined_at": det.determined_at,
        }

    async def _prediction_block(self, det: ModelDetermination | None) -> dict[str, Any] | None:
        """가장 최근 판정이 DONE·B일 때만 (A/C 전환·FAILED·동의 철회면 null, REQ-PRED-012)."""
        if det is None or det.status != DeterminationStatus.DONE or det.branch != ModelBranch.B:
            return None
        prediction = await self.repo.prediction_of(det.id)
        if prediction is None or prediction.probability is None:
            return None
        snapshot = prediction.input_snapshot or {}
        checkup_date = snapshot.get("checkup_date")
        if checkup_date is None and det.checkup_record is not None:
            checkup_date = det.checkup_record.checkup_date
        stage = snapshot.get("menopause_status") or snapshot.get("menopause_stage")
        return {
            "prediction_id": prediction.id,
            "model_version": getattr(prediction, "model_version_id", None),
            "checkup_date": checkup_date,
            "probability": float(prediction.probability),
            "stage_uncertainty_notice": STAGE_UNCERTAINTY_NOTICE if stage in UNCERTAIN_STAGES else None,
            "disclaimers": PREDICTION_DISCLAIMERS,
        }

    # ── 실측 LDL-C (REQ-DASH-001) ──

    async def _lipid_trends(self, user_id: int) -> dict[str, Any]:
        """LDL-C는 1년에 한 번 정도라 기간과 관계없이 전체 이력을 보여준다."""
        records = await self.repo.ldl_checkups(user_id)
        points = [{"checkup_date": r.checkup_date, "ldl_cholesterol": r.ldl_cholesterol} for r in records]
        latest = points[-1] if points else None
        change = None
        if len(records) >= 2 and records[-1].ldl_cholesterol is not None and records[-2].ldl_cholesterol is not None:
            change = records[-1].ldl_cholesterol - records[-2].ldl_cholesterol
        return {
            "has_records": bool(points),
            "unit": "mg/dL",
            "latest": latest,
            "latest_change_from_previous": change,  # 검사 1건이면 null (단일 관측으로 추이 계산 안 함)
            "points": points,
        }

    # ── 건강지표 ──

    async def _bp_weekly(self, user_id: int, start: date, today: date) -> dict[str, Any]:
        first_week = week_start_of(start)
        tz = config.TIMEZONE
        logs = await self.repo.bp_logs(
            user_id,
            datetime.combine(first_week, time.min, tzinfo=tz),
            datetime.combine(today + timedelta(days=1), time.min, tzinfo=tz),
        )
        by_week: dict[date, list[BloodPressureLog]] = defaultdict(list)
        for log in logs:
            by_week[week_start_of(to_kst(log.measured_at).date())].append(log)
        points = []
        for week, rows in sorted(by_week.items()):
            days = sorted({to_kst(r.measured_at).date() for r in rows})
            if len(days) < BP_WEEKLY_MIN_DAYS:
                continue  # 관측일 부족 주는 평균을 내지 않고 빈칸으로 둔다
            used = [r for r in rows if to_kst(r.measured_at).date() != days[0]]  # 그 주 첫 측정일은 뺀다
            points.append(
                {
                    "week_start": week,
                    "measured_days": len(days),
                    "avg_systolic": round(sum(r.pressure_systolic for r in used) / len(used), 1),
                    "avg_diastolic": round(sum(r.pressure_diastolic for r in used) / len(used), 1),
                    "first_day_excluded": True,
                }
            )
        return {
            "has_records": bool(logs),
            "min_measured_days": BP_WEEKLY_MIN_DAYS,
            "reference_line": BP_REFERENCE,
            "points": points,
        }

    async def _waist_trends(self, user: User, start: date, today: date) -> dict[str, Any]:
        logs = await self.repo.health_logs(user.id, start, today)
        points = [
            {"date": log.log_date, "waist_size": _num(log.waist_size), "weight": _num(log.weight)} for log in logs
        ]
        waist = [float(log.waist_size) for log in logs if log.waist_size is not None]
        change = round(waist[-1] - waist[0], 1) if len(waist) >= 2 else None
        return {
            "has_records": bool(points),
            "reference_line_cm": WAIST_REFERENCE_CM.get(user.sex),
            "waist_change_cm": change,  # 기간 첫 실측 대비 마지막 실측, 2건 미만이면 null
            "points": points,
        }

    async def _exercise_weekly(self, user_id: int, start: date, today: date) -> dict[str, Any]:
        logs = await self.repo.exercise_logs(user_id, week_start_of(start), today)
        by_week: dict[date, list[ExerciseLog]] = defaultdict(list)
        for log in logs:
            by_week[week_start_of(log.log_date)].append(log)
        points = [
            {
                "week_start": week,
                "total_minutes": sum(r.minutes for r in rows),
                "moderate_plus_aerobic_minutes": sum(
                    r.minutes
                    for r in rows
                    if r.exercise_type.exercise_class == ExerciseClass.AEROBIC
                    and r.intensity in (Intensity.MODERATE, Intensity.VIGOROUS)
                ),
            }
            for week, rows in sorted(by_week.items())
        ]
        return {
            "has_records": bool(points),
            "moderate_plus_aerobic_reference_minutes": MODERATE_PLUS_AEROBIC_REFERENCE_MIN,
            "points": points,
        }

    # ── 챌린지 달성률 (REQ-DASH-002·005) ──

    async def _challenge_trends(self, user_id: int, start: date, today: date) -> dict[str, Any]:
        rows = await self.repo.weekly_summaries(user_id, week_start_of(start), today)
        points = [
            # NO_RECORD 주는 overall_rate null 그대로 (0%로 채우지 않음)
            {"week_start": r.week_start, "overall_rate": r.overall_rate, "result": r.result}
            for r in rows
        ]
        return {"has_records": any(p["overall_rate"] is not None for p in points), "points": points}
