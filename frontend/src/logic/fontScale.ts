// 글자·화면 크기 (설정 > 글자 크기). 50~60대가 읽기 편하도록 기본 "보통"을 1.15배로 둔다.
// 화면 틀(.phone)에 CSS zoom을 걸어 글자·버튼·그림을 함께 키운다 (px로 적은 크기까지 한 번에 커진다).
// 틀 너비는 styles.css --app-w가 배율만큼 나눠 두어 화면에 보이는 폰 크기(최대 420px)는 그대로다.
// 기기별 설정이라 서버에 저장하지 않고 이 브라우저에만 둔다.
export const FONT_SCALES = [
  { value: "1", label: "작게" },
  { value: "1.15", label: "보통" },
  { value: "1.3", label: "크게" },
] as const;
export type FontScale = (typeof FONT_SCALES)[number]["value"];
export const DEFAULT_FONT_SCALE: FontScale = "1.15";
const KEY = "welloop.fontScale";

export function loadFontScale(): FontScale {
  try {
    const v = localStorage.getItem(KEY);
    if (FONT_SCALES.some((s) => s.value === v)) return v as FontScale;
  } catch { /* 저장소를 못 쓰면 기본값 */ }
  return DEFAULT_FONT_SCALE;
}

export function applyFontScale(v: FontScale) {
  document.documentElement.style.setProperty("--ui-scale", v);
  try { localStorage.setItem(KEY, v); } catch { /* 저장 못 해도 이번 화면에는 적용 */ }
}
