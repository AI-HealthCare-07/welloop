// 글자 크기 (설정 > 글자 크기). 기본은 "크게"(1.15배): 40~60대 사용자가 폰에서 1배를 작게 느껴 기본을 한 단계 올렸다 (멘토 피드백, 12/23).
// 배율은 --ui-scale로 글자 크기 토큰(--fs-*)과 rem에만 곱한다. 여백·카드·틀 너비는 그대로라 글이 커져도 레이아웃이 좁아지지 않는다.
// (예전에는 화면 틀에 CSS zoom 1.15를 기본으로 걸어 여백·고정 칸까지 함께 커지고 글 칸이 좁아졌다. #182)
//
// 어디에 저장하나
// - 서버 모드: 계정(users.font_size)에 저장한다. 어느 기기에서 로그인해도 같은 크기이고, 새 계정·기존 계정 모두 '크게'로 시작한다.
//   로그인 전 화면(소개·로그인·회원가입)은 늘 기본 '크게'. 로그인하면 계정 값으로, 로그아웃하면 다시 기본으로.
// - 가짜 데이터 모드(VITE_USE_MOCK 미설정): 계정이 없으니 지금처럼 이 브라우저에만 둔다.
import { USE_MOCK } from "../api/client";

export type FontSizeCode = "NORMAL" | "LARGE" | "XLARGE";
export const FONT_SCALES = [
  { value: "1", label: "보통", code: "NORMAL" },
  { value: "1.15", label: "크게", code: "LARGE" },
  { value: "1.3", label: "아주 크게", code: "XLARGE" },
] as const;
export type FontScale = (typeof FONT_SCALES)[number]["value"];
export const DEFAULT_FONT_SCALE: FontScale = "1.15";
// 가짜 데이터 모드에서만 쓴다. (예전 키 welloop.fontScale에는 앱을 열기만 해도 1.15가 저장돼 이어받지 않았다)
const KEY = "welloop.fontScale.v2";

const isScale = (v: unknown): v is FontScale => FONT_SCALES.some((s) => s.value === v);

/** 서버 값(users.font_size) → 화면 배율. 모르는 값·빈 값이면 기본 '크게' */
export const scaleFromCode = (code: string | null | undefined): FontScale =>
  FONT_SCALES.find((s) => s.code === code)?.value ?? DEFAULT_FONT_SCALE;
/** 화면 배율 → 서버 값 */
export const codeFromScale = (v: FontScale): FontSizeCode => FONT_SCALES.find((s) => s.value === v)!.code;

/** 앱을 열 때 쓸 값. 서버 모드는 로그인 전이라 기본값(로그인 뒤 hydrate가 계정 값으로 바꾼다), 가짜 데이터 모드는 이 브라우저에 고른 값 */
export function initialFontScale(): FontScale {
  if (!USE_MOCK) return DEFAULT_FONT_SCALE;
  try {
    const v = localStorage.getItem(KEY);
    if (isScale(v)) return v;
  } catch { /* 저장소를 못 쓰면 기본값 */ }
  return DEFAULT_FONT_SCALE;
}

/** 지금 화면에 적용된 값 (설정 화면이 처음 그릴 때) */
export function currentFontScale(): FontScale {
  const v = document.documentElement.style.getPropertyValue("--ui-scale").trim();
  return isScale(v) ? v : DEFAULT_FONT_SCALE;
}

/** 화면에만 적용한다. 저장하지 않는다. */
export function applyFontScale(v: FontScale) {
  document.documentElement.style.setProperty("--ui-scale", v);
}

/** 가짜 데이터 모드: 적용하고 이 브라우저에 저장한다 (서버 모드는 AppState sv.updateFontSize가 계정에 저장) */
export function saveLocalFontScale(v: FontScale) {
  applyFontScale(v);
  try { localStorage.setItem(KEY, v); } catch { /* 저장 못 해도 이번 화면에는 적용 */ }
}
