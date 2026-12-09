"""통합 모델 적용 조건·예측 정책 상수와 고정 안내 문구 (REQ-PRED-001~013, DR-030, SR-012·040).

문구는 프론트엔드 logic/judgeUser.ts(REASON_TEXT·FIXED_NOTICES)와 API 명세서 20번 예시를 따른다.
"""

from app.models.predictions import ReasonCode

# 출시 스위치 (SR-040, REQ-PRED-006·009·013).
# 교육 프로젝트에서는 B 분기 사용자에게 예측 확률과 SHAP을 제공한다(True).
# 실제 출시 때는 False로 바꾼다 → B 분기도 내부 추론·risk_predictions 저장 없이 일반 건강관리 안내만 반환.
PREDICTION_ENABLED = True

POLICY_VERSION = "elig-v3.0"  # 적용 조건 정책 버전 (model_determinations.policy_version)
UNIFIED_MODEL_VERSION = "unified-pct-v0.2-candidate"  # model_versions 시드 행과 같아야 함 (DR-013)
PREDICTION_HORIZON_YEARS = 3

LDL_VALID_YEARS = 2  # 검사일로부터 2년 (TBD-005·DR-030). 재검사 권고 주기가 아님 (REQ-PRED-003·007)
LDL_MODEL_MIN = 25  # 이상 (학습 범위)
LDL_MODEL_MAX_EXCL = 160  # 미만 (결과 정의 기준이라 적용 제외)
LDL_CONSULT_STRONG = 190  # 이상이면 LDL_OVER_190 (SR-014)

OUTCOME_DEFINITION = "LDL-C 검사일부터 3년 이내 LDL-C 160 mg/dL 이상 또는 지질강하제 시작 (연구용 복합 결과)"
SHAP_UNIT = "로그 오즈 (학습 평균 대비, 인과 효과 아님)"
STAGE_UNCERTAINTY_NOTICE = "이 단계는 값이 크게 달라질 수 있어요"  # LATE_PERI·POST (#102)

# B 분기 결과 화면 고정 표시 (REQ-PRED-006, DR-010·013·030, #98)
B_DISCLAIMERS = [
    "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
    "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
    "기준 LDL-C 검사일로부터 3년 이내 기준입니다(서비스 이용일부터가 아님).",
    "확률 값이 실제보다 높게 잡혀 있을 수 있어요.",
]
DETERMINATION_DISCLAIMERS = ["모델 적용 조건 판정은 의학적 진단이 아니에요."]
# PREDICTION_ENABLED = False일 때 B 분기 안내 (SR-040)
PREDICTION_DISABLED_NOTICE = "연구용 예측 계산은 제공하지 않아요. 생활습관 챌린지와 건강 기록을 계속 이용할 수 있어요."
FAILED_NOTICE = (
    "판정 처리 중 오류가 있었어요. 입력한 정보는 그대로 저장되어 있고, 건강관리 기능은 계속 이용할 수 있어요."
)
HISTORY_DISCLAIMER = "판정 및 예측 이력은 실제 혈액검사 결과와 구분되며, 질환의 호전이나 치료 효과를 의미하지 않습니다."

# 사유별 안내 (REQ-PRED-004). TG 400 이상과 미확인을 구분하고 적용 조건 미충족만으로 재검사를 권고하지 않는다.
REASON_MESSAGES: dict[ReasonCode, str] = {
    ReasonCode.MALE: "이 연구용 모델은 여성 자료로만 만들어져 계산하지 않아요. 생활습관 챌린지와 기록은 그대로 쓸 수 있어요.",
    ReasonCode.OUT_OF_AGE_RANGE: "검사 당시 나이가 연구용 모델이 다루는 범위(만 42~56세) 밖이라 계산하지 않아요.",
    ReasonCode.MENOPAUSE_UNKNOWN: "답변으로는 폐경 단계를 알 수 없어 계산하지 않아요.",
    ReasonCode.MENSTRUAL_CONFOUNDER: "월경 주기에 영향을 주는 상황이 있거나 잘 모르셔서 폐경 단계를 알 수 없어 계산하지 않아요.",
    ReasonCode.EXISTING_HIGH_LDL: "고LDL콜레스테롤혈증 진단·콜레스테롤 약 복용 중이거나 '모름'으로 답하셔서 새로 생길 가능성을 계산하지 않아요. 관리 방법은 의료진 안내를 따라 주세요.",
    ReasonCode.LDL_OVER_160: "LDL-C가 160 mg/dL 이상으로 확인되어 신규 발생 예측 대상에서 제외돼요. 검사 결과는 의료진과 상의해 보세요.",
    ReasonCode.LDL_OVER_190: "LDL-C가 190 mg/dL 이상으로 확인되어 신규 발생 예측 대상에서 제외돼요. 의료진 상담을 꼭 받아 보세요.",
    ReasonCode.LDL_TG_OVER_400: "같은 검사의 중성지방이 400 이상이라 LDL 콜레스테롤 값을 그대로 쓰기 어려워 계산하지 않아요. 의료진 상담을 먼저 권해요.",
    ReasonCode.TG_UNKNOWN: "계산하려면 같은 검사의 중성지방 400 미만 확인이 필요해요. 결과지에서 중성지방을 확인하면 검진 결과 고치기에서 바꿀 수 있어요.",
    ReasonCode.INPUT_OUT_OF_RANGE: "LDL 콜레스테롤이 연구용 모델이 다루는 범위(25 mg/dL 이상) 밖이라 계산하지 않아요.",
    ReasonCode.REQUIRED_INPUT_MISSING: "판정에 필요한 정보가 부족해 계산하지 않아요.",
    ReasonCode.LDL_MISSING: "콜레스테롤 검사 결과를 등록하면 연구용 계산을 볼 수 있는지 확인해 드려요.",
    ReasonCode.LDL_EXPIRED: "등록한 검사가 검사일로부터 2년이 지나 계산에 쓰지 않아요. 새 검사 결과가 있으면 등록해 주세요. 재검사를 받으라는 뜻은 아니에요.",
}

# SHAP 항목 표시 (REQ-PRED-009·010). 나이·폐경 단계는 바꿀 수 없는 개인 특성, LDL-C는 실제 검사값.
SHAP_FEATURES = [
    (
        "LDL_PERCENTILE",
        "LDL-C 백분위",
        "실제 검사값 기반 항목이에요. 관리 방법은 의료진 상담과 진료지침 생활요법을 참고해 주세요.",
    ),
    ("AGE_AT_CHECKUP", "검사 당시 나이", "바꿀 수 없는 개인 특성이에요."),
    ("MENOPAUSE_STATUS", "현재 폐경 단계", "바꿀 수 없는 개인 특성이에요."),
]
STAGE_KO = {"PRE": "폐경 전", "EARLY_PERI": "이행기 초기", "LATE_PERI": "이행기 후기", "POST": "폐경 후"}
