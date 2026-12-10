"""의료진 상담용 건강관리 리포트 (API 48~51, REQ-RPT-001·002, REQ-PRED-013, SR-015·037).

health_reports에는 기간·섹션 조건만 저장하고, 요약은 조회할 때마다 최신 원본 기록으로 다시 계산한다.
AI 예측 확률·등급·SHAP, TC·HDL·TG 원시 수치, 약물명은 넣지 않는다. 기록 없는 항목은 0·정상이 아니라 null(미입력).
"""

from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import status

from app.core import config
from app.dtos.engagement import (
    ReportCreateRequest,
    ReportDetailResponse,
    ReportListItem,
    ReportListResponse,
)
from app.models.challenges import ExerciseClass
from app.models.enums import Intensity
from app.models.reports import HealthReport, ReportSection
from app.models.users import User
from app.repositories.engagement_repository import EngagementReadRepository, ReportRepository
from app.services.engagement_consent import (
    EngagementError,
    ensure_health_access,
    not_found,
    now_kst,
    to_kst,
    today_kst,
    validation_error,
    week_start_of,
)

ALL_SECTIONS: list[ReportSection] = list(ReportSection)
UNRECORDED_LABEL = "미입력"
REPORT_DISCLAIMER = (
    "본 리포트는 사용자가 입력한 건강정보 및 생활습관 기록을 기반으로 생성된 의료진 상담용 참고 자료이며, "
    "공식 진료기록이나 의학적 진단 결과가 아닙니다. 기록되지 않은 항목은 '미입력'으로 표시되며 "
    "정상 또는 0을 의미하지 않고, 전체 건강상태를 나타내지 않습니다. PDF로 저장·공유할 때는 민감정보에 주의해 주세요."
)


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


class ReportService:
    def __init__(self) -> None:
        self.repo = ReportRepository()
        self.read_repo = EngagementReadRepository()

    # ── 생성·조회·삭제 ──

    async def create_report(self, user: User, data: ReportCreateRequest) -> ReportDetailResponse:
        await ensure_health_access(user)
        if data.period_start > data.period_end:
            raise validation_error("시작일이 종료일보다 늦어요.")
        if data.period_end > today_kst():
            raise validation_error("종료일은 오늘 이후로 정할 수 없어요.")
        sections = self._normalize_sections(data.include_sections)

        summary, recorded = await self._compute(user.id, data.period_start, data.period_end, sections)
        # 선택 기간에 건강관리 기록이 0건이면 만들지 않는다 (REQ-RPT-002). 복약 상태는 기간 기록이 아니라 제외.
        if not [s for s in recorded if s != ReportSection.MEDICATIONS]:
            raise validation_error("선택한 기간에 요약할 기록이 없어요. 기간을 바꾸거나 기록을 먼저 남겨 주세요.")

        report = await self.repo.create(user.id, data.period_start, data.period_end, [s.value for s in sections])
        return self._detail(report, sections, summary, recorded)

    async def list_reports(self, user: User, page: int, size: int) -> ReportListResponse:
        # 동의 철회·제한 계정도 본인 열람 권리로 조회 가능 (SR-037)
        total, rows = await self.repo.list_own(user.id, (page - 1) * size, size)
        items = [
            ReportListItem(
                report_id=r.id,
                period_start=r.period_start,
                period_end=r.period_end,
                include_sections=self._normalize_sections(r.include_sections),
                created_at=r.created_at,
            )
            for r in rows
        ]
        return ReportListResponse(items=items, total=total, page=page, size=size)

    async def get_report(self, user: User, report_id: int) -> ReportDetailResponse:
        report = await self._get_own(user, report_id)
        await ensure_health_access(user, allow_restricted=True)  # 본인 열람 권리 (SR-037)
        sections = self._normalize_sections(report.include_sections)
        summary, recorded = await self._compute(user.id, report.period_start, report.period_end, sections)
        return self._detail(report, sections, summary, recorded)

    async def delete_report(self, user: User, report_id: int) -> None:
        report = await self._get_own(user, report_id)
        await self.repo.delete(report)

    async def pdf_not_ready(self, user: User, report_id: int) -> EngagementError:
        """PDF(P2, REQ-RPT-003)는 아직 렌더링하지 않는다 — 소유 확인(404) 후 501 응답용 오류를 돌려준다."""
        await self._get_own(user, report_id)
        return EngagementError(
            status.HTTP_501_NOT_IMPLEMENTED,
            "NOT_IMPLEMENTED",
            "리포트 PDF 다운로드는 준비 중이에요. 화면의 리포트를 이용해 주세요.",
        )

    async def _get_own(self, user: User, report_id: int) -> HealthReport:
        report = await self.repo.get_own(user.id, report_id)
        if report is None:
            raise not_found("리포트를 찾을 수 없어요.")
        return report

    @staticmethod
    def _normalize_sections(raw: list[Any] | None) -> list[ReportSection]:
        if not raw:
            return list(ALL_SECTIONS)
        result: list[ReportSection] = []
        for value in raw:
            section = ReportSection(value)
            if section not in result:
                result.append(section)
        return result

    @staticmethod
    def _detail(
        report: HealthReport,
        sections: list[ReportSection],
        summary: dict[str, Any],
        recorded: list[ReportSection],
    ) -> ReportDetailResponse:
        unrecorded = [s for s in sections if s not in recorded]
        return ReportDetailResponse(
            report_id=report.id,
            period_start=report.period_start,
            period_end=report.period_end,
            include_sections=sections,
            is_partial_report=bool(unrecorded),
            recorded_sections=recorded,
            unrecorded_sections=unrecorded,
            unrecorded_label=UNRECORDED_LABEL,
            summary=summary,
            computed_at=now_kst(),
            disclaimer=REPORT_DISCLAIMER,
            created_at=report.created_at,
        )

    # ── 실시간 집계 ──

    async def _compute(
        self, user_id: int, start: date, end: date, sections: list[ReportSection]
    ) -> tuple[dict[str, Any], list[ReportSection]]:
        summary: dict[str, Any] = {
            "lipid_summary": None,
            "home_bp_summary": None,
            "body_composition_summary": None,
            "sleep_summary": None,
            "mrs_symptom_summary": None,
            "medication_summary": None,
            "lifestyle_summary": None,
        }
        recorded: list[ReportSection] = []

        if ReportSection.LIPID_CHECKUPS in sections:
            summary["lipid_summary"] = await self._lipid(user_id, start, end)
            if summary["lipid_summary"] is not None:
                recorded.append(ReportSection.LIPID_CHECKUPS)

        if ReportSection.HEALTH_METRICS in sections:
            summary["home_bp_summary"] = await self._home_bp(user_id, start, end)
            summary["body_composition_summary"] = await self._body(user_id, start, end)
            # sleep_logs 모델이 아직 없어 수면 요약은 항상 미입력 (모델 추가 시 연결)
            if summary["home_bp_summary"] is not None or summary["body_composition_summary"] is not None:
                recorded.append(ReportSection.HEALTH_METRICS)

        # MENOPAUSE_SYMPTOMS: mrs_logs 모델 미구현 + MRS 이용 허락 확인 전(TBD-032) → 항상 미입력

        if ReportSection.MEDICATIONS in sections:
            summary["medication_summary"] = await self._medication(user_id)
            if summary["medication_summary"] is not None:
                recorded.append(ReportSection.MEDICATIONS)

        if ReportSection.LIFESTYLE_CHALLENGES in sections:
            summary["lifestyle_summary"] = await self._lifestyle(user_id, start, end)
            if summary["lifestyle_summary"] is not None:
                recorded.append(ReportSection.LIFESTYLE_CHALLENGES)

        return summary, [s for s in sections if s in recorded]

    async def _lipid(self, user_id: int, start: date, end: date) -> dict[str, Any] | None:
        records = await self.read_repo.ldl_checkups(user_id, start, end)
        if not records:
            return None
        latest = records[-1]
        return {
            "latest_checkup_date": latest.checkup_date,
            "ldl_cholesterol": latest.ldl_cholesterol,  # 실제 검사값 (예측 아님)
            "tg_status": latest.tg_status,
            "unit": "mg/dL",
            "input_source": latest.input_source,  # 직접 입력·결과지 인식 후 확인 출처 (REQ-RPT-002)
            "checkup_count": len(records),
            "history": [{"checkup_date": r.checkup_date, "ldl_cholesterol": r.ldl_cholesterol} for r in records],
        }

    async def _home_bp(self, user_id: int, start: date, end: date) -> dict[str, Any] | None:
        start_dt = datetime.combine(start, time.min, tzinfo=config.TIMEZONE)
        end_dt = datetime.combine(end + timedelta(days=1), time.min, tzinfo=config.TIMEZONE)
        logs = await self.read_repo.bp_logs(user_id, start_dt, end_dt)
        if not logs:
            return None
        return {
            "measured_days": len({to_kst(r.measured_at).date() for r in logs}),
            "measurement_count": len(logs),
            "avg_systolic": _avg([float(r.pressure_systolic) for r in logs]),
            "avg_diastolic": _avg([float(r.pressure_diastolic) for r in logs]),
            "high_bp_alert_count": await self.read_repo.high_bp_alert_count(user_id, start_dt, end_dt),
        }

    async def _body(self, user_id: int, start: date, end: date) -> dict[str, Any] | None:
        logs = await self.read_repo.health_logs(user_id, start, end)
        weights = [(r.log_date, float(r.weight)) for r in logs if r.weight is not None]
        waists = [(r.log_date, float(r.waist_size)) for r in logs if r.waist_size is not None]
        if not weights and not waists:
            return None
        return {
            "latest_weight_kg": weights[-1][1] if weights else None,
            "latest_weight_date": weights[-1][0] if weights else None,
            "latest_waist_cm": waists[-1][1] if waists else None,
            "latest_waist_date": waists[-1][0] if waists else None,
            # 기록 2건 이상일 때만 변화량 (단일 관측으로 추이 계산 안 함, REQ-RPT-002)
            "weight_change_kg": round(weights[-1][1] - weights[0][1], 1) if len(weights) >= 2 else None,
            "waist_change_cm": round(waists[-1][1] - waists[0][1], 1) if len(waists) >= 2 else None,
        }

    async def _medication(self, user_id: int) -> dict[str, Any] | None:
        """현재 지질강하제 복용 상태만 (기간별 복약 이력·약물명 제외, REQ-RPT-001)."""
        questionnaire = await self.read_repo.latest_completed_questionnaire(user_id)
        if questionnaire is None or questionnaire.lipid_lowering_med is None:
            return None
        return {"lipid_lowering_med": questionnaire.lipid_lowering_med}

    async def _lifestyle(self, user_id: int, start: date, end: date) -> dict[str, Any] | None:
        weekly = await self.read_repo.weekly_summaries(user_id, week_start_of(start), end)
        rates = [float(w.overall_rate) for w in weekly if w.overall_rate is not None]
        logs = await self.read_repo.exercise_logs(user_id, start, end)
        challenge_days = await self.read_repo.challenge_log_dates(user_id, start, end)
        if not rates and not logs and not challenge_days:
            return None

        total_by_week: dict[date, int] = {}
        moderate_by_week: dict[date, int] = {}
        for log in logs:
            week = week_start_of(log.log_date)
            total_by_week[week] = total_by_week.get(week, 0) + log.minutes
            if log.exercise_type.exercise_class == ExerciseClass.AEROBIC and log.intensity in (
                Intensity.MODERATE,
                Intensity.VIGOROUS,
            ):
                moderate_by_week[week] = moderate_by_week.get(week, 0) + log.minutes
            else:
                moderate_by_week.setdefault(week, 0)
        exercise_days = {log.log_date for log in logs}
        rate = _avg(rates)
        return {
            # 주간 달성률 평균은 집계된 주만 (기록 없는 주를 0%로 넣지 않음)
            "avg_weekly_challenge_rate": round(rate) if rate is not None else None,
            "rated_weeks": len(rates),
            "recorded_days": len(challenge_days | exercise_days),
            # 운동 분 평균은 운동 기록이 있는 주만 (기록 없는 주는 0이 아니라 미입력)
            "avg_weekly_total_exercise_minutes": _avg([float(v) for v in total_by_week.values()]),
            "avg_weekly_moderate_plus_minutes": _avg([float(v) for v in moderate_by_week.values()]),
            "exercise_recorded_weeks": len(total_by_week),
        }
