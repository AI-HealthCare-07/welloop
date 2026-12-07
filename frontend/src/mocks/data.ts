// 백엔드 연결 전 가짜 데이터. 실제 사용자 데이터가 아니다.
import type { Assessment, Challenge, Profile } from "../types";

export const defaultProfile: Profile = { sex: "FEMALE", birth_date: "1975-03-15" };

export const defaultAssessment: Assessment = {
  consent_health_data: false,
  menstrual_confounder: "NONE",
  last_period: "LT_3M",
  cycle_change: "UNKNOWN",
  high_ldl_dx: "NO",
  lipid_med: "NO",
  hot_flash_days: "1_5",
  night_sweat_days: "NONE",
  vasomotor_discomfort: true,
  smoking: true,
  quit_intent: true,
  exercise_hours: "1H",
  exercise_restriction: "NONE",
  checkup: { ldl: 142, exam_date: "2026-06-12", tg_status: "LT_400", waist_cm: 84, sbp: 128 },
};

// 챌린지 설계서 v0.2 MVP 코드 기준 (DIT-10, ACT-11~14, SMK-10, OUT-10, RST-11~13)
export const challenges: Challenge[] = [
  { code: "DIT-10", title: "식단 사진 기록", category: "DIET", goal: "식단 사진 기록 · 주 3일", reason: "식습관이 LDL 관리의 기본이라 먼저 권해요", suggested: true },
  { code: "SMK-10", title: "금연 출석부", category: "SMOKING", goal: "금연 · 매일", reason: "흡연 중이라 금연을 함께 권해요", suggested: false },
  { code: "ACT-11", title: "집 유산소", category: "ACTIVITY", goal: "제자리 걷기 · 주 60분", reason: "평소 운동 시간이 권장(주 150분)보다 적다고 하셨어요", suggested: false },
  { code: "ACT-12", title: "집 근력", category: "ACTIVITY", goal: "스쿼트 · 주 1일", reason: "근력 운동은 주 2일 이상 권장돼요", suggested: false },
  { code: "OUT-10", title: "낮 햇볕 산책", category: "OUTDOOR", goal: "실외 · 낮 · 15분 이상", reason: "", suggested: false },
  { code: "RST-13", title: "수면 기록", category: "REST", goal: "잠든·일어난 시각 기록", reason: "", suggested: false },
];

export const weeklyRates: { week: string; rate: number | null }[] = [
  { week: "11/2", rate: 55 },
  { week: "11/9", rate: null }, // 미기록은 0%가 아니다 (REQ-DASH-005)
  { week: "11/16", rate: 72 },
  { week: "11/23", rate: 100 },
  { week: "이번 주", rate: null },
];

export const bpSeries: { date: string; sbp: number | null; dbp: number | null }[] = [
  { date: "11/21", sbp: null, dbp: null },
  { date: "11/23", sbp: 126, dbp: 80 },
  { date: "11/24", sbp: 128, dbp: 81 },
  { date: "11/27", sbp: 124, dbp: 79 },
  { date: "11/28", sbp: 126, dbp: 80 },
  { date: "11/30", sbp: null, dbp: null },
  { date: "12/1", sbp: 131, dbp: 82 },
  { date: "12/2", sbp: 129, dbp: 80 },
  { date: "12/3", sbp: 130, dbp: 81 },
];

export const records = {
  bp: { sbp: 130, dbp: 81 },
  waist_cm: 84,
  waist_delta: -1,
  mrs_total: 14, // MRS 11문항 × 0~4점 = 최대 44
  ldl: { value: 142, exam_date: "2026-06-12" },
  sleep: { slept: "23:10", woke: "06:40" },
};

export const marbles = [
  { kind: "유리구슬", count: 33, desc: "운동 한 판마다", color: "#5b8db8" },
  { kind: "사이다 구슬", count: 3, desc: "도시락 확인한 날", color: "#7fae5a" },
  { kind: "호박색 구슬", count: 2, desc: "개근 5일 · 정근 100일", color: "#d9822b" },
];
