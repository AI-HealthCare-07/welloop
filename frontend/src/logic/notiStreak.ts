// 주간 달성률·4단계 표시·연속 주 (챌린지 설계서 v0.3 6.2~6.4, REQ-GAME-001, REQ-NOTI-004).
// 아무 주(월~일)나 계산할 수 있게 logic/challenges.ts의 weeklyProgress(이번 주 전용)와 같은 규칙을 주 단위로 옮겼다.
// 프로토타입은 단계 조정·주 중간 시작 일할 조정이 없어 1단계 목표로 계산한다. 백엔드 판정이 붙으면 그 값으로 바꾼다.
import { challenges } from "../mocks/data";
import type { Challenge, PracticeLogs } from "../types";
import { dietDayRate, roundsOnDay } from "./challenges";
import { addDays, todayKey, weekKeys } from "./dates";

type Code = Challenge["code"];

function exerciseMinutes(logs: PracticeLogs, day: string, code: Code): number {
  const rounds = logs.rounds[day]?.[code] ?? 0;
  const kind = code === "ACT-11" ? "AEROBIC" : code === "ACT-12" ? "STRENGTH" : "SEATED";
  const manual = (logs.manualExercise[day] ?? []).filter((m) => m.kind === kind && m.minutes >= 10).reduce((s, m) => s + m.minutes, 0);
  return rounds + manual;
}

/** 챌린지 주간 달성률 0~1. 미집계는 null (0%가 아님, REQ-DASH-005) */
export function weekRate(code: Code, logs: PracticeLogs, week: string[]): number | null {
  const c = challenges.find((x) => x.code === code)!;
  const target = c.levels?.[0] ?? null;
  if (code === "SMK-10") {
    // STREAK: 지킨 날 ÷ 기록한 날, 기록한 날 3일 미만이면 미집계 (설계서 6.2 제안)
    const rec = week.filter((d) => logs.smoking[d]);
    if (rec.length < 3) return null;
    return rec.filter((d) => logs.smoking[d] === "NO_SMOKE").length / rec.length;
  }
  if (code === "DIT-10") {
    const rates = week.map((d) => dietDayRate(logs.diet[d])).filter((r): r is number => r != null);
    return rates.length ? Math.min(rates.reduce((s, r) => s + r, 0) / target!, 1) : null;
  }
  if (c.type === "WEEKLY_TOTAL") {
    const min = week.reduce((s, d) => s + exerciseMinutes(logs, d, code), 0);
    return min ? Math.min(min / target!, 1) : null;
  }
  const days = week.filter((d) => exerciseMinutes(logs, d, code) > 0).length;
  return days ? Math.min(days / target!, 1) : null;
}

/** 전체 주간 달성률 = 진행 중 챌린지 달성률 평균 (미집계 제외). 모두 미집계면 null */
export function overallWeekRate(codes: Code[], logs: PracticeLogs, week: string[]): number | null {
  const rates = codes.map((c) => weekRate(c, logs, week)).filter((r): r is number => r != null);
  return rates.length ? rates.reduce((s, r) => s + r, 0) / rates.length : null;
}

/** 주 끝 4단계 표시 (설계서 6.3). 빨간색·"실패"는 쓰지 않는다. */
export function weekStage(rate: number | null): string {
  if (rate == null) return "이번 주 기록이 없어요";
  if (rate >= 1) return "달성";
  if (rate >= 0.6) return "거의 달성";
  if (rate > 0) return "시작함";
  return "쉬어 간 주";
}

/** 그 주에 챌린지·운동 기록이 하나라도 있는 날 수 */
export function recordedDays(logs: PracticeLogs, week: string[]): number {
  return week.filter((d) => hasAnyRecord(logs, d)).length;
}

export function hasAnyRecord(logs: PracticeLogs, d: string): boolean {
  return roundsOnDay(logs, d) > 0 || (logs.manualExercise[d]?.length ?? 0) > 0 || !!logs.diet[d]?.done || !!logs.smoking[d];
}

export const lastWeek = (base = todayKey()) => weekKeys(addDays(base, -7));

/**
 * day(YYYY-MM-DD)보다 앞선 날에 남긴 기록이 하나라도 있는지.
 * 막 가입한 사용자에게 지난주 요약 알림이나 예시 주간 달성률(목업)을 보여 주지 않으려고 쓴다 (2026-12-14 시연 흐름 점검).
 */
export function hasHistoryBefore(logs: PracticeLogs, day: string): boolean {
  const byDay = [logs.rounds, logs.manualExercise, logs.diet, logs.smoking, logs.homeBp, logs.meals, logs.waistLog];
  return byDay.some((m) => !!m && Object.keys(m).some((k) => k < day));
}

/**
 * 연속 주 (설계서 6.4, REQ-GAME-001): 전체 주간 달성률 60% 이상인 주가 이어진 횟수.
 * 이번 주는 진행 중이라 60%를 넘었을 때만 더하고, 아직이면 지난주부터 센다.
 * 미집계 주·60% 미만 주에서 멈춘다. best는 최근 26주 안 최고 기록.
 */
export function weekStreak(codes: Code[], logs: PracticeLogs, base = todayKey()): { current: number; best: number } {
  const ok = (w: string[]) => { const r = overallWeekRate(codes, logs, w); return r != null && r >= 0.6; };
  const thisWeek = weekKeys(base);
  let current = ok(thisWeek) ? 1 : 0;
  let k = addDays(thisWeek[0], -7);
  while (ok(weekKeys(k))) { current++; k = addDays(k, -7); }
  let best = 0, run = 0;
  for (let i = 26; i >= 0; i--) {
    if (ok(weekKeys(addDays(thisWeek[0], -7 * i)))) { run++; best = Math.max(best, run); } else run = 0;
  }
  return { current, best: Math.max(best, current) };
}
