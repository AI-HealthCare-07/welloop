// 입력값 검증 (§3.6 추가 입력값 검증, IN-031·033·041·042, §2 분기표 '입력 오류').
// 범위는 데이터 품질용 자체 기준이며 임상 정상 범위가 아니다. 오타 재확인 구간은 사용자가 확인해야 저장한다.
import type { Checkup } from "../types";
import { fromKey, todayKey } from "./dates";

export type Check = { level: "ok" | "confirm" | "reject"; msg?: string };

interface Range { ok: [number, number]; confirm: [number, number]; unit: string; integer?: boolean; name: string }

const RANGES = {
  ldl: { name: "LDL 콜레스테롤", ok: [20, 300], confirm: [1, 1000], unit: "mg/dL", integer: true },
  height: { name: "키", ok: [130, 210], confirm: [50, 250], unit: "cm" },
  weight: { name: "체중", ok: [35, 150], confirm: [20, 300], unit: "kg" },
  waist: { name: "허리둘레", ok: [55, 130], confirm: [40, 200], unit: "cm" },
  // 혈압은 TBD-021 결정분(SBP 일반 70~250, 재확인 50~69·251~300)
  sbp: { name: "수축기 혈압", ok: [70, 250], confirm: [50, 300], unit: "mmHg", integer: true },
} satisfies Record<string, Range>;

/** 문자열 입력을 숫자로. 빈칸은 null, 숫자가 아니면 NaN */
export function parseNum(v: string): number | null {
  const t = v.trim();
  if (!t) return null;
  return /^-?\d+(\.\d+)?$/.test(t) ? Number(t) : NaN;
}

export function checkRange(kind: keyof typeof RANGES, v: number | null): Check {
  if (v == null) return { level: "ok" };
  const r: Range = RANGES[kind];
  if (Number.isNaN(v)) return { level: "reject", msg: `${r.name}는 숫자로 적어 주세요.` };
  if (r.integer && !Number.isInteger(v)) return { level: "reject", msg: `${r.name}는 정수(${r.unit})로 적어 주세요.` };
  if (!r.integer && Math.abs(Math.round(v * 10) - v * 10) > 1e-9) return { level: "reject", msg: `${r.name}는 소수 첫째 자리까지 적어 주세요.` };
  if (v < r.confirm[0] || v > r.confirm[1]) return { level: "reject", msg: `${r.name} ${v} ${r.unit}는 입력할 수 없는 값이에요. 단위와 숫자를 확인해 주세요.` };
  if (v < r.ok[0] || v > r.ok[1]) return { level: "confirm", msg: `${r.name} ${v} ${r.unit}가 맞나요? 흔하지 않은 값이라 한 번 더 확인해 주세요.` };
  return { level: "ok" };
}

/** BMI·허리/키 교차 확인 (결측이면 생략) */
export function checkBody(height: number | null, weight: number | null, waist?: number | null): Check {
  if (height && weight && !Number.isNaN(height) && !Number.isNaN(weight)) {
    const bmi = weight / (height / 100) ** 2;
    if (bmi < 13 || bmi > 50) return { level: "confirm", msg: "키와 체중을 한 번 더 확인해 주세요. 두 값이 서로 잘 맞지 않아 보여요." };
  }
  if (height && waist && !Number.isNaN(height) && !Number.isNaN(waist) && waist > height * 0.8) {
    return { level: "confirm", msg: "허리둘레와 키를 한 번 더 확인해 주세요." };
  }
  return { level: "ok" };
}

/** 검사일: LDL-C를 넣으면 필수, 미래 불가, 신규 입력은 최근 2년 (IN-033, §3.6) */
export function checkExamDate(ldl: number | null, date: string | null, isNew = true): Check {
  if (ldl == null) return { level: "ok" };
  if (!date) return { level: "reject", msg: "LDL 콜레스테롤을 넣으면 검사일도 꼭 넣어 주세요." };
  const today = todayKey();
  if (date > today) return { level: "reject", msg: "검사일이 오늘보다 뒤예요. 날짜를 확인해 주세요." };
  if (isNew) {
    const limit = fromKey(today);
    limit.setFullYear(limit.getFullYear() - 2);
    if (fromKey(date) < limit) return { level: "reject", msg: "새로 넣는 검사 결과는 최근 2년 안의 검사만 넣을 수 있어요." };
  }
  return { level: "ok" };
}

/** 여러 검사 중 가장 나쁜 결과 하나와 확인이 필요한 메시지 목록 */
export function summarize(checks: Check[]): { reject: string[]; confirm: string[] } {
  return {
    reject: checks.filter((c) => c.level === "reject").map((c) => c.msg!),
    confirm: checks.filter((c) => c.level === "confirm").map((c) => c.msg!),
  };
}

/** 새 검사를 저장할 때 이전 검사를 이력으로 남긴다 (REQ-LOG-003). 같은 검사일이면 고친 것으로 보고 덮어쓴다. */
export function withHistory(prev: Checkup | null, history: Checkup[] | undefined, next: Checkup): Checkup[] {
  const h = history ?? [];
  if (!prev || prev.ldl == null || !prev.exam_date || prev.exam_date === next.exam_date) return h;
  return [prev, ...h.filter((x) => x.exam_date !== prev.exam_date)];
}
