// 내 건강(대시보드)의 실측 추이 계산 (REQ-DASH-001·005, IN-063, DR-023).
// - 허리둘레는 실제 측정일 기준 실측값만 쓴다. 일상 기록(waistLog)과 검진(checkup.waist_cm)을 측정일로 비교해 최신값을 고른다.
//   과거 값은 현재 값으로 보지 않고, 화면에 측정일을 함께 적는다.
// - LDL-C·검진 혈압은 검사(검진)마다 하나. 새 검사를 넣어도 이전 검사는 checkup_history에 남는다 (REQ-LOG-003).
// - BMI는 키(IN-041)와 체중(IN-042·IN-063)으로 계산한 파생값이다. 판정·등급으로 쓰지 않는다 (SR-021 참고 기준).
import type { Assessment, Checkup, PracticeLogs } from "../types";
import { fromKey } from "./dates";

/** 날짜가 있는 검사만, 검사일 오름차순. 같은 날 검사가 여럿이면 앞(최신 등록)을 남긴다 */
export function datedCheckups(a: Pick<Assessment, "checkup" | "checkup_history">): (Checkup & { exam_date: string })[] {
  const all = [a.checkup, ...(a.checkup_history ?? [])].filter((c): c is Checkup & { exam_date: string } => !!c?.exam_date);
  const seen = new Set<string>();
  return all.filter((c) => (seen.has(c.exam_date) ? false : (seen.add(c.exam_date), true))).sort((x, y) => x.exam_date.localeCompare(y.exam_date));
}

export type Measured = { date: string | null; v: number; source: "log" | "checkup" | "initial" };

/** 측정일이 있는 허리둘레 전부 (오름차순). 같은 날 직접 잰 값과 검진값이 있으면 직접 잰 값을 쓴다 */
export function waistSeries(logs: PracticeLogs, a: Pick<Assessment, "checkup" | "checkup_history">): (Measured & { date: string })[] {
  const byDate = new Map<string, Measured & { date: string }>();
  for (const c of datedCheckups(a)) if (c.waist_cm != null) byDate.set(c.exam_date, { date: c.exam_date, v: c.waist_cm, source: "checkup" });
  for (const [d, v] of Object.entries(logs.waistLog ?? {})) byDate.set(d, { date: d, v, source: "log" });
  return [...byDate.values()].sort((x, y) => x.date.localeCompare(y.date));
}

/** 가장 최근에 잰 허리둘레와 그 전 측정. 측정일 없는 검진값은 다른 값이 하나도 없을 때만 쓴다 */
export function latestWaist(logs: PracticeLogs, a: Pick<Assessment, "checkup" | "checkup_history">): { now: Measured | null; prev: Measured | null } {
  const s = waistSeries(logs, a);
  if (s.length) return { now: s[s.length - 1], prev: s.length >= 2 ? s[s.length - 2] : null };
  const c = a.checkup;
  return { now: c?.waist_cm != null ? { date: null, v: c.waist_cm, source: "checkup" } : null, prev: null };
}

/** 가장 최근 체중: 일상 기록이 있으면 그 값, 없으면 초기 건강평가 체중(측정일 없음) */
export function latestWeight(logs: PracticeLogs, a: Pick<Assessment, "weight_kg">): Measured | null {
  const keys = Object.keys(logs.weightLog ?? {}).sort();
  if (keys.length) { const d = keys[keys.length - 1]; return { date: d, v: logs.weightLog![d], source: "log" }; }
  return a.weight_kg != null ? { date: null, v: a.weight_kg, source: "initial" } : null;
}

/** BMI = 체중(kg) / 키(m)². 소수 첫째 자리. 키나 체중이 없으면 null */
export function bmiOf(heightCm: number | null | undefined, weightKg: number | null | undefined): number | null {
  if (!heightCm || !weightKg || heightCm <= 0 || weightKg <= 0) return null;
  return Math.round((weightKg / (heightCm / 100) ** 2) * 10) / 10;
}

/** "2026-06-12" → "26.06.12" */
export const dotDate = (k: string) => k.slice(2).split("-").join(".");

/** 검사일부터 오늘까지 지난 기간 (REQ-DASH-001 경과 기간): "오늘 검사", "12일 전", "5개월 전", "1년 3개월 전" */
export function elapsedLabel(date: string, today: string): string {
  const a = fromKey(date), b = fromKey(today);
  const days = Math.round((b.getTime() - a.getTime()) / 86400000);
  if (days <= 0) return "오늘 검사";
  let months = (b.getFullYear() - a.getFullYear()) * 12 + (b.getMonth() - a.getMonth());
  if (b.getDate() < a.getDate()) months -= 1;
  if (months < 1) return `${days}일 전`;
  if (months < 12) return `${months}개월 전`;
  const y = Math.floor(months / 12), m = months % 12;
  return m ? `${y}년 ${m}개월 전` : `${y}년 전`;
}
