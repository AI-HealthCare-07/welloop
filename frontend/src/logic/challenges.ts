// 챌린지 추천·잠금·주간 진행·구슬 계산 (챌린지 설계서 v0.3 4장, 6장).
// 백엔드(은지님 판정 로직) 연결 전 화면 확인용이다. AI 예측값·SHAP은 쓰지 않는다 (REQ-CHAL-001, 설계서 원칙 8).
import { challenges } from "../mocks/data";
import type { Assessment, Challenge, PracticeLogs, Profile } from "../types";
import { addDays, todayKey, weekKeys } from "./dates";

export type Code = Challenge["code"];

export interface ChallengeView extends Challenge {
  reason: string | null; // 사용자가 입력한 사실로만 쓴 추천 이유
  recommended: boolean; // "함께 해 볼까요?" 표시
  preselect: boolean; // 처음에 미리 골라 둠 (DIT-10만)
  locked: string | null; // 잠금 사유. null이면 고를 수 있음
  lockKind?: "RESTRICTION" | "BP"; // 운동 허용 범위(멈춤) / 혈압 안전 제한(잠시 쉼)
}

// 운동 허용 범위(IN-048)별로 할 수 있는 집 운동 (설계서 4.3, 5.2.3)
const allowedByRestriction: Record<Assessment["exercise_restriction"], Code[]> = {
  NONE: ["ACT-11", "ACT-12", "ACT-13"],
  WALK_ONLY: ["ACT-11", "ACT-13"],
  SEATED_ONLY: ["ACT-13"],
  PROHIBITED: [],
  UNKNOWN: [],
};

/**
 * 혈압 구간 (SR-035 세부, 요구사항 #148 개정 2026-12-10). 이완기를 모르면 수축기만 본다.
 * 극심한 구간을 먼저 보고, 나머지는 챌린지를 제한하는 구간(매우 높음·저혈압)부터 본다.
 * - EXTREME_HIGH 수축기 ≥220 · EXTREME_LOW 수축기 <80: 지금 잰 값이면 바로 119, 응급 제한
 * - VERY_HIGH 수축기 >180 또는 이완기 >120 · LOW 수축기 <90 또는 이완기 <60: 처음 잰 값부터 집 운동 일시 제한
 * - HIGH 수축기 ≥160 또는 이완기 ≥100 · ELEVATED 수축기 ≥135 또는 이완기 ≥85: 다시 재기·무리한 활동 자제 안내, 제한 없음
 * - NORMAL 수축기 90~134 및 이완기 60~84
 * 고·저혈압 동시 충족(수축기 ≥135 및 이완기 <60, 수축기 <90 및 이완기 ≥85)은 7개 구간과 따로 본다 (요구사항 #179, 2026-12-11).
 * - MIXED 일반 동시 충족(예: 150/55): 입력값 확인·다시 재기 안내, 지속되면 진료 권고. 새로 제한하지도, 걸린 제한을 풀지도 않는다
 * - MIXED_EXTREME_HIGH 수축기 ≥220 및 이완기 <60: 바로 119가 아니라 일시 제한 + 증상 먼저 확인(있으면 119, 없으면 다시 재기)
 * - 매우 높은 혈압이 섞인 동시 충족(예: 190/55)은 VERY_HIGH 그대로
 * 수축기 ≤ 이완기(칸 바뀜)는 입력 오류라 판정하지 않는다(null). 고친 값으로 판정한다 (#179).
 */
export type BpBandKind = "EXTREME_HIGH" | "MIXED_EXTREME_HIGH" | "VERY_HIGH" | "HIGH" | "ELEVATED" | "MIXED" | "NORMAL" | "LOW" | "EXTREME_LOW";

/** 구간 경계 (mmHg). 혈압 구간 막대(components/bpViz.tsx BP_ZONES)와 같은 값이다. 바꾸면 두 곳을 같이 고친다.
 *  low: 이 값 미만이면 저혈압 · elevated/high: 이 값 이상 · veryHigh: 이 값 초과 · extremeHigh: 이상 · extremeLow: 미만 */
export const BP_BOUNDS = {
  sbp: { extremeLow: 80, low: 90, elevated: 135, high: 160, veryHigh: 180, extremeHigh: 220 },
  dbp: { low: 60, elevated: 85, high: 100, veryHigh: 120 },
} as const;

/** 고·저혈압 동시 충족 (수축기 ≥135 및 이완기 <60, 또는 수축기 <90 및 이완기 ≥85). 수축기 > 이완기일 때만 본다 (#179) */
export function bpMixed(sbp: number | null | undefined, dbp: number | null | undefined): boolean {
  if (sbp == null || dbp == null || sbp <= dbp) return false;
  const S = BP_BOUNDS.sbp, D = BP_BOUNDS.dbp;
  return (sbp >= S.elevated && dbp < D.low) || (sbp < S.low && dbp >= D.elevated);
}

export function bpBand(sbp: number | null | undefined, dbp?: number | null): BpBandKind | null {
  if (sbp == null && dbp == null) return null;
  if (sbp != null && dbp != null && sbp <= dbp) return null; // 칸 바뀜: 입력 오류로만 안내 (#179)
  const S = BP_BOUNDS.sbp, D = BP_BOUNDS.dbp;
  const lowDbp = dbp != null && dbp < D.low;
  if (sbp != null && sbp >= S.extremeHigh) return lowDbp ? "MIXED_EXTREME_HIGH" : "EXTREME_HIGH";
  if (sbp != null && sbp < S.extremeLow) return "EXTREME_LOW";
  if ((sbp != null && sbp > S.veryHigh) || (dbp != null && dbp > D.veryHigh)) return "VERY_HIGH";
  if (bpMixed(sbp, dbp)) return "MIXED";
  if ((sbp != null && sbp < S.low) || (dbp != null && dbp < D.low)) return "LOW";
  if ((sbp != null && sbp >= S.high) || (dbp != null && dbp >= D.high)) return "HIGH";
  if ((sbp != null && sbp >= S.elevated) || (dbp != null && dbp >= D.elevated)) return "ELEVATED";
  return "NORMAL";
}

/** 지금 잰 값이면 바로 119인 구간 */
export const bpBandExtreme = (b: BpBandKind | null) => b === "EXTREME_HIGH" || b === "EXTREME_LOW";

/** 챌린지를 제한하는 구간이면 제한 사유(높은 쪽 HIGH / 낮은 쪽 LOW), 아니면 null */
export function bpBandSide(b: BpBandKind | null): "HIGH" | "LOW" | null {
  if (b === "EXTREME_HIGH" || b === "MIXED_EXTREME_HIGH" || b === "VERY_HIGH") return "HIGH";
  if (b === "EXTREME_LOW" || b === "LOW") return "LOW";
  return null;
}

/** 오늘 잰 가정혈압이 제한 없는 높은 구간(높은 혈압·일반 고혈압)이면 그 구간. 집 운동 시작 화면의 "무리하지 말고" 안내용 */
export function todayMildHighBand(logs?: PracticeLogs, today?: string): "HIGH" | "ELEVATED" | null {
  const bp = latestHomeBp(logs);
  if (!bp || (today && bp.date !== today)) return null;
  if ((logs?.bpTiming?.[bp.date] ?? "NOW") === "DAYS_3_PLUS") return null;
  const b = bpBand(bp.sbp, bp.dbp);
  return b === "HIGH" || b === "ELEVATED" ? b : null;
}

/** 가장 최근(실제 측정일 기준) 가정혈압 기록 */
export function latestHomeBp(logs?: PracticeLogs): { date: string; sbp: number; dbp: number; at: string } | null {
  const bp = logs?.homeBp;
  if (!bp) return null;
  const keys = Object.keys(bp).sort();
  if (!keys.length) return null;
  const k = keys[keys.length - 1];
  return { date: k, ...bp[k] };
}

export type BpHoldReason = "HIGH" | "LOW" | "EMERGENCY" | "CHECKUP";

/**
 * 혈압 안전 제한 상태 (REQ-CHAL-002, SR-035, §3.5).
 * - 이상 혈압·응급 의심 답을 남기면 logs.bpHold에 저장하고, 다음 날이 되어도 저절로 풀지 않는다.
 * - HIGH·LOW(비응급): 나중에 "방금" 다시 잰 혈압이 제한 구간을 벗어나면 풀린다. 재측정으로만 푼다 (#179, ERD REMEASURE_NORMAL).
 * - EMERGENCY: 의료진 재개 확인 표시로만 풀린다 (기준 안 혈압 한 번으로 재개를 보장하지 않음, CLINICIAN_CONFIRMED).
 * - 검진 혈압은 검진일과 관계없이 그 수치만으로 제한하지 않는다. 지금 다시 재도록 안내하고, 다시 잰 가정혈압에
 *   SR-035 구간별 대응을 적용한다 (요구사항 담당 확인 2026-12-10). "CHECKUP" 사유는 서버가 아직 보낼 수 있어 타입에 남긴다.
 */
export function bpHoldInfo(_a: Assessment, logs?: PracticeLogs): { reason: BpHoldReason; since: string | null } | null {
  return logs?.bpHold ? { reason: logs.bpHold.reason, since: logs.bpHold.since } : null;
}

/** 혈압 안전 제한 중이면 몸을 움직이는 챌린지를 잠근다 (설계서 4.3, SR-035). */
export function bpSafetyHold(a: Assessment, logs?: PracticeLogs): boolean {
  return bpHoldInfo(a, logs) != null;
}

export function bpHoldLockText(reason: BpHoldReason): string {
  return reason === "EMERGENCY"
    ? "응급 의심 증상을 알려 주셔서 몸을 움직이는 챌린지는 쉬어요"
    : "혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요";
}

/** 추천 이유. 서버 REASON_BY_CODE(app/services/challenge_rules.py)와 같은 문구를 코드별 표로 둔다 (#258 리뷰).
 *  Record<Code, …>라 챌린지가 늘면 이유를 적기 전까지 타입 검사가 막아, 다른 운동의 문구가 잘못 붙지 않는다.
 *  제자리 걷기만 유산소라 주 150분에 들어가고, 의자·팔 들기는 근력 운동이라 일수로 센다 (설계서 v0.3 5.2, 12.7) */
const REASON_BY_CODE: Record<Code, string> = {
  "DIT-10": "식습관이 LDL 관리의 기본이라 먼저 권해요",
  "SMK-10": "흡연 중이라 금연을 함께 권해요",
  "ACT-11": "권장 운동량(주 150분)을 조금씩 채워요",
  "ACT-12": "근력 운동은 차차 주 2일 이상으로 늘려요",
  "ACT-13": "앉아서 할 수 있는 가벼운 운동이에요",
};

export function recommend(a: Assessment, p: Profile, logs?: PracticeLogs): ChallengeView[] {
  const allowed = allowedByRestriction[a.exercise_restriction];
  const noExercise = allowed.length === 0;
  // 평소 운동 습관은 묻지 않는다(TBD-012). 허용 범위 안에서 먼저 권할 운동 (설계서 v0.3 4.2 R-ACT 표)
  const firstAct: Partial<Record<Assessment["exercise_restriction"], Code[]>> = {
    NONE: ["ACT-11", "ACT-12"],
    WALK_ONLY: ["ACT-11", "ACT-13"],
    SEATED_ONLY: ["ACT-13"],
  };
  const suggested = firstAct[a.exercise_restriction] ?? [];
  const waist = a.checkup?.waist_cm;
  const centralObesity = waist != null && waist >= (p.sex === "FEMALE" ? 85 : 90); // 실측만 (DR-023)

  const views: ChallengeView[] = [];
  for (const c of challenges) {
    if (c.code === "DIT-10") {
      views.push({ ...c, reason: REASON_BY_CODE[c.code], recommended: true, preselect: true, locked: null });
    } else if (c.code === "SMK-10") {
      if (!a.smoking) continue; // 흡연자에게만 보임. 금연 의향은 시작 화면에서 묻는다 (설계서 v0.3 4.1 ②, 5.3)
      views.push({ ...c, reason: REASON_BY_CODE[c.code], recommended: true, preselect: false, locked: null });
    } else {
      let locked: string | null = null;
      let lockKind: ChallengeView["lockKind"];
      if (noExercise) { locked = "운동 범위를 의료진과 상의해 보세요"; lockKind = "RESTRICTION"; }
      else if (!allowed.includes(c.code)) { locked = "의료진과 상의 후 이용할 수 있어요"; lockKind = "RESTRICTION"; }
      else {
        const hold = bpHoldInfo(a, logs);
        if (hold) { locked = bpHoldLockText(hold.reason); lockKind = "BP"; }
      }
      views.push({
        ...c,
        reason: locked ? null : REASON_BY_CODE[c.code],
        recommended: !locked && suggested.includes(c.code),
        preselect: false,
        locked,
        lockKind,
      });
    }
  }

  // 정렬: ① DIT-10 ② SMK-10 ③ 집 운동 (복부비만이면 ACT-11 먼저). 잠긴 것은 뒤로.
  const rank = (v: ChallengeView) => {
    if (v.locked) return 100 + challenges.indexOf(v);
    if (v.code === "DIT-10") return 0;
    if (v.code === "SMK-10") return 1;
    if (v.code === "ACT-11" && centralObesity) return 2;
    return 3 + challenges.indexOf(v);
  };
  return views.sort((x, y) => rank(x) - rank(y));
}

/** 하루 식단 달성률 = 지켰어요 ÷ 5개 항목 (설계서 6.2) */
export function dietDayRate(day: PracticeLogs["diet"][string] | undefined): number | null {
  if (!day?.done) return null;
  return Object.values(day.items).filter((v) => v === true).length / 5;
}

function exerciseMinutes(logs: PracticeLogs, day: string, code: Code): number {
  const rounds = logs.rounds[day]?.[code] ?? 0;
  const kind = code === "ACT-11" ? "AEROBIC" : code === "ACT-12" ? "STRENGTH" : "SEATED";
  const manual = (logs.manualExercise[day] ?? []).filter((m) => m.kind === kind && m.minutes >= 10).reduce((s, m) => s + m.minutes, 0);
  return rounds + manual; // 1판 = 1분. 직접 입력은 10분 이상만 (설계서 5.2)
}

/**
 * 금연 개근(연속)·정근(누적) (REQ-CHAL-006, 설계서 v0.3 5.3).
 * 기록 수정 허용 기간은 당일·전날(TBD-013 제안)이라, 오늘·어제가 비어 있으면 아직 남길 수 있으므로 연속을 유지한다.
 * 그 전날까지 비어 있으면 실패가 아니라 "기록 없음"으로 연속이 멈춘다. 피운 날도 연속이 멈춘다("다시 시작해요").
 */
export function smokingStreak(logs: PracticeLogs, today = todayKey()): { streak: number; total: number } {
  let streak = 0;
  let k = today;
  // 허용 기간(오늘·어제) 안의 빈칸은 건너뛴다
  for (let i = 0; i < 2 && !logs.smoking[k]; i++) k = addDays(k, -1);
  while (logs.smoking[k] === "NO_SMOKE") { streak++; k = addDays(k, -1); }
  const total = Object.values(logs.smoking).filter((v) => v === "NO_SMOKE").length;
  return { streak, total };
}

export interface WeeklyProgress { value: number; target: number | null; rate: number | null; label: string }

/** 이번 주 진행 (1단계 목표 기준). 기록이 하나도 없으면 rate는 null (0%가 아님, REQ-DASH-005) */
export function weeklyProgress(code: Code, logs: PracticeLogs): WeeklyProgress {
  const c = challenges.find((x) => x.code === code)!;
  const week = weekKeys();
  const target = c.levels?.[0] ?? null;
  if (code === "SMK-10") {
    const { streak, total } = smokingStreak(logs);
    return { value: streak, target: null, rate: null, label: `개근 ${streak}일째 · 정근 ${total}일` };
  }
  if (code === "DIT-10") {
    const rates = week.map((d) => dietDayRate(logs.diet[d])).filter((r): r is number => r != null);
    if (!rates.length) return { value: 0, target, rate: null, label: `이번 주 기록이 없어요 · 목표 주 ${target}일` };
    const rate = Math.min(rates.reduce((s, r) => s + r, 0) / target!, 1);
    return { value: rates.length, target, rate, label: `${rates.length}일 기록 · 목표 주 ${target}일` };
  }
  if (c.type === "WEEKLY_TOTAL") {
    const min = week.reduce((s, d) => s + exerciseMinutes(logs, d, code), 0);
    if (!min) return { value: 0, target, rate: null, label: `이번 주 기록이 없어요 · 목표 주 ${target}분` };
    return { value: min, target, rate: Math.min(min / target!, 1), label: `${min}분 / 주 ${target}분` };
  }
  const days = week.filter((d) => exerciseMinutes(logs, d, code) > 0).length;
  if (!days) return { value: 0, target, rate: null, label: `이번 주 기록이 없어요 · 목표 주 ${target}일` };
  return { value: days, target, rate: Math.min(days / target!, 1), label: `${days}일 / 주 ${target}일` };
}

/**
 * 유리구슬 하루 상한 (설계서 v0.3 6.6): 집 운동 3개(ACT-11~13) 합산, 현재 ACT-11 단계 주간 목표 ÷ 5일.
 * 1단계 12개 · 2단계 20개 · 3단계 30개. ACT-11을 하지 않아도 12개. 프로토타입은 단계 조정이 없어 1단계로 계산한다.
 */
export function glassDailyCap(act11Level: 1 | 2 | 3 = 1): number {
  const levels = challenges.find((x) => x.code === "ACT-11")!.levels!;
  return Math.floor(levels[act11Level - 1] / 5);
}

/** 그날 게임에서 끝낸 판 수 (3개 게임 합산). 직접 입력은 넣지 않는다. */
export function roundsOnDay(logs: PracticeLogs, day: string): number {
  return Object.values(logs.rounds[day] ?? {}).reduce((s: number, n) => s + (n ?? 0), 0);
}

/** 구슬 (설계서 6.6). 실천 기록에서만 계산하고, 모은 구슬 수는 줄지 않는다. */
export function marbleCounts(logs: PracticeLogs) {
  const cap = glassDailyCap();
  // 유리구슬: 게임 1분 한 판마다 1개, 하루 상한까지. 운동 기록 직접 입력은 구슬 없음(챌린지 달성에는 반영)
  let glass = 0;
  for (const day of Object.keys(logs.rounds)) glass += Math.min(roundsOnDay(logs, day), cap);
  const cider = Object.values(logs.diet).filter((d) => d.done).length;

  // 호박색: 개근 5·10·15…일째마다 1개 + 정근 100·200…일째마다 1개
  let amber = 0, run = 0, total = 0;
  const keys = Object.keys(logs.smoking).sort();
  let prev: string | null = null;
  for (const k of keys) {
    if (prev && addDays(prev, 1) !== k) run = 0; // 기록 없는 날로 끊김
    if (logs.smoking[k] === "NO_SMOKE") {
      run++; total++;
      if (run % 5 === 0) amber++;
      if (total % 100 === 0) amber++;
    } else run = 0;
    prev = k;
  }
  return { glass, cider, amber, total: glass + cider + amber };
}
