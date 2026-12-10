// 날짜 키는 기기 현지 시각 기준 YYYY-MM-DD. 주는 월요일~일요일 (설계서 5장 "표 읽는 법").
const pad = (n: number) => String(n).padStart(2, "0");

export function toKey(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function todayKey(): string {
  return toKey(new Date());
}

export function fromKey(k: string): Date {
  const [y, m, d] = k.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function addDays(k: string, n: number): string {
  const d = fromKey(k);
  d.setDate(d.getDate() + n);
  return toKey(d);
}

/** 이번 주(월~일) 날짜 키 7개 */
export function weekKeys(base = todayKey()): string[] {
  const d = fromKey(base);
  const mondayOffset = (d.getDay() + 6) % 7;
  const monday = addDays(base, -mondayOffset);
  return Array.from({ length: 7 }, (_, i) => addDays(monday, i));
}

export function shortLabel(k: string): string {
  const d = fromKey(k);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

export function ageOn(birth: string, today = new Date()): number {
  const b = new Date(birth);
  let age = today.getFullYear() - b.getFullYear();
  const m = today.getMonth() - b.getMonth();
  if (m < 0 || (m === 0 && today.getDate() < b.getDate())) age--;
  return age;
}

/** 생년월일 입력 범위. max를 주면 브라우저 날짜 칸이 연도를 4자리로 막는다 (5자리 연도 입력 방지) */
export const BIRTH_MIN = "1900-01-01";
/** 생년월일이 YYYY-MM-DD 형식이고 1900-01-01~오늘 안인지 */
export function isValidBirth(v: string, today = todayKey()): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(v) && v >= BIRTH_MIN && v <= today;
}
