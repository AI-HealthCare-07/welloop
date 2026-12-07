"""교육용 시연 가상 인물 — 직접 만든 값이다.

SWAN·국건영·NHANES의 개별 기록을 복사하거나 조금 바꾼 값이 아니다(DR-015·016, #92 리뷰 DR-030 제안).
나이·LDL-C 값은 통합 후보의 학습 범위와 국건영 집계 분포(중앙값·75번째 등)를 참고해 정했다.
B 분기만 두면 모든 사람에게 적용되는 모델처럼 보이므로 A·C 예시를 함께 둔다.
"""

from __future__ import annotations

from dataclasses import dataclass

from ai_worker.demo.predict import DemoInput


@dataclass(frozen=True)
class Persona:
    key: str
    title: str
    story: str
    data: DemoInput


PERSONAS: tuple[Persona, ...] = (
    Persona(
        "p44_pre_low",
        "가상 인물 1 · 44세 · 폐경 전",
        "LDL-C가 같은 나이 여성 가운데 중간보다 조금 낮은 가상 인물이에요.",
        DemoInput(age=44, stage="pre", ldl=105, ldl_method="direct", tg_status="lt400"),
    ),
    Persona(
        "p48_early_mid",
        "가상 인물 2 · 48세 · 이행기 초기",
        "LDL-C가 같은 나이 여성 가운데 위쪽에 있는 가상 인물이에요.",
        DemoInput(age=48, stage="early", ldl=138, ldl_method="direct", tg_status="lt400"),
    ),
    Persona(
        "p51_late_high",
        "가상 인물 3 · 51세 · 이행기 후기",
        "LDL-C가 160에 가까운 가상 인물이에요.",
        DemoInput(age=51, stage="late", ldl=152, ldl_method="direct", tg_status="lt400"),
    ),
    Persona(
        "p54_post_fried",
        "가상 인물 4 · 54세 · 폐경 후 (계산값)",
        "결과지의 LDL-C가 계산값인 가상 인물이에요. 계산값 기준표로 위치를 구해요.",
        DemoInput(age=54, stage="post", ldl=128, ldl_method="friedewald", tg_status="lt400"),
    ),
    Persona(
        "p47_early_noldl",
        "가상 인물 5 · 47세 · 이행기 초기 · LDL-C 없음 (A)",
        "LDL-C 검사 결과가 없어 예측하지 않고 검진을 안내하는 예시예요.",
        DemoInput(age=47, stage="early", ldl=None),
    ),
    Persona(
        "p50_late_ge160",
        "가상 인물 6 · 50세 · LDL-C 168 (C)",
        "LDL-C가 이미 160 이상이라 신규 발생 예측 대신 진료 상담을 안내하는 예시예요.",
        DemoInput(age=50, stage="late", ldl=168, ldl_method="direct", tg_status="lt400"),
    ),
    Persona(
        "p58_post_age",
        "가상 인물 7 · 58세 · 폐경 후 (C)",
        "나이가 모델 학습 범위 밖이라 예측하지 않는 예시예요. 같은 나이 여성 중 위치는 보여 줄 수 있어요.",
        DemoInput(age=58, stage="post", ldl=122, ldl_method="direct", tg_status="lt400"),
    ),
)

# 출발 LDL-C만 다른 가상 인물 비교용 (같은 사람의 변화가 아님, SR-029)
LDL_COMPARISON_BASE = DemoInput(age=48, stage="early", ldl=None, ldl_method="direct", tg_status="lt400")
LDL_COMPARISON_VALUES = [100.0, 115.0, 130.0, 145.0, 155.0]
