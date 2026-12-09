"""여러 모델 모듈이 함께 쓰는 ERD v3.0 enum. 모듈 간 순환 import를 막으려고 따로 둔다."""

from enum import StrEnum


class YesNoUnknown(StrEnum):
    """ERD Yes_no_unknown. 모름(UNKNOWN)은 미해당으로 처리하지 않음 (요구사항 3.3)."""

    YES = "YES"
    NO = "NO"
    UNKNOWN = "UNKNOWN"


class Intensity(StrEnum):
    """ERD Intensity. 운동 기록 체감 강도·챌린지 설계 강도 (talk test, 챌린지 설계서 v0.3 5.2.1)."""

    LIGHT = "LIGHT"
    MODERATE = "MODERATE"
    VIGOROUS = "VIGOROUS"
