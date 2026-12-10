// 혈압 기록 시각화 (2026-12-10 인터페이스 개선 2단계).
// - 증상 칩: 점으로 이어 붙인 긴 증상 문장을 아이콘 칩으로 보여 준다. 문항과 판정 로직은 그대로다.
// - 구간 막대: 넣은 수치가 지금 앱의 혈압 안전 기준(SR-035)에서 어디쯤인지 보여 준다. 진단 표시가 아니고 색은 중립색이다(SR-012).
//   기준 밖 구간만 옅은 강조색으로 칠한다. 경계값은 logic/challenges.ts bpLevel과 같아야 한다.
//   shortcut: SR-035 구간 개정(요구사항 PR #148, 220/180/160/135 · 90/80)이 머지되면 BP_ZONES와 bpLevel을 같이 고친다.
// - 재측정 타이머: "1~2분 쉬고 다시 재 보세요" 안내 옆에서 1분을 세어 준다. 119 안내를 늦추지 않도록 응급 안내에는 붙이지 않는다.
import { useEffect, useState } from "react";
import { ICONS, type IconKey } from "./vizIcons";
import { prefersReducedMotion, useReveal } from "./motion";
import "./viz2.css";

export const HIGH_BP_SYMPTOMS: { icon: IconKey; text: string }[] = [
  { icon: "chest", text: "가슴 통증" },
  { icon: "breath", text: "숨이 참" },
  { icon: "back", text: "등 통증" },
  { icon: "numb", text: "저린 느낌(감각이 둔해짐)" },
  { icon: "weak", text: "갑자기 팔·다리에 힘이 빠짐" },
  { icon: "eye", text: "앞이 다르게 보임" },
  { icon: "speech", text: "갑자기 말이 어눌해지거나 상황에 맞지 않는 말을 함" },
];

export const LOW_BP_SYMPTOMS: { icon: IconKey; text: string }[] = [
  { icon: "confused", text: "정신이 혼란스러움" },
  { icon: "dizzy", text: "어지러움" },
  { icon: "nausea", text: "메스꺼움" },
  { icon: "faint", text: "기절" },
  { icon: "tired", text: "피로" },
  { icon: "neck", text: "목이나 허리 통증" },
  { icon: "head", text: "두통" },
  { icon: "blur", text: "흐릿하게 보임" },
  { icon: "palp", text: "가슴 두근거림" },
];

export function SymptomChips({ items, label }: { items: { icon: IconKey; text: string }[]; label: string }) {
  return (
    <ul className="sym-chips" aria-label={label}>
      {items.map((s) => (
        <li key={s.text}><span className="sym-ico">{ICONS[s.icon]}</span><span>{s.text}</span></li>
      ))}
    </ul>
  );
}

// [축 최소, 낮음 경계, 높음 경계, 축 최대] (mmHg). 낮음: 값 < 낮음 경계, 매우 높음: 값 > 높음 경계 — bpLevel과 같다.
const BP_ZONES = {
  sbp: { name: "수축기", min: 60, low: 90, high: 180, max: 240 },
  dbp: { name: "이완기", min: 30, low: 60, high: 120, max: 150 },
} as const;

function BandRow({ kind, value, on }: { kind: keyof typeof BP_ZONES; value: number; on: boolean }) {
  const z = BP_ZONES[kind];
  const pct = (v: number) => ((Math.min(Math.max(v, z.min), z.max) - z.min) / (z.max - z.min)) * 100;
  const lowP = pct(z.low), highP = pct(z.high);
  const where = value < z.low ? "낮음" : value > z.high ? "매우 높음" : "기준 안";
  return (
    <div className="bp-band-row">
      <span className="bp-band-name">{z.name} <b>{value}</b></span>
      <div className="bp-band" role="img" aria-label={`${z.name} ${value} mmHg, 앱 안전 기준에서 ${where} 구간`}>
        <span className="z out" style={{ left: 0, width: `${lowP}%` }} />
        <span className="z in" style={{ left: `${lowP}%`, width: `${highP - lowP}%` }} />
        <span className="z out" style={{ left: `${highP}%`, width: `${100 - highP}%` }} />
        <span className={`bp-mark ${on ? "on" : ""}`} style={{ left: `${on ? pct(value) : 50}%` }} />
      </div>
      <div className="bp-band-ticks" aria-hidden="true">
        <span style={{ left: `${lowP / 2}%` }}>낮음</span>
        <span style={{ left: `${lowP}%` }} className="tick">{z.low}</span>
        <span style={{ left: `${(lowP + highP) / 2}%` }}>기준 안</span>
        <span style={{ left: `${highP}%` }} className="tick">{z.high}</span>
        <span style={{ left: `${(highP + 100) / 2}%` }}>매우 높음</span>
      </div>
    </div>
  );
}

/** 넣은 수치의 위치. 두 값이 다 숫자일 때만 보인다. */
export function BpBand({ sbp, dbp }: { sbp: number; dbp: number }) {
  const on = useReveal([sbp, dbp]);
  return (
    <div className="bp-band-box">
      <BandRow kind="sbp" value={sbp} on={on} />
      <BandRow kind="dbp" value={dbp} on={on} />
      <p className="sub" style={{ margin: "6px 0 0", fontSize: 11.5 }}>앱의 혈압 안전 기준에서 어디쯤인지 보여 줘요. 진단이 아니에요.</p>
    </div>
  );
}

const WAIT = 60; // 초. 안내는 "1~2분"이라 1분이 지나면 다시 재도 된다고 보여 준다.

/** "1~2분 쉬고 다시 재 보세요" 옆 타이머. 누르면 1분을 센다. 저장·판정에는 관여하지 않는다. */
export function RemeasureTimer() {
  const [left, setLeft] = useState<number | null>(null);
  useEffect(() => {
    if (left == null || left <= 0) return;
    const id = window.setTimeout(() => setLeft(left - 1), 1000);
    return () => window.clearTimeout(id);
  }, [left]);
  const r = 18, c = 2 * Math.PI * r;
  const done = left === 0;
  const frac = left == null ? 1 : left / WAIT;
  return (
    <div className="remeasure">
      <svg viewBox="0 0 44 44" width="44" height="44" aria-hidden="true">
        <circle cx="22" cy="22" r={r} fill="none" stroke="var(--line)" strokeWidth="4" />
        <circle cx="22" cy="22" r={r} fill="none" stroke="var(--accent)" strokeWidth="4" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - frac)} transform="rotate(-90 22 22)"
          className={prefersReducedMotion() ? "" : "rm-ring"} />
        <text x="22" y="26" textAnchor="middle" fontSize="11" fill="var(--ink)">{left == null ? "1분" : done ? "✓" : left}</text>
      </svg>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div aria-live="polite" style={{ fontSize: 13, fontWeight: 600 }}>
          {left == null ? "편히 앉아 1~2분 쉬어요" : done ? "이제 다시 재 보세요" : `쉬는 중 · ${left}초`}
        </div>
        <div className="sub" style={{ margin: 0, fontSize: 11.5 }}>다시 잰 값은 '방금'으로 넣어 주세요.</div>
      </div>
      <button className="ghost" style={{ flex: "0 0 auto" }} onClick={() => setLeft(WAIT)}>{left == null ? "타이머 시작" : "다시 세기"}</button>
    </div>
  );
}
