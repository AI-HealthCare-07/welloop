"""통합 모델 적용 조건 판정(A/B/C)과 B 분기 예측·SHAP (API 20~24번).

REQ-PRED-001·002·004·005·007·011·012, DR-030, §2 분기표. 규칙은 프론트엔드 logic/judgeUser.ts와 같다.
  - C 우선: 남성 / 고LDL 진단·지질강하제 복용·모름 / LDL-C 160 이상 /
    유효한 LDL-C가 있는데 TG 400 이상 또는 미확인 (만료 검사의 TG는 보지 않음) / Q0 해당·모름 / 폐경 단계 판정 불가 /
    나이 42~56 밖(유효 LDL-C가 있으면 검사 당시, 없으면 현재 만 나이) / LDL-C 25 미만
  - A: C 사유 없음 + 유효한 LDL-C 없음(미보유 LDL_MISSING, 검사일부터 2년 경과 LDL_EXPIRED)
  - B: 모두 충족 → unified-pct-v0.2-candidate 확률·SHAP (PREDICTION_ENABLED일 때만, SR-040)
판정은 위험도 재산출이 아니며, 재판정·재평가는 항상 새 행으로 저장한다(이전 이력 유지).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from tortoise.transactions import in_transaction

from app.ai import unified_model
from app.core import config
from app.dtos.assessment import (
    DeterminationHistoryItem,
    DeterminationHistoryResponse,
    DeterminationResponse,
    DeterminationSummary,
    PredictionResponse,
    SafetyAlertResponse,
    ShapItem,
    ShapResponse,
)
from app.models.assessments import CheckupRecord, MenopauseStatus, Questionnaire, TgStatus
from app.models.enums import YesNoUnknown
from app.models.predictions import (
    CareTrack,
    DeterminationStatus,
    DeterminationTrigger,
    ModelBranch,
    ModelDetermination,
    ModelName,
    ReasonCode,
    RiskPrediction,
)
from app.models.users import Sex, User, UserStatus
from app.repositories.assessment_repository import (
    CheckupRepository,
    DeterminationRepository,
    QuestionnaireRepository,
)
from app.services import prediction_policy as policy
from app.services.assessment_consent import has_health_consent
from app.services.assessment_errors import not_found, validation_error

logger = logging.getLogger(__name__)

STAGE_TO_MODEL: dict[MenopauseStatus, unified_model.ModelStage] = {
    MenopauseStatus.PRE: "pre",
    MenopauseStatus.EARLY_PERI: "early",
    MenopauseStatus.LATE_PERI: "late",
    MenopauseStatus.POST: "post",
}
CONSULT_REASONS = (ReasonCode.LDL_TG_OVER_400, ReasonCode.LDL_OVER_190, ReasonCode.LDL_OVER_160)


# ---------- 순수 판정 ----------


def age_on(birth_date: date, on: date) -> int:
    """기준일의 만 나이."""
    age = on.year - birth_date.year
    if (on.month, on.day) < (birth_date.month, birth_date.day):
        age -= 1
    return age


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 2월 29일 → 3월 1일 (프론트 setFullYear와 같음)
        return date(d.year + years, 3, 1)


def is_ldl_expired(checkup_date: date, today: date) -> bool:
    """검사일로부터 2년 경과 여부 (DR-030). 재검사 권고 기준이 아님."""
    return today > add_years(checkup_date, policy.LDL_VALID_YEARS)


@dataclass
class Judgment:
    branch: ModelBranch
    reasons: list[ReasonCode]
    care_track: CareTrack
    age: int
    valid_ldl: int | None
    expired: bool
    stage: unified_model.ModelStage | None
    checkup_date: date | None = None


def _profile_reasons(sex: Sex, q: Questionnaire) -> list[ReasonCode]:
    reasons: list[ReasonCode] = []
    if sex != Sex.FEMALE:
        reasons.append(ReasonCode.MALE)
    # 모름·미응답은 미해당으로 보지 않는다 (REQ-ASMT-006, §3.3)
    if q.high_ldl_diagnosed != YesNoUnknown.NO or q.lipid_lowering_med != YesNoUnknown.NO:
        reasons.append(ReasonCode.EXISTING_HIGH_LDL)
    return reasons


def _ldl_reasons(valid_ldl: int | None, checkup: CheckupRecord | None) -> list[ReasonCode]:
    reasons: list[ReasonCode] = []
    if valid_ldl is not None and valid_ldl >= policy.LDL_CONSULT_STRONG:
        reasons.append(ReasonCode.LDL_OVER_190)
    elif valid_ldl is not None and valid_ldl >= policy.LDL_MODEL_MAX_EXCL:
        reasons.append(ReasonCode.LDL_OVER_160)
    # TG 상태는 유효한 LDL-C가 있는 검사에서만 본다. 유효기간이 지난 검사는 TG와 관계없이
    # LDL-C 미보유와 같게 처리한다(다른 C 사유가 없으면 A) — 2026-12-10 기획 결정(#137 리뷰).
    if valid_ldl is not None and checkup is not None and checkup.tg_status == TgStatus.OVER_400:
        reasons.append(ReasonCode.LDL_TG_OVER_400)
    elif valid_ldl is not None and checkup is not None and checkup.tg_status == TgStatus.UNKNOWN:
        reasons.append(ReasonCode.TG_UNKNOWN)  # 유효한 LDL-C가 있을 때만 (PR #128·129)
    return reasons


def _stage_reasons(q: Questionnaire) -> list[ReasonCode]:
    if q.menstrual_confounder != YesNoUnknown.NO:
        return [ReasonCode.MENSTRUAL_CONFOUNDER]
    if q.menopause_status not in STAGE_TO_MODEL:
        return [ReasonCode.MENOPAUSE_UNKNOWN]
    return []


def _care_track(q: Questionnaire, valid_ldl: int | None) -> CareTrack:
    if YesNoUnknown.YES in (q.high_ldl_diagnosed, q.lipid_lowering_med):
        return CareTrack.MANAGEMENT
    if valid_ldl is not None and valid_ldl >= policy.LDL_MODEL_MAX_EXCL:
        return CareTrack.PENDING_VISIT
    return CareTrack.PREVENTION


def judge(user: User, q: Questionnaire, checkup: CheckupRecord | None, today: date) -> Judgment:
    """A/B/C 판정 (C 우선). checkup은 LDL-C가 있는 판정 기준 검사(없으면 None)."""
    has_ldl = checkup is not None and checkup.ldl_cholesterol is not None and checkup.checkup_date <= today
    expired = has_ldl and checkup is not None and is_ldl_expired(checkup.checkup_date, today)
    valid_ldl = checkup.ldl_cholesterol if (checkup is not None and has_ldl and not expired) else None
    age = age_on(user.birth_date, checkup.checkup_date if (checkup and valid_ldl is not None) else today)
    age_lo, age_hi = unified_model.age_range()

    reasons = _profile_reasons(user.sex, q) + _ldl_reasons(valid_ldl, checkup) + _stage_reasons(q)
    if not age_lo <= age <= age_hi:
        reasons.append(ReasonCode.OUT_OF_AGE_RANGE)
    if valid_ldl is not None and valid_ldl < policy.LDL_MODEL_MIN:
        reasons.append(ReasonCode.INPUT_OUT_OF_RANGE)

    if reasons:
        branch = ModelBranch.C
    elif valid_ldl is None:
        branch = ModelBranch.A
        reasons = [ReasonCode.LDL_EXPIRED if expired else ReasonCode.LDL_MISSING]
    else:
        branch = ModelBranch.B
    return Judgment(
        branch=branch,
        reasons=reasons,
        care_track=_care_track(q, valid_ldl),
        age=age,
        valid_ldl=valid_ldl,
        expired=expired,
        stage=STAGE_TO_MODEL.get(q.menopause_status) if q.menopause_status else None,
        checkup_date=checkup.checkup_date if (checkup and valid_ldl is not None) else None,
    )


def consult_alert(reasons: list[ReasonCode]) -> SafetyAlertResponse | None:
    """LDL-C 160·190 이상, TG 400 이상은 의료진 상담 안내 (SR-014). 모델 판정과 별개로 노출."""
    for code in CONSULT_REASONS:
        if code in reasons:
            return SafetyAlertResponse(alert_type="CONSULT", reason_code=code.value)
    return None


def build_shap(snapshot: dict[str, Any]) -> ShapResponse | None:
    """SHAP은 저장하지 않고 input_snapshot으로 다시 계산 (REQ-PRED-009·011)."""
    stage_value = snapshot.get("menopause_status")
    model_stage = STAGE_TO_MODEL.get(MenopauseStatus(stage_value)) if stage_value else None
    if model_stage is None:
        return None
    pred = unified_model.predict(float(snapshot["ldl_cholesterol"]), int(snapshot["age_at_checkup"]), model_stage)
    items = []
    for feature, label, note in policy.SHAP_FEATURES:
        value = round(pred.contributions[feature], 4)
        if feature == "MENOPAUSE_STATUS":
            label = f"{label} ({policy.STAGE_KO[str(stage_value)]})"
        items.append(
            ShapItem(
                feature=feature,
                label=label,
                value=value,
                direction="INCREASE" if value >= 0 else "DECREASE",
                is_modifiable=False,
                note=note,
            )
        )
    return ShapResponse(unit=policy.SHAP_UNIT, items=items)


# ---------- 서비스 ----------


class DeterminationService:
    def __init__(self) -> None:
        self.repo = DeterminationRepository()
        self.q_repo = QuestionnaireRepository()
        self.c_repo = CheckupRepository()

    async def _resolve_inputs(
        self, user: User, questionnaire_id: int | None, checkup_record_id: int | None
    ) -> tuple[Questionnaire, CheckupRecord | None]:
        if questionnaire_id is not None:
            q = await self.q_repo.get_own(questionnaire_id, user.id)
            if q is None:
                raise not_found("초기 건강 평가를 찾을 수 없어요.")
            if not q.is_completed:
                raise validation_error("완료된 초기 건강 평가로만 판정할 수 있어요.")
        else:
            q = await self.q_repo.latest_completed(user.id)
            if q is None:
                raise validation_error("초기 건강 평가를 먼저 완료해 주세요.")
        if checkup_record_id is not None:
            checkup = await self.c_repo.get_own(checkup_record_id, user.id)
            if checkup is None:
                raise not_found("검사 결과를 찾을 수 없어요.")
            return q, (checkup if checkup.ldl_cholesterol is not None else None)
        return q, await self.c_repo.latest_with_ldl(user.id)

    def _snapshot(self, judgment: Judgment, q: Questionnaire, pred: unified_model.UnifiedPrediction) -> dict[str, Any]:
        responded = q.completed_at or q.updated_at
        return {
            "ldl_cholesterol": judgment.valid_ldl,
            "ldl_percentile": round(pred.ldl_percentile, 4),
            "ldl_percentile_z": round(pred.ldl_percentile_z, 4),
            "checkup_date": judgment.checkup_date.isoformat() if judgment.checkup_date else None,
            "age_at_checkup": judgment.age,
            "menopause_status": q.menopause_status.value if q.menopause_status else None,
            "menopause_responded_on": responded.date().isoformat() if responded else None,
        }

    async def determine(
        self,
        user: User,
        trigger: DeterminationTrigger,
        questionnaire_id: int | None = None,
        checkup_record_id: int | None = None,
    ) -> ModelDetermination:
        q, checkup = await self._resolve_inputs(user, questionnaire_id, checkup_record_id)
        now = datetime.now(config.TIMEZONE)
        judgment = judge(user, q, checkup, now.date())

        status = DeterminationStatus.DONE
        pred: unified_model.UnifiedPrediction | None = None
        if judgment.branch == ModelBranch.B and policy.PREDICTION_ENABLED:
            try:
                assert judgment.valid_ldl is not None and judgment.stage is not None
                pred = unified_model.predict(float(judgment.valid_ldl), judgment.age, judgment.stage)
            except Exception:  # REQ-PRED-012: 오류 사실만 남기고 과거 결과로 대체하지 않는다
                logger.exception("unified model inference failed")  # 개인 값은 로그에 남기지 않음 (REQ-PRED-013)
                status = DeterminationStatus.FAILED

        done = status == DeterminationStatus.DONE
        is_b = done and judgment.branch == ModelBranch.B
        data: dict[str, Any] = {
            "user_id": user.id,
            "questionnaire_id": q.id,
            "checkup_record_id": checkup.id if checkup else None,
            "trigger_type": trigger,
            "status": status,
            "branch": judgment.branch if done else None,
            "applied_model": ModelName.UNIFIED if is_b else None,
            "care_track": judgment.care_track if done else None,
            "model_version_id": policy.UNIFIED_MODEL_VERSION if is_b else None,
            "policy_version": policy.POLICY_VERSION,
            "determined_at": now,
        }
        async with in_transaction():
            if is_b:
                await self.repo.ensure_model_version(policy.UNIFIED_MODEL_VERSION, policy.OUTCOME_DEFINITION)
            determination = await self.repo.create(data, judgment.reasons if done else [])
            if is_b and pred is not None:
                await self.repo.create_prediction(
                    determination, policy.UNIFIED_MODEL_VERSION, pred.probability, self._snapshot(judgment, q, pred)
                )
        return determination

    async def summary_after_change(
        self, user: User, trigger: DeterminationTrigger
    ) -> tuple[bool, DeterminationSummary | None]:
        """건강정보 변경 뒤 자동 재판정 (REQ-PRED-005). 제한 계정·완료 문진 없음이면 재판정하지 않는다."""
        if user.status != UserStatus.ACTIVE or not await has_health_consent(user.id):
            return False, None
        if await self.q_repo.latest_completed(user.id) is None:
            return False, None
        determination = await self.determine(user, trigger)
        codes = await self.repo.reason_codes(determination.id)
        return True, DeterminationSummary(
            status=determination.status.value,
            branch=determination.branch.value if determination.branch else None,
            applied_model=determination.applied_model.value if determination.applied_model else None,
            reason_codes=[c.value for c in codes],
        )

    # ---------- 응답 조립 ----------

    def _prediction_response(self, rp: RiskPrediction, stage: str | None) -> PredictionResponse:
        shap = None
        if rp.model_version_id == unified_model.model_version():  # type: ignore[attr-defined]
            shap = build_shap(rp.input_snapshot)
        return PredictionResponse(
            outcome_definition=policy.OUTCOME_DEFINITION,
            probability=float(rp.probability) if rp.probability is not None else None,
            input_snapshot=rp.input_snapshot,
            shap=shap,
            stage_uncertainty_notice=policy.STAGE_UNCERTAINTY_NOTICE if stage in ("LATE_PERI", "POST") else None,
        )

    def _notices(self, d: ModelDetermination, rp: RiskPrediction | None) -> list[str]:
        if d.status == DeterminationStatus.FAILED:
            return [policy.FAILED_NOTICE]
        if d.branch == ModelBranch.B and rp is None:
            return [policy.PREDICTION_DISABLED_NOTICE]
        return []

    async def to_response(self, d: ModelDetermination) -> DeterminationResponse:
        codes = await self.repo.reason_codes(d.id)
        rp = await self.repo.prediction_of(d.id) if d.branch == ModelBranch.B else None
        prediction = None
        if rp is not None:
            prediction = self._prediction_response(rp, rp.input_snapshot.get("menopause_status"))
        is_b = d.branch == ModelBranch.B
        return DeterminationResponse(
            determination_id=d.id,
            prediction_id=rp.id if rp else None,
            questionnaire_id=d.questionnaire_id,  # type: ignore[attr-defined]
            checkup_record_id=d.checkup_record_id,  # type: ignore[attr-defined]
            trigger_type=d.trigger_type,
            status=d.status.value,
            branch=d.branch.value if d.branch else None,
            care_track=d.care_track.value if d.care_track else None,
            applied_model=d.applied_model.value if d.applied_model else None,
            model_version=d.model_version_id,  # type: ignore[attr-defined]
            prediction_horizon_years=policy.PREDICTION_HORIZON_YEARS if is_b else None,
            provision_status=d.provision_status.value,
            policy_version=d.policy_version,
            reason_codes=[c.value for c in codes],
            reason_messages=[policy.REASON_MESSAGES[c] for c in codes],
            prediction=prediction,
            notices=self._notices(d, rp),
            disclaimers=policy.B_DISCLAIMERS if prediction else policy.DETERMINATION_DISCLAIMERS,
            safety_alert=consult_alert(codes),
            determined_at=d.determined_at,
        )

    async def latest(self, user: User) -> DeterminationResponse:
        """가장 최근 시도를 그대로 반환. FAILED여도 과거 DONE으로 대체하지 않음 (REQ-PRED-012)."""
        d = await self.repo.latest(user.id)
        if d is None:
            raise not_found("아직 판정 결과가 없어요.")
        return await self.to_response(d)

    async def recheck(self, user: User, trigger: DeterminationTrigger) -> DeterminationResponse:
        previous = await self.repo.latest(user.id)
        d = await self.determine(user, trigger)
        resp = await self.to_response(d)
        prev_branch = previous.branch.value if previous and previous.branch else None
        resp.previous_branch = prev_branch
        resp.branch_changed = prev_branch != resp.branch
        return resp

    async def history(self, user: User, status: str, page: int, size: int) -> DeterminationHistoryResponse:
        status_filter = None if status == "ALL" else status
        rows, total = await self.repo.list_own(user.id, status_filter, page, size)
        items = []
        for d in rows:
            codes = await self.repo.reason_codes(d.id)
            rp = await self.repo.prediction_of(d.id) if d.branch == ModelBranch.B else None
            items.append(
                DeterminationHistoryItem(
                    determination_id=d.id,
                    prediction_id=rp.id if rp else None,
                    trigger_type=d.trigger_type,
                    status=d.status.value,
                    branch=d.branch.value if d.branch else None,
                    care_track=d.care_track.value if d.care_track else None,
                    applied_model=d.applied_model.value if d.applied_model else None,
                    model_version=d.model_version_id,  # type: ignore[attr-defined]
                    prediction_horizon_years=policy.PREDICTION_HORIZON_YEARS if d.branch == ModelBranch.B else None,
                    provision_status=d.provision_status.value,
                    policy_version=d.policy_version,
                    reason_codes=[c.value for c in codes],
                    probability=float(rp.probability) if rp and rp.probability is not None else None,
                    determined_at=d.determined_at,
                )
            )
        return DeterminationHistoryResponse(
            items=items, total=total, page=page, size=size, disclaimer=policy.HISTORY_DISCLAIMER
        )
