// 혈압 기록 시각화 (2026-12-10 인터페이스 개선 2단계).
// - 증상 칩: 점으로 이어 붙인 긴 증상 문장을 아이콘 칩으로 보여 준다. 문항과 판정 로직은 그대로다.
// - 구간 막대: 넣은 수치가 지금 앱의 혈압 안전 기준(SR-035)에서 어디쯤인지 보여 준다. 진단 표시가 아니고 색은 중립색이다(SR-012).
//   일반 범위 밖 구간은 멀어질수록 진한 같은 색으로 칠한다(빨강·초록 신호색 없음).
//   구간은 SR-035 혈압 구간 7개(요구사항 #148, 챌린지 설계서 8장 #152)를 따른다.
//   안전 제한 판정(logic/challenges.ts bpBand·BP_BOUNDS)과 경계가 같다. 경계를 바꾸면 두 곳을 같이 고친다.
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
  // 피로는 넣지 않는다: 비특이적 증상이라 응급 안내가 지나치게 많아질 수 있다 (SR-035, #148)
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

// SR-035 혈압 구간 (mmHg). to는 그 구간의 위쪽 끝(미만). 수축기·이완기를 따로 그린다.
// tone: 0 일반 범위, 1~3 일반 범위에서 멀어질수록 진하게.
type Zone = { to: number; name: string; tone: 0 | 1 | 2 | 3 };
const BP_ZONES: Record<"sbp" | "dbp", { name: string; min: number; max: number; zones: Zone[] }> = {
  sbp: {
    name: "수축기", min: 60, max: 240,
    zones: [
      { to: 80, name: "극심한 저혈압", tone: 3 },
      { to: 90, name: "저혈압", tone: 2 },
      { to: 135, name: "일반 범위", tone: 0 },
      { to: 160, name: "일반 고혈압", tone: 1 },
      { to: 181, name: "높은 혈압", tone: 1 }, // 160 이상 180 이하
      { to: 220, name: "매우 높은 혈압", tone: 2 }, // 180 초과
      { to: Infinity, name: "극심한 고혈압", tone: 3 }, // 220 이상
    ],
  },
  dbp: {
    name: "이완기", min: 40, max: 140,
    zones: [
      { to: 60, name: "저혈압", tone: 2 },
      { to: 85, name: "일반 범위", tone: 0 },
      { to: 100, name: "일반 고혈압", tone: 1 },
      { to: 121, name: "높은 혈압", tone: 1 }, // 100 이상 120 이하
      { to: Infinity, name: "매우 높은 혈압", tone: 2 }, // 120 초과
    ],
  },
};

export function bpZoneName(kind: "sbp" | "dbp", v: number): string {
  return BP_ZONES[kind].zones.find((z) => v < z.to)!.name;
}

function BandRow({ kind, value, on }: { kind: keyof typeof BP_ZONES; value: number; on: boolean }) {
  const z = BP_ZONES[kind];
  const pct = (v: number) => ((Math.min(Math.max(v, z.min), z.max) - z.min) / (z.max - z.min)) * 100;
  const where = bpZoneName(kind, value);
  let from = z.min;
  const segs = z.zones.map((s) => { const seg = { ...s, l: pct(from), r: pct(Math.min(s.to, z.max)) }; from = Math.min(s.to, z.max); return seg; });
  // 경계 숫자는 일반 범위 양 끝과 응급 경계만 적는다 (좁은 화면에서 겹치지 않게)
  const ticks = kind === "sbp" ? [80, 90, 135, 180, 220] : [60, 85, 120];
  return (
    <div className="bp-band-row">
      <span className="bp-band-name">{z.name} <b>{value}</b> <span className="bp-band-where">{where}</span></span>
      <div className="bp-band" role="img" aria-label={`${z.name} ${value} mmHg, 앱 안전 기준에서 ${where} 구간`}>
        {segs.map((s, i) => (
          <span key={s.name + i} className={`z t${s.tone}`} style={{ left: `${s.l}%`, width: `${s.r - s.l}%` }} />
        ))}
        <span className={`bp-mark ${on ? "on" : ""}`} style={{ left: `${on ? pct(value) : 50}%` }} />
      </div>
      <div className="bp-band-ticks" aria-hidden="true">
        {ticks.map((t) => <span key={t} style={{ left: `${pct(t)}%` }} className="tick">{t}</span>)}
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
      <p className="sub" style={{ margin: "6px 0 0", fontSize: "var(--fs-xs)" }}>앱의 혈압 안전 기준에서 어디쯤인지 보여 줘요. 진단이 아니에요.</p>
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
        <div aria-live="polite" style={{ fontSize: "var(--fs-xs)", fontWeight: 600 }}>
          {left == null ? "편히 앉아 1~2분 쉬어요" : done ? "이제 다시 재 보세요" : `쉬는 중 · ${left}초`}
        </div>
        <div className="sub" style={{ margin: 0, fontSize: "var(--fs-xs)" }}>다 쉬면 아래 '다시 잰 값 넣기'를 눌러 주세요.</div>
      </div>
      <button className="ghost" style={{ flex: "0 0 auto" }} onClick={() => setLeft(WAIT)}>{left == null ? "타이머 시작" : "다시 세기"}</button>
    </div>
  );
}
