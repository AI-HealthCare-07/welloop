"""고정 안전 안내문 (API 47번 `GET /safety/guides/{alert_type}`, SR-014·033·035).

문구는 WELLOOP 문구표준표 v0.1 6.3절(MSG-020~025, MSG-080~085)을 따른다. LLM 생성 금지.
message_templates 테이블이 생기면 그쪽 조회로 바꾼다.
"""

from typing import Any

from app.models.health_logs import AlertType

DISCLAIMER = "본 안내는 안전을 위한 행동 수칙이며 의학적 진단을 확정하지 않습니다."
SYMPTOM_CHECK_QUESTION = (
    "지금 이런 증상이 있나요? ① 가슴 통증 · 숨이 참 · 등 통증 · 저린 느낌 · 갑자기 팔·다리에 힘이 빠짐 · "
    "앞이 다르게 보임 · 갑자기 말이 어눌해짐 ② 정신이 혼란스러움 · 어지러움 · 메스꺼움 · 기절 · 피로 · "
    "목이나 허리 통증 · 두통 · 흐릿하게 보임 · 가슴 두근거림"
)
CALL_119 = {"label": "119에 즉시 전화하기", "action_type": "TEL", "value": "119"}

# (alert_type, reason_code | None) → 안내문. reason_code가 없거나 매칭이 없으면 (alert_type, None) 기본값.
_GUIDES: dict[tuple[AlertType, str | None], dict[str, Any]] = {
    (AlertType.EMERGENCY_119, None): {
        "template_code": "MSG-021",
        "title": "응급상황이 의심돼요. 즉시 119에 연락하세요",
        "primary_action": CALL_119,
        "action_guides": [
            "지체 없이 119에 도움을 요청하세요.",
            "환자가 직접 운전하는 것은 위험해요.",
            "가족이 올 때까지 기다리지 마세요.",
            "증상이 그냥 지나갈 거라고 생각하지 마세요.",
            "야간이나 주말이라고 외래 진료 시까지 기다리지 마세요.",
        ],
    },
    (AlertType.EMERGENCY_119, "BP_HIGH_180_120"): {
        "template_code": "MSG-022",
        "title": "응급상황이 의심돼요. 지금 바로 119에 연락하세요",
        "primary_action": CALL_119,
        "action_guides": [
            "다시 재거나 혈압이 내려가길 기다리지 마세요.",
            "환자가 직접 운전하는 것은 위험해요.",
        ],
    },
    (AlertType.EMERGENCY_119, "BP_LOW_90_60"): {
        "template_code": "MSG-082",
        "title": "응급상황이 의심돼요. 바로 119에 연락하거나 응급실로 가세요",
        "primary_action": CALL_119,
        "action_guides": ["기절했거나 정신이 흐려지면 혼자 이동하지 말고 주변에 도움을 요청하세요."],
    },
    (AlertType.REMEASURE, None): {
        "template_code": "MSG-023",
        "title": "1~2분 뒤 같은 자세로 다시 재 주세요",
        "primary_action": None,
        "action_guides": [
            "등받이 의자에 편히 앉아, 팔은 심장 높이로, 평소 재는 팔로 다시 재 주세요.",
            "응급 의심 증상이 있으면 다시 재지 말고 바로 119에 연락하세요.",
        ],
    },
    (AlertType.REMEASURE, "BP_LOW_90_60"): {
        "template_code": "MSG-080",
        "title": "1~2분 뒤 다시 재 주세요",
        "primary_action": None,
        "action_guides": [
            "어지러움이나 메스꺼움 같은 증상이 있는지 함께 살펴봐 주세요.",
            "기절·심한 의식 변화·증상 악화가 있으면 바로 119에 연락하세요.",
        ],
    },
    (AlertType.REMEASURE, "BP_PAST_ABNORMAL"): {
        "template_code": "MSG-083",
        "title": "지금 혈압을 한 번 더 재 주세요",
        "primary_action": None,
        "action_guides": [
            "새로 잰 값을 '지금 쟀어요'로 기록하면 다시 확인해요. 응급 의심 증상이 있으면 먼저 119에 연락하세요."
        ],
    },
    (AlertType.CONTACT_CLINICIAN, None): {
        "template_code": "MSG-024",
        "title": "가능한 한 빨리 의료진에게 연락해 주세요",
        "primary_action": None,
        "action_guides": [
            "다니는 병원이나 의료진에게 연락해 주세요.",
            "그 사이 가슴 통증, 숨참, 갑자기 힘이 빠짐, 말이 어눌해짐 같은 증상이 생기면 바로 119에 연락하세요.",
        ],
    },
    (AlertType.CLINIC_VISIT, None): {
        "template_code": "MSG-081",
        "title": "낮은 혈압과 증상이 계속되면 진료를 받아 보세요",
        "primary_action": None,
        "action_guides": ["기절·심한 의식 변화·증상 악화가 있으면 바로 119에 연락하거나 응급실로 가세요."],
    },
    (AlertType.CONSULT, None): {
        "template_code": "MSG-025",
        "title": "의료진과 상담해 보세요",
        "primary_action": None,
        "action_guides": ["혈압이 높게 나온 적이 있으면 진료 때 기록을 보여 주세요."],
    },
}


def get_guide(alert_type: AlertType, reason_code: str | None = None) -> dict[str, Any]:
    guide = _GUIDES.get((alert_type, reason_code)) or _GUIDES[(alert_type, None)]
    return {
        "alert_type": alert_type.value,
        "reason_code": reason_code,
        "template_code": guide["template_code"],
        "title": guide["title"],
        "symptom_check_question": SYMPTOM_CHECK_QUESTION,
        "primary_action": guide["primary_action"],
        "action_guides": list(guide["action_guides"]),
        "disclaimer": DISCLAIMER,
    }
