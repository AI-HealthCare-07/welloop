// WELLOOP 로고 (와이어프레임 브랜드 시안, 2026-12-21): 이어지는 고리(순환) 안의 하트.
// 색은 앱 기본 주색(styles.css --accent-soft 바탕·--accent 고리). 학교 테마(retro.css)는 바탕이 옅어 흰 하트가 안 보여서
// 변수 대신 값을 고정한다. public/favicon.svg도 같은 값이라 바꿀 때 함께 바꾼다.
const BG = "#f2c9d1";
const RING = "#ab4958";

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 120 120" aria-hidden="true" className="logo-mark">
      <rect width="120" height="120" rx="28" fill={BG} />
      {/* 위쪽이 살짝 열린 고리: -70°에서 시계 방향으로 -110°까지 */}
      <path d="M70.6 30.9 A31 31 0 1 1 49.4 30.9" fill="none" stroke={RING} strokeWidth="11" strokeLinecap="round" />
      <path d="M60 77C41 64 43 47 53.5 48.5 57 49 59 52 60 54.5 61 52 63 49 66.5 48.5 77 47 79 64 60 77Z" fill="#fff" transform="translate(60 62) scale(1.15) translate(-60 -62)" />
    </svg>
  );
}

/** 가로형 로고 글자: WEL(로즈) + LOOP(진한 글자색) */
export function Wordmark() {
  return (
    <span className="brand">
      <span style={{ color: RING }}>WEL</span>LOOP
    </span>
  );
}
