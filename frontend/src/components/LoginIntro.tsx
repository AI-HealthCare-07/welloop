// 첫 화면(/) 소개: 앱 화면을 담은 휴대폰 그림 한 장 + 기능 말풍선 5개로 흐름을 보여 주고 가입으로 이끈다 (2026-12-21).
// 검진 결과지 PDF → 검진 결과 확인 → 매일 챌린지(우리 반 교실) → 3년 흐름 → 커뮤니티(일기장) 주기. 뒤의 큰 고리는 로고(이어지는 고리)에서 왔다.
// PR #269 리뷰(12/22): 예측보다 생활습관 관리를 앞세운다. 예측 말풍선은 '3년 흐름' 하나만.
// 페르소나 숫자는 팀 공용 가상 인물(demoPredict PERSONAS "48세 · 이행기 초기", LDL 138, 같은 나이 75번째쯤)과 같고,
// 그림은 예시라 실제 계산이 아니다. 3년 확률 숫자는 넣지 않는다(로그인 전 화면에서 진단처럼 읽히지 않게).
// 예측 스위치(PREDICTION_ENABLED, SR-040)를 끄면 '3년 흐름' 카드·말풍선 자리에 '검사 기록'(내 건강 LDL 추이)을 보여 준다.
// 출시 모드에서 앱에 없는 기능을 첫 화면이 약속하지 않게. '같은 나이 100명 중'은 AI가 아닌 공개 통계라 그대로 둔다.
import type { ReactNode } from "react";
import { PREDICTION_ENABLED } from "../logic/judgeUser";

const A = "#ab4958"; // --accent
const SOFT = "#f2c9d1"; // --accent-soft
const INK = "#3a2a22";
const MUTED = "#725f56";
const BOARD = "#2e4a3c"; // retro.css --board (우리 반 교실 칠판)
const FRAME = "#8a6a43"; // retro.css --board-frame
const CHALK = "#f3efe6";

/** 휴대폰 옆에 뜬 말풍선. step 순서(0~4)대로 1.5초씩 돌아가며 강조된다(styles.css .intro-chip, 움직임 줄이기면 멈춤) */
function Chip({ x, y, w, step, children }: { x: number; y: number; w: number; step: number; children: ReactNode }) {
  return (
    <g transform={`translate(${x} ${y})`} filter="url(#intro-shadow)">
      <g className="intro-chip" style={{ animationDelay: `${step * 1.5}s` }}>
        <rect width={w} height="34" rx="17" fill="#fff" style={{ animationDelay: `${step * 1.5}s` }} />
        {/* 375px 폭에서 약 12px로 보이게 (대상 연령 가독성, PR #269 리뷰) */}
        <text x={w / 2} y="22" textAnchor="middle" fontSize="13" fontWeight="700" fill={INK} style={{ animationDelay: `${step * 1.5}s` }}>{children}</text>
      </g>
    </g>
  );
}

const RING = "M212 46A150 150 0 1 1 128 46";

export function LoginIntro({ onSignup, onLogin, predict = PREDICTION_ENABLED }: { onSignup: () => void; onLogin: () => void; predict?: boolean }) {
  const last = predict ? "3년 흐름 보기" : "검사 기록 모아 보기";
  return (
    <section className="intro" aria-label="WELLOOP 미리 보기">
      <p className="intro-head">폐경 전후, 콜레스테롤도 달라져요<br /><b>결과지 PDF → 검진 결과 확인 →<br />매일 챌린지 → {last}</b></p>

      <svg className="intro-art" viewBox="0 26 340 326" role="img"
        aria-label={`휴대폰 화면 예시: 검진 결과지 PDF를 올려 결과를 확인하고, 우리 반 교실에서 매일 챌린지를 하며, 일기장에 이야기를 나누고, ${predict ? "검사일부터 3년 흐름을 함께 봐요" : "검사 기록을 날짜별로 모아 봐요"}.`}>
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
          {/* 말풍선이 좌우를 번갈아 켜지므로 점은 말풍선과 맞추지 않고 고리를 고르게 돈다 (말풍선 한 바퀴와 같은 7.5초) */}
          <animateMotion dur="7.5s" repeatCount="indefinite" path={RING} calcMode="linear"
            />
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
        {/* 휴대폰 안 숫자가 실제 내 값으로 읽히지 않게 (#264 구슬 왕의 (예시)와 같은 이유). 머리말 오른쪽은 PDF 말풍선이 덮어 로고 옆에 둔다 */}
        <text x="181" y="45.5" fontSize="9" fontWeight="700" fill={MUTED}>예시</text>

        {/* 카드 1: 내 검사 결과 + 같은 나이 중 내 자리 */}
        <rect x="111" y="57" width="118" height="60" rx="10" fill="#fff" fillOpacity=".86" />
        <text x="120" y="69" fontSize="7.5" fill={MUTED}>내 검사 결과</text>
        <text x="120" y="86" fontSize="15" fontWeight="800" fill={INK}>LDL <tspan fill={A}>138</tspan></text>
        <text x="185" y="86" fontSize="7" fill={MUTED}>mg/dL</text>
        {Array.from({ length: 20 }, (_, i) => (
          <circle key={i} cx={122 + i * 5.2} cy="97" r={i === 14 ? 3.4 : 1.9} fill={i === 14 ? A : "#ead8cc"} />
        ))}
        <text x="120" y="111" fontSize="7" fill={MUTED}>같은 나이 100명 중 <tspan fontWeight="800" fill={A}>75번째쯤</tspan></text>

        {/* 카드 2: 챌린지 탭 '우리 반 교실' 칠판 (retro.css --board·--board-frame, 분필색) */}
        <rect x="112.5" y="124.5" width="115" height="55" rx="6" fill={BOARD} stroke={FRAME} strokeWidth="3" />
        <text x="120" y="139" fontSize="8" fontWeight="800" fill={CHALK}>우리 반 교실</text>
        <text x="221" y="139" textAnchor="end" fontSize="6.5" fill={CHALK} opacity=".75">오늘의 할 일</text>
        <circle cx="127" cy="158" r="7.5" fill="url(#intro-m1)" />
        <circle cx="143" cy="158" r="7.5" fill="url(#intro-m2)" />
        <circle cx="159" cy="158" r="7.5" fill="url(#intro-m3)" />
        <rect x="180" y="150" width="40" height="16" rx="8" fill={CHALK} />
        <text x="200" y="161" textAnchor="middle" fontSize="7.5" fontWeight="800" fill={BOARD}>1분 ✓</text>
        <rect x="118" y="171" width="104" height="3" rx="1.5" fill={FRAME} opacity=".8" />

        {/* 카드 3: 검사일부터 3년. 범위 띠는 실제 화면처럼 160 점선을 넘게 (모델 v0.1.1 기준 3년 뒤 약 114~169, 모양만 맞춤) */}
        <rect x="111" y="186" width="118" height="63" rx="10" fill="#fff" fillOpacity=".86" />
        {predict ? (<>
        <text x="120" y="198" fontSize="7.5" fill={MUTED}>검사일부터 3년</text>
        <path d="M119 210h102" stroke={MUTED} strokeWidth=".8" strokeDasharray="3 2.5" opacity=".6" />
        <text x="120" y="207" fontSize="6.5" fill={MUTED}>160</text>
        <path d="M124 230 L216 203 L216 238Z" fill="#d7e6f7" />
        <path d="M124 230 Q170 228 216 227" stroke="#5b9be0" strokeWidth="2.6" fill="none" strokeLinecap="round" />
        <circle cx="124" cy="230" r="4.8" fill="#f4a261" stroke="#fff" strokeWidth="1.6" />
        <circle cx="216" cy="227" r="3.2" fill="#5b9be0" />
        <text x="124" y="246" textAnchor="middle" fontSize="6.5" fill={MUTED}>검사 때</text>
        <text x="214" y="246" textAnchor="middle" fontSize="6.5" fill={MUTED}>3년 뒤</text>
        </>) : (<>
          {/* 예측 끔: 내 건강 'LDL 콜레스테롤 (검사 결과)' 그래프 모양. 검사마다 점 하나, 잇지 않는다 (REQ-DASH-005) */}
          <text x="120" y="198" fontSize="7.5" fill={MUTED}>LDL 검사 기록</text>
          <path d="M119 236h102" stroke="#ead8cc" strokeWidth=".8" />
          {[[130, 218, "152"], [166, 212, "145"], [206, 222, "138"]].map(([cx, cy, v], i) => (
            <g key={i}>
              <circle cx={cx} cy={cy} r={i === 2 ? 4.2 : 3.4} fill={i === 2 ? A : "#fff"} stroke={A} strokeWidth="1.6" />
              <text x={cx} y={Number(cy) - 7} textAnchor="middle" fontSize="6.5" fontWeight={i === 2 ? 800 : 400} fill={INK}>{v}</text>
            </g>
          ))}
          <text x="130" y="246" textAnchor="middle" fontSize="6.5" fill={MUTED}>24년</text>
          <text x="166" y="246" textAnchor="middle" fontSize="6.5" fill={MUTED}>25년</text>
          <text x="206" y="246" textAnchor="middle" fontSize="6.5" fill={MUTED}>26년</text>
        </>)}

        {/* 카드 4: 커뮤니티 '일기장' 공책 표지 (communityBoard.tsx .diary-cover 색) */}
        <rect x="111" y="255" width="118" height="42" rx="8" fill="#f0cfcd" />
        <rect x="111" y="255" width="7" height="42" rx="3" fill="#bf838b" />
        <text x="124" y="268" fontSize="7.5" fontWeight="800" fill="#94505b">일기장</text>
        <text x="221" y="268" textAnchor="end" fontSize="6.5" fill={MUTED}>♥ 12</text>
        <text x="124" y="286" fontSize="8" fill={INK}>“오늘도 30분 걸었어요”</text>

        {/* 기능 말풍선 */}
        {/* 시계 방향으로 한 바퀴: 왼쪽 위 → 오른쪽 위 → 오른쪽 아래 → 왼쪽 아래 */}
        {/* 켜지는 순서: 결과지 PDF(오른쪽 위) → 결과 확인(카드1 왼쪽) → 매일 챌린지(교실 오른쪽) → 3년 흐름 또는 검사 기록(카드3 왼쪽) → 커뮤니티(일기장 오른쪽) */}
        <Chip x={218} y={18} w={122} step={0}>📄 검진 결과지 PDF</Chip>
        <Chip x={0} y={70} w={112} step={1}>🔎 검진 결과 확인</Chip>
        <Chip x={228} y={135} w={112} step={2}>🏫 매일 챌린지</Chip>
        <Chip x={0} y={200} w={112} step={3}>{predict ? "📈 3년 흐름 보기" : "📈 검사 기록"}</Chip>
        <Chip x={240} y={259} w={100} step={4}>📔 커뮤니티</Chip>
        </g>
      </svg>

      <button className="primary intro-cta" onClick={onSignup}>지금 무료로 건강관리 시작하기</button>
      {/* 가입한 사람이 로그인 화면(/login)으로 가는 길 */}
      <button type="button" className="link intro-to-login" onClick={onLogin}>이미 가입했어요 · 로그인 ›</button>
    </section>
  );
}
