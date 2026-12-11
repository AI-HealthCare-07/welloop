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

/** 생년월일 입력 범위 */
export const BIRTH_MIN = "1900-01-01";
/** YYYY-MM-DD 형식이고 달력에 있는 날짜인지 (1985-05-45, 2023-02-29 같은 값은 false) */
export function isRealDate(v: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
  if (!m) return false;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(y, mo - 1, d);
  return dt.getFullYear() === y && dt.getMonth() === mo - 1 && dt.getDate() === d;
}
/** 생년월일이 달력에 있는 날짜이고 1900-01-01~오늘 안인지 */
export function isValidBirth(v: string, today = todayKey()): boolean {
  return isRealDate(v) && v >= BIRTH_MIN && v <= today;
}
/** 숫자만 넣어도 YYYY-MM-DD로 맞춘다: "19850505" → "1985-05-05", 쓰는 중이면 "198505" → "1985-05".
 *  "1985.5.5"·"1985/05/05"·"1985년 5월 5일"처럼 구분자를 넣은 값은 월·일을 두 자리로 채운다. */
export function formatDateDigits(raw: string, pasted = false): string {
  // 점·빗금·"년월일"로 나눈 값만 구분자로 읽는다. 붙임표(-)는 이 칸이 넣는 글자라, 지우는 중인 "1985-05-0"을
  // "1985-05-00"으로 채우지 않도록 숫자 경로로 보낸다. 다만 한꺼번에 붙여 넣은 "1985-5-5"는 구분자로 읽는다 (#169 리뷰).
  const sep = pasted || /[^\d\s-]/.test(raw) ? /^\s*(\d{4})\D+(\d{1,2})\D+(\d{1,2})\D*$/.exec(raw) : null;
  if (sep) return `${sep[1]}-${sep[2].padStart(2, "0")}-${sep[3].padStart(2, "0")}`;
  const d = raw.replace(/\D/g, "").slice(0, 8);
  return d.slice(0, 4) + (d.length > 4 ? "-" + d.slice(4, 6) : "") + (d.length > 6 ? "-" + d.slice(6) : "");
}
