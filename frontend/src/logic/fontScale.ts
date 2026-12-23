// 글자 크기 (설정 > 글자 크기). 기본은 "크게"(1.15배): 40~60대 사용자가 폰에서 1배를 작게 느껴 기본을 한 단계 올렸다 (멘토 피드백, 12/23).
// 배율은 --ui-scale로 글자 크기 토큰(--fs-*)과 rem에만 곱한다. 여백·카드·틀 너비는 그대로라 글이 커져도 레이아웃이 좁아지지 않는다.
// (예전에는 화면 틀에 CSS zoom 1.15를 기본으로 걸어 여백·고정 칸까지 함께 커지고 글 칸이 좁아졌다. #182)
// 기기별 설정이라 서버에 저장하지 않고 이 브라우저에만 둔다.
export const FONT_SCALES = [
  { value: "1", label: "보통" },
  { value: "1.15", label: "크게" },
  { value: "1.3", label: "아주 크게" },
] as const;
export type FontScale = (typeof FONT_SCALES)[number]["value"];
export const DEFAULT_FONT_SCALE: FontScale = "1.15";
// 키를 바꾼 이유: 예전 키(welloop.fontScale)에는 앱을 열기만 해도 기본값 1.15가 저장됐다. 사용자가 고른 값이 아니므로 이어받지 않는다.
const KEY = "welloop.fontScale.v2";

export function loadFontScale(): FontScale {
  try {
    const v = localStorage.getItem(KEY);
    if (FONT_SCALES.some((s) => s.value === v)) return v as FontScale;
  } catch { /* 저장소를 못 쓰면 기본값 */ }
  return DEFAULT_FONT_SCALE;
}

/** 화면에만 적용한다 (앱 시작 시). 저장하지 않는다. */
export function applyFontScale(v: FontScale) {
  document.documentElement.style.setProperty("--ui-scale", v);
}

/** 사용자가 설정에서 고른 값: 적용하고 이 기기에 저장한다. */
export function saveFontScale(v: FontScale) {
  applyFontScale(v);
  try { localStorage.setItem(KEY, v); } catch { /* 저장 못 해도 이번 화면에는 적용 */ }
}
