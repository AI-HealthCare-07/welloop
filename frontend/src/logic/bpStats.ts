// 가정혈압 하루·주간 통계 (챌린지 설계서 v0.3 8장 G9 표 5, REQ-LOG-002, REQ-DASH-001, #275 후속).
// - 같은 날 여러 번 잰 값은 모두 보관하고(homeBpAll), 그래프에는 그날 측정값들의 평균을 한 점으로 그린다.
// - 주간 평균: 한 주(월~일)에 잰 날이 5일 이상일 때만, 그 주 첫 측정일 값은 빼고 나머지 날의 모든 측정값 평균.
//   다시 잰 값도 넣는다("잰 값은 고르지 말고 모두 기록"). 검진 혈압은 넣지 않는다(IN-064).
// - 서버 대시보드(app/services/dashboard_service.py _bp_weekly)와 같은 기준이다. 바꾸면 두 곳을 같이 고친다.
import type { BpReading, PracticeLogs } from "../types";
import { todayKey } from "./dates";

/** 주간 평균을 내는 최소 측정일 수 (첫날 포함해서 센다) */
export const BP_WEEK_MIN_DAYS = 5;

/** 그날 잰 가정혈압 전부 (시간순). 목록이 없던 예전 데이터는 그날 마지막 값 하나로 본다 */
export function dayReadings(logs: PracticeLogs | undefined, day: string): BpReading[] {
  const all = logs?.homeBpAll?.[day];
  if (all && all.length) return all;
  const last = logs?.homeBp?.[day];
  return last ? [last] : [];
}

const mean = (xs: number[]) => Math.round(xs.reduce((s, v) => s + v, 0) / xs.length);

/** 측정값들의 평균 (반올림 정수). 없으면 null */
export function averageBp(readings: BpReading[]): { sbp: number; dbp: number } | null {
  if (!readings.length) return null;
  return { sbp: mean(readings.map((r) => r.sbp)), dbp: mean(readings.map((r) => r.dbp)) };
}

export interface WeeklyBp {
  /** 이번 주(오늘까지) 잰 날 수 */
  measuredDays: number;
  /** 평균에 쓴 날 수 (첫 측정일 뺌) */
  usedDays: number;
  /** 평균까지 더 재야 하는 날 수 */
  need: number;
  /** 평균에 쓴 측정값 개수 */
  count: number;
  avg: { sbp: number; dbp: number } | null;
}

/** 한 주(days: 월~일 날짜 키) 가정혈압 평균. 오늘 이후 날짜는 보지 않는다 */
export function weeklyHomeBp(logs: PracticeLogs | undefined, days: string[], today = todayKey()): WeeklyBp {
  const measured = days.filter((d) => d <= today && dayReadings(logs, d).length > 0).sort();
  const need = Math.max(0, BP_WEEK_MIN_DAYS - measured.length);
  if (need > 0) return { measuredDays: measured.length, usedDays: 0, need, count: 0, avg: null };
  const used = measured.slice(1); // 그 주 첫 측정일은 뺀다 (G9)
  const readings = used.flatMap((d) => dayReadings(logs, d));
  return { measuredDays: measured.length, usedDays: used.length, need: 0, count: readings.length, avg: averageBp(readings) };
}
