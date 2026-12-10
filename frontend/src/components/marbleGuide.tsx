// 구슬치기 규칙 애니메이션 (REQ-GAME-006, 12/8 기준 규칙 5개를 장면 5개로). 규칙 원문은 Community.tsx에 접어서 남긴다.
import { StepAnim, type Step } from "./stepAnim";

const W = 300, H = 120;
const Svg = ({ children }: { children: React.ReactNode }) => (
  <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="presentation">{children}</svg>
);
const Marble = ({ x, y, r = 9, c = "#5b8db8", cls }: { x: number; y: number; r?: number; c?: string; cls?: string }) => (
  <g className={cls}>
    <circle cx={x} cy={y} r={r} fill={c} />
    <circle cx={x - r / 3} cy={y - r / 3} r={r / 3.2} fill="#fff" opacity=".55" />
  </g>
);

const steps: Step[] = [
  {
    caption: "탭 타이밍으로 세기를 정해 컴퓨터와 대결해요. 결과엔 약간의 운이 섞여요.",
    scene: (
      <Svg>
        <rect x="20" y="18" width="260" height="14" rx="7" fill="var(--line)" />
        <rect className="ma-gauge" x="20" y="18" width="182" height="14" rx="7" fill="#5b8db8" />
        <text x="208" y="14" fontSize="10" fill="var(--muted)">세기</text>
        <circle className="ma-tap" cx="200" cy="25" r="12" fill="none" stroke="var(--accent)" strokeWidth="2" />
        <line x1="20" x2="280" y1="96" y2="96" stroke="var(--line)" strokeWidth="2" />
        <ellipse cx="250" cy="96" rx="12" ry="4" fill="var(--ink)" opacity=".35" />
        <Marble x={40} y={86} cls="ma-roll" />
        <Marble x={40} y={70} r={7} c="var(--muted)" cls="ma-roll2" />
        <text x="22" y="114" fontSize="10" fill="var(--muted)">나 ● · 컴퓨터 ●</text>
      </Svg>
    ),
  },
  {
    caption: "순위판 판은 하루 3판(주 21판)까지 누구나 무료예요.",
    scene: (
      <Svg>
        {[0, 1, 2].map((n) => (
          <g key={n}>
            <rect x={60 + n * 66} y="30" width="48" height="48" rx="12" fill="none" stroke="var(--line)" strokeWidth="2" strokeDasharray="4 3" />
            <g className="ma-pop" style={{ animationDelay: `${0.3 + n * 0.5}s` }}><Marble x={84 + n * 66} y={54} r={13} /></g>
            <text x={84 + n * 66} y="96" fontSize="11" textAnchor="middle" fill="var(--muted)">{n + 1}판</text>
          </g>
        ))}
        <text x="150" y="16" fontSize="11" textAnchor="middle" fill="var(--ink)">오늘 무료 3판</text>
      </Svg>
    ),
  },
  {
    caption: "더 하고 싶으면 구슬 1개로 한 판 더. 이 판은 순위에 넣지 않아요.",
    scene: (
      <Svg>
        <g className="ma-slide"><Marble x={70} y={60} r={14} /></g>
        <text x="70" y="96" fontSize="11" textAnchor="middle" fill="var(--muted)">구슬 1개</text>
        <path d="M110 60 H170" stroke="var(--muted)" strokeWidth="2" markerEnd="url(#ma-arrow)" />
        <defs><marker id="ma-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="var(--muted)" /></marker></defs>
        <g className="ma-pop" style={{ animationDelay: ".8s" }}>
          <rect x="186" y="38" width="76" height="44" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" />
          <text x="224" y="58" fontSize="11" textAnchor="middle" fill="var(--ink)">한 판 더</text>
          <text x="224" y="73" fontSize="9.5" textAnchor="middle" fill="var(--muted)">순위 제외</text>
        </g>
      </Svg>
    ),
  },
  {
    caption: "순위는 서로 수락한 친구끼리만 보여요. 공개 여부는 직접 골라요.",
    scene: (
      <Svg>
        {[["나", 82], ["친구 A", 64], ["친구 B", 48]].map(([n, v], k) => (
          <g key={k}>
            <text x="20" y={34 + k * 28} fontSize="11" fill="var(--ink)">{n}</text>
            <rect x="70" y={24 + k * 28} width="170" height="12" rx="6" fill="var(--line)" />
            <rect className="ma-bar" style={{ animationDelay: `${k * 0.25}s` }} x="70" y={24 + k * 28} width={(v as number) * 1.7} height="12" rx="6" fill={k === 0 ? "var(--accent)" : "#5b8db8"} opacity={k === 0 ? 1 : 0.6} />
          </g>
        ))}
        <g transform="translate(258 44)">
          <rect x="0" y="10" width="22" height="18" rx="3" fill="var(--muted)" />
          <path d="M5 10 V6 a6 6 0 0 1 12 0 V10" fill="none" stroke="var(--muted)" strokeWidth="2.5" />
        </g>
        <text x="269" y="88" fontSize="9.5" textAnchor="middle" fill="var(--muted)">친구만</text>
      </Svg>
    ),
  },
  {
    caption: "주간 1등은 '이번 주 구슬 왕', 월간 1등은 왕구슬·상장. 앱 안에서만 쓰고 실물 경품은 없어요.",
    scene: (
      <Svg>
        <g className="ma-pop">
          <path d="M70 70 L78 40 L94 58 L105 34 L116 58 L132 40 L140 70 Z" fill="#e3b341" />
          <rect x="70" y="70" width="70" height="10" rx="2" fill="#c9962c" />
          <text x="105" y="100" fontSize="11" textAnchor="middle" fill="var(--ink)">주간 · 구슬 왕</text>
        </g>
        <g className="ma-pop" style={{ animationDelay: ".6s" }}>
          <Marble x={205} y={52} r={20} c="#e3b341" />
          <rect x="230" y="40" width="44" height="30" rx="3" fill="var(--card)" stroke="var(--line)" />
          <line x1="236" x2="268" y1="50" y2="50" stroke="var(--muted)" />
          <line x1="236" x2="262" y1="58" y2="58" stroke="var(--muted)" />
          <text x="230" y="100" fontSize="11" textAnchor="middle" fill="var(--ink)">월간 · 왕구슬·상장</text>
        </g>
      </Svg>
    ),
  },
];

export function MarbleGuide() {
  return <StepAnim steps={steps} label="구슬치기 규칙 5단계" />;
}
