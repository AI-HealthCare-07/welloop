// 데모 시안의 "데모 상황 고르기"와 같은 목록. 개발 중 화면 확인용이다.
import type { Assessment } from "../types";
import { defaultAssessment } from "./data";

const base: Assessment = { ...defaultAssessment, consent_health_data: true };

export const scenarios: { label: string; patch: (a: Assessment) => Assessment }[] = [
  { label: "검사 결과 없음", patch: () => ({ ...base, checkup: null }) },
  { label: "이행기 초기 · 검사 있음", patch: () => ({ ...base, last_period: "LT_3M", cycle_change: "CHANGED" }) },
  { label: "폐경 후 · 검사 있음", patch: () => ({ ...base, last_period: "GE_12M", cycle_change: "NO_CHANGE" }) },
  { label: "중성지방 400 이상", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, tg_status: "GE_400" } }) },
  { label: "LDL 92", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, ldl: 92 } }) },
  { label: "LDL 118", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, ldl: 118 } }) },
  { label: "LDL 205", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, ldl: 205 } }) },
  { label: "LDL 172", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, ldl: 172 } }) },
  // 지난 검사로 그려 본 예측과 이번 값 비교 카드 확인용 (2026-12-21)
  { label: "지난 검사 있음 · 범위 안", patch: () => ({ ...base, cycle_change: "CHANGED", checkup_history: [{ ...base.checkup!, ldl: 131, exam_date: "2024-06-10" }] }) },
  { label: "지난 검사 있음 · 범위 밖", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, ldl: 158 }, checkup_history: [{ ...base.checkup!, ldl: 128, exam_date: "2024-06-10" }] }) },
  { label: "폐경 단계 판정 불가", patch: () => ({ ...base, cycle_change: "UNKNOWN" }) },
  { label: "콜레스테롤 약 복용", patch: () => ({ ...base, cycle_change: "CHANGED", lipid_med: "YES" }) },
  { label: "건강정보 미동의", patch: () => ({ ...base, consent_health_data: false }) },
  { label: "혈압이 높게 나온 상황", patch: () => ({ ...base, cycle_change: "CHANGED", checkup: { ...base.checkup!, sbp: 186, dbp: 96 } }) },
];
