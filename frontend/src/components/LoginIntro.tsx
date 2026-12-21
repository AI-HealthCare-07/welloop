// 로그인 화면 첫머리: 앱 화면을 담은 휴대폰 그림 한 장 + 기능 말풍선 4개로 흐름을 보여 주고 가입으로 이끈다 (2026-12-21).
// 결과지 → 같은 나이 중 내 자리 → 3년 흐름 → 1분 챌린지. 뒤의 큰 고리는 로고(이어지는 고리)에서 왔다.
// 페르소나 숫자는 팀 공용 가상 인물(demoPredict PERSONAS "48세 · 이행기 초기", LDL 138, 같은 나이 75번째쯤)과 같고,
// 그림은 예시라 실제 계산이 아니다. 3년 확률 숫자는 넣지 않는다(로그인 전 화면에서 진단처럼 읽히지 않게).
import type { ReactNode } from "react";

const A = "#ab4958"; // --accent
const SOFT = "#f2c9d1"; // --accent-soft
const INK = "#3a2a22";
const MUTED = "#725f56";

/** 휴대폰 옆에 뜬 말풍선. step 순서(0~3)대로 1.5초씩 돌아가며 강조된다(styles.css .intro-chip, 움직임 줄이기면 멈춤) */
function Chip({ x, y, w, step, children }: { x: number; y: number; w: number; step: number; children: ReactNode }) {
  return (
    <g transform={`translate(${x} ${y})`} filter="url(#intro-shadow)">
      <g className="intro-chip" style={{ animationDelay: `${step * 1.5}s` }}>
        <rect width={w} height="30" rx="15" fill="#fff" style={{ animationDelay: `${step * 1.5}s` }} />
        <text x={w / 2} y="19.5" textAnchor="middle" fontSize="10.5" fontWeight="700" fill={INK} style={{ animationDelay: `${step * 1.5}s` }}>{children}</text>
      </g>
    </g>
  );
}

const RING = "M212 46A150 150 0 1 1 128 46";

export function LoginIntro({ onSignup, onLogin }: { onSignup: () => void; onLogin: () => void }) {
  return (
    <section className="intro" aria-label="WELLOOP 미리 보기">
      <p className="intro-head">“내 LDL 138, 어느 정도일까?”<br /><b>결과지 한 장이면 한눈에 보여요</b></p>

      <svg className="intro-art" viewBox="0 26 340 326" role="img"
        aria-label="휴대폰 화면 예시: 검진 결과지를 올리면 같은 나이 여성 100명 중 내 자리와 검사일부터 3년 흐름을 보여 주고, 하루 1분 챌린지로 관리해요.">
        <defs>
          <filter id="intro-shadow" x="-20%" y="-20%" width="140%" height="160%">
            <feDropShadow dx="0" dy="3" stdDeviation="4" floodColor="#ab4958" floodOpacity=".18" />
          </filter>
          <radialGradient id="intro-bg" cx=".5" cy=".5" r=".5"><stop offset="0" stopColor="#f8dde2" /><stop offset="1" stopColor="#f8dde2" stopOpacity="0" /></radialGradient>
          <radialGradient id="intro-m1" cx=".35" cy=".35"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#7fb6e8" /></radialGradient>
          <radialGradient id="intro-m2" cx=".35" cy=".35"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#8fd19e" /></radialGradient>
          {/* 로고(Logo.tsx)와 같은 하트를 같은 비율로: 고리 지름의 약 2/3 폭, 가운데보다 살짝 아래 */}
          <path id="intro-heart" d="M60 77C41 64 43 47 53.5 48.5 57 49 59 52 60 54.5 61 52 63 49 66.5 48.5 77 47 79 64 60 77Z" transform="translate(170 196) scale(6.3) translate(-61 -62)" />
          <clipPath id="intro-screen"><rect x="103" y="54" width="134" height="284" rx="19" /></clipPath>
          <radialGradient id="intro-m3" cx=".35" cy=".35"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#f0b35a" /></radialGradient>
        </defs>

        {/* 배경: 은은한 원 + 로고(열린 고리 + 하트)를 크게. 하트는 고리 가운데에 옅게 깔아 휴대폰 둘레로 보이게 한다 */}
        <circle cx="170" cy="190" r="162" fill="url(#intro-bg)" />
        <path d={RING} fill="none" stroke={A} strokeWidth="20" strokeLinecap="round" opacity=".9" />
        <use href="#intro-heart" fill={A} opacity=".3" />
        {/* 고리를 따라 도는 점 (움직임 줄이기면 CSS로 숨김) */}
        <circle className="intro-dot" r="7" fill="#fff" stroke={A} strokeWidth="3">
          {/* 켜진 말풍선 옆을 지나가게 맞춘다: 결과지(고리의 0.87) → 위 틈을 건너 → 내 자리(0.17) → 3년(0.27) → 챌린지(0.63) */}
          <animateMotion dur="6s" repeatCount="indefinite" path={RING} calcMode="linear"
            keyPoints="0.87;1;0;0.17;0.27;0.63;0.87" keyTimes="0;0.1;0.1001;0.25;0.5;0.75;1" />
        </circle>
        <g transform="translate(0 30)">

        {/* 휴대폰 */}
        <g filter="url(#intro-shadow)">
          <rect x="97" y="18" width="146" height="296" rx="24" fill={INK} />
        </g>
        <rect x="103" y="24" width="134" height="284" rx="19" fill="#fbf3ee" />
        </g>
        {/* 휴대폰 화면 안에서도 하트가 이어지게: 화면 안 부분만 연한 색으로 (clip은 휴대폰을 30 내린 자리) */}
        <use href="#intro-heart" fill={SOFT} clipPath="url(#intro-screen)" />
        <g transform="translate(0 30)">
        {/* 머리말 */}
        <rect x="113" y="35" width="13" height="13" rx="3.5" fill={SOFT} />
        <path d="M121.5 37.8A4.6 4.6 0 1 1 117.5 37.8" fill="none" stroke={A} strokeWidth="1.8" strokeLinecap="round" />
        <text x="131" y="45.5" fontSize="8" fontWeight="800" fill={A}>WEL<tspan fill={INK}>LOOP</tspan></text>
        {/* 로그인 전 첫 화면이라 실제 내 값으로 읽히지 않게 (#264 구슬 왕의 (예시)와 같은 이유) */}
        <text x="229" y="45.5" textAnchor="end" fontSize="7" fontWeight="700" fill={MUTED}>예시</text>

        {/* 카드 1: 내 검사 결과 + 같은 나이 중 내 자리 */}
        <rect x="111" y="57" width="118" height="78" rx="10" fill="#fff" fillOpacity=".86" />
        <text x="120" y="72" fontSize="7.5" fill={MUTED}>내 검사 결과</text>
        <text x="120" y="91" fontSize="15" fontWeight="800" fill={INK}>LDL <tspan fill={A}>138</tspan></text>
        <text x="185" y="91" fontSize="7" fill={MUTED}>mg/dL</text>
        {Array.from({ length: 20 }, (_, i) => (
          <circle key={i} cx={122 + i * 5.2} cy="106" r={i === 14 ? 3.4 : 1.9} fill={i === 14 ? A : "#ead8cc"} />
        ))}
        <text x="120" y="124" fontSize="7" fill={MUTED}>같은 나이 100명 중 <tspan fontWeight="800" fill={A}>75번째쯤</tspan></text>

        {/* 카드 2: 검사일부터 3년 */}
        <rect x="111" y="143" width="118" height="92" rx="10" fill="#fff" fillOpacity=".86" />
        <text x="120" y="158" fontSize="7.5" fill={MUTED}>검사일부터 3년</text>
        <path d="M119 172h102" stroke={MUTED} strokeWidth=".8" strokeDasharray="3 2.5" opacity=".6" />
        <text x="221" y="169" textAnchor="end" fontSize="6.5" fill={MUTED}>160</text>
        <path d="M124 200 L216 180 L216 212Z" fill="#d7e6f7" />
        <path d="M124 200 Q170 198 216 195" stroke="#5b9be0" strokeWidth="2.6" fill="none" strokeLinecap="round" />
        <circle cx="124" cy="200" r="4.8" fill="#f4a261" stroke="#fff" strokeWidth="1.6" />
        <circle cx="216" cy="195" r="3.2" fill="#5b9be0" />
        <text x="124" y="227" textAnchor="middle" fontSize="6.5" fill={MUTED}>검사 때</text>
        <text x="214" y="227" textAnchor="middle" fontSize="6.5" fill={MUTED}>3년 뒤</text>

        {/* 카드 3: 오늘의 챌린지 */}
        <rect x="111" y="243" width="118" height="54" rx="10" fill="#fff" fillOpacity=".86" />
        <text x="120" y="258" fontSize="7.5" fill={MUTED}>오늘의 챌린지</text>
        <circle cx="128" cy="277" r="8.5" fill="url(#intro-m1)" />
        <circle cx="146" cy="277" r="8.5" fill="url(#intro-m2)" />
        <circle cx="164" cy="277" r="8.5" fill="url(#intro-m3)" />
        <rect x="180" y="268" width="40" height="18" rx="9" fill={A} />
        <text x="200" y="280.5" textAnchor="middle" fontSize="8" fontWeight="800" fill="#fff">1분 ✓</text>

        {/* 기능 말풍선 */}
        {/* 시계 방향으로 한 바퀴: 왼쪽 위 → 오른쪽 위 → 오른쪽 아래 → 왼쪽 아래 */}
        <Chip x={4} y={58} w={104} step={0}>📄 결과지 사진·PDF</Chip>
        <Chip x={218} y={104} w={118} step={1}>👭 같은 나이 중 내 자리</Chip>
        <Chip x={236} y={182} w={100} step={2}>📈 3년 흐름 보기</Chip>
        <Chip x={2} y={250} w={110} step={3}>🔮 하루 1분 챌린지</Chip>
        </g>
      </svg>

      <button className="primary intro-cta" onClick={onSignup}>무료로 가입하고 내 결과 보기</button>
      {/* 휴대폰 화면에서 로그인 칸이 첫 화면 밖으로 밀려서, 가입한 사람이 바로 로그인 칸으로 갈 길 */}
      <button type="button" className="link intro-to-login" onClick={onLogin}>이미 가입했어요 · 로그인 ›</button>
    </section>
  );
}
