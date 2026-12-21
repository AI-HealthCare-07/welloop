// 로그인 화면 첫머리: 앱 흐름을 그림 한 장으로 보여 주고 가입으로 이끈다 (2026-12-21, "설명 대신 이미지 하나로").
// 결과지 → 같은 나이 중 내 자리 → 3년 흐름 → 1분 챌린지가 고리(WELLOOP)처럼 이어진다.
// 페르소나 숫자는 팀 공용 가상 인물(demoPredict PERSONAS "48세 · 이행기 초기", LDL 138)과 같고, 그림은 예시라 실제 계산이 아니다.
// 3년 확률 숫자는 넣지 않는다(로그인 전 화면에서 진단처럼 읽히지 않게).
import type { ReactNode } from "react";

const A = "#ab4958"; // --accent
const SOFT = "#f2c9d1"; // --accent-soft
const INK = "#3a2a22";
const MUTED = "#725f56";

function Tile({ x, y, label, children }: { x: number; y: number; label: string; children: ReactNode }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect width="140" height="122" rx="16" fill="#fff" stroke="#f0dccd" />
      {children}
      <text x="70" y="110" textAnchor="middle" fontSize="12.5" fontWeight="700" fill={INK}>{label}</text>
    </g>
  );
}

export function LoginIntro({ onSignup }: { onSignup: () => void }) {
  const dots = Array.from({ length: 40 }, (_, i) => i);
  return (
    <section className="intro" aria-label="WELLOOP 미리 보기">
      <p className="intro-who">48세 · 이행기 초기 · 가상 인물의 한 바퀴</p>
      <svg className="intro-art" viewBox="0 0 340 322" role="img"
        aria-label="검진 결과지를 올리면, 같은 나이 여성 중 내 자리와 검사일부터 3년 흐름을 보여 주고, 하루 1분 챌린지로 관리해요. 그리고 다시 검진으로 이어져요.">
        <defs>
          <marker id="intro-arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0L10 5 0 10z" fill={A} />
          </marker>
          <radialGradient id="intro-m1" cx=".35" cy=".35"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#7fb6e8" /></radialGradient>
          <radialGradient id="intro-m2" cx=".35" cy=".35"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#8fd19e" /></radialGradient>
          <radialGradient id="intro-m3" cx=".35" cy=".35"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#f0b35a" /></radialGradient>
        </defs>

        {/* 가운데 고리 + 하트 (로고) */}
        <g transform="translate(170 161)">
          <circle r="27" fill={SOFT} />
          <path d="M5.6 -16.4A17.5 17.5 0 1 1 -5.6 -16.4" fill="none" stroke={A} strokeWidth="5.5" strokeLinecap="round" />
          <path d="M0 9C-10 2.5-9 -6.5-3.5 -5.7-1.6 -5.4-.5 -3.9 0 -2.6.5 -3.9 1.6 -5.4 3.5 -5.7 9 -6.5 10 2.5 0 9Z" fill="#fff" />
        </g>

        {/* 이어지는 화살표: 1 → 2 → 3 → 4 → 다시 1 */}
        <g stroke={A} strokeWidth="2.5" fill="none" strokeLinecap="round" markerEnd="url(#intro-arrow)">
          <path d="M152 61H186" />
          <path d="M260 134V186" />
          <path d="M188 261H154" />
          <path d="M80 188V136" />
        </g>
        <text x="74" y="166" textAnchor="end" fontSize="10.5" fill={MUTED}>다시 검진</text>

        {/* ① 결과지 */}
        <Tile x={10} y={10} label="① 결과지 올리기">
          <rect x="42" y="12" width="56" height="70" rx="5" fill="#fffaf6" stroke="#d9c4b6" />
          <path d="M51 24h38M51 33h30M51 64h38M51 72h24" stroke="#e2cfc2" strokeWidth="3" strokeLinecap="round" />
          <rect x="47" y="41" width="46" height="16" rx="4" fill={SOFT} />
          <text x="70" y="53" textAnchor="middle" fontSize="10" fontWeight="800" fill={A}>LDL 138</text>
          <circle cx="104" cy="74" r="11" fill={A} />
          <path d="M104 79V69M99.5 73.5 104 69l4.5 4.5" stroke="#fff" strokeWidth="2.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </Tile>

        {/* ② 같은 나이 100명 중 내 자리 (40개 점으로 줄여 그림, 75%쯤) */}
        <Tile x={190} y={10} label="② 같은 나이 중 내 자리">
          {dots.map((i) => {
            const me = i === 29;
            return <circle key={i} cx={25 + (i % 10) * 10} cy={20 + Math.floor(i / 10) * 13} r={me ? 5.5 : 3.6} fill={me ? A : "#ead8cc"} stroke={me ? "#fff" : "none"} strokeWidth="1.5" />;
          })}
          <rect x="84" y="66" width="26" height="15" rx="7" fill={A} />
          <text x="97" y="77" textAnchor="middle" fontSize="9.5" fontWeight="800" fill="#fff">나</text>
          <path d="M115 52 104 62" stroke={A} strokeWidth="1.5" />
        </Tile>

        {/* ③ 검사일부터 3년 흐름 */}
        <Tile x={190} y={200} label="③ 3년 흐름 보기">
          <path d="M18 22h108" stroke={MUTED} strokeWidth="1" strokeDasharray="4 3" opacity=".6" />
          <text x="124" y="18" textAnchor="end" fontSize="8.5" fill={MUTED}>160</text>
          <path d="M24 56 L120 34 L120 66 L24 56Z" fill="#d7e6f7" />
          <path d="M18 82h108" stroke="#e8d8cc" />
          <path d="M24 56 Q70 54 120 50" stroke="#5b9be0" strokeWidth="3" fill="none" strokeLinecap="round" />
          <circle cx="24" cy="56" r="6" fill="#f4a261" stroke="#fff" strokeWidth="2" />
          <circle cx="120" cy="50" r="4" fill="#5b9be0" />
          <text x="24" y="94" textAnchor="middle" fontSize="8.5" fill={MUTED}>검사 때</text>
          <text x="120" y="94" textAnchor="middle" fontSize="8.5" fill={MUTED}>3년 뒤</text>
        </Tile>

        {/* ④ 하루 1분 챌린지 → 구슬 */}
        <Tile x={10} y={200} label="④ 하루 1분 챌린지">
          <circle cx="48" cy="52" r="15" fill="url(#intro-m1)" />
          <circle cx="76" cy="40" r="15" fill="url(#intro-m2)" />
          <circle cx="96" cy="62" r="15" fill="url(#intro-m3)" />
          <circle cx="108" cy="24" r="12" fill={A} />
          <path d="M102.5 24.5 106.5 28.5 113.5 20.5" stroke="#fff" strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          <text x="40" y="87" fontSize="9" fill={MUTED}>운동 · 식단 · 금연</text>
        </Tile>
      </svg>

      <button className="primary intro-cta" onClick={onSignup}>무료로 가입하고 내 결과 보기</button>
      <p className="intro-fine">예시 그림 · 연구용 참고값 · 진단 아님</p>
    </section>
  );
}
