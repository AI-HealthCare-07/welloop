// 내 LDL 흐름 그래프 — 오늘 화면 맨 위 카드의 중심 (2026-12-10 멘토링: "이 화면이 앱의 95%").
// - 회색 띠: 같은 나이 한국 여성의 LDL-C 범위 (국민건강영양조사 표, 모델 아님). 진한 띠 25~75번째, 옅은 띠 10~90번째, 점선 중앙값.
// - 주황 공 + "나 142" 말풍선: 내 검사 값 (검사 당시 나이 위치). 검사가 여러 번이면 선으로 잇고 마지막 값에만 말풍선. 3년 카드(yearAxis)와 같은 모양.
// - forecast: LDL 값 예측(ldl-forecast, DR-031)의 평균 흐름 선과 참고 범위 띠를 점선으로 그린다. 실제 결과는 FutureCard가,
//   입력 전 미리보기는 "예시" 표시와 함께 쓴다. 백분위를 그대로 이은 선을 예측처럼 그리지 않는다(멘토 지적).
// - 160은 기존 상담 안내 기준선. 색은 판정처럼 보이지 않게 중립색과 앱 강조색만.
// - yearAxis(검사일부터 3년 카드, 2026-12-16 시안 B): 가로축을 "검사 때 · 1년 뒤 · 2년 뒤 · 3년 뒤"로 바꾸고, 색은 무엇인지만 구분한다
//   (나 = 주황 공, AI 예측(평균 흐름) = 파랑 선·점, 참고 범위 = 연한 파랑 띠). 값에 따라 색을 바꾸지 않는다(SR-012, #189).
//   2026-12-21: 범례 "비슷한 사람들 평균" → "AI 예측 (평균 흐름)" (명석님 제안). 선은 값 예측 모델 출력이라 "AI 예측"으로 부르되,
//   개인 변화는 거의 못 맞히므로(변화량 R² 0.07, DR-031) "평균 흐름"을 함께 적는다.
//   이름표는 말풍선 두 개(처음 값·3년 뒤 평균)만. 2026-12-17 간소화: 같은 나이 범위 띠는 빼고(나·평균 흐름·참고 범위 세 가지),
//   글자·이름표를 50~60대가 읽기 쉽게 키웠다(높이 244).
// - 세로축은 기본 70~210 mg/dL이고, 내 값·예측 범위가 벗어나면 그만큼 넓힌다 (끝에 붙여 그리면 실제 값과 위치가 어긋남, #170 시윤님 리뷰).
import pctTables from "../data/ldl_pct_by_age_v2.json";
import { useId } from "react";
import { useReveal } from "./motion";

export type LdlPoint = { age: number; ldl: number };
export type ForecastPoint = { age: number; ldl: number; lo?: number; hi?: number };

const AGES = Array.from({ length: 20 }, (_, i) => 40 + i); // 40~59 (표가 있는 나이)
const PCTS: number[] = pctTables.percentiles; // 2~98
const cut = (age: number, p: number) => (pctTables.pooled as Record<string, number[]>)[String(age)][PCTS.indexOf(p)];

const W = 340, H = 214, PAD = { l: 40, r: 12, t: 24, b: 28 };
const BASE_Y0 = 70, BASE_Y1 = 210;

/** 세로축 범위: 기본 70~210, 그릴 값이 벗어나면 20 단위로 넓힌다 */
function yRange(values: number[]): [number, number] {
  const v = values.filter((n) => Number.isFinite(n));
  const lo = Math.min(BASE_Y0, ...v.map((n) => Math.floor((n - 10) / 20) * 20));
  const hi = Math.max(BASE_Y1, ...v.map((n) => Math.ceil((n + 10) / 20) * 20));
  return [Math.max(0, lo), hi];
}

export function LdlTrajectory({ points, forecast, example = false, span = [40, 59], yearAxis = false }: {
  points: LdlPoint[];
  forecast?: ForecastPoint[];
  /** 가로축 나이 범위 (기본 40~59). 검사일부터 3년 카드는 검사 나이~예측 끝 나이만 크게 본다 */
  span?: [number, number];
  /** 입력 전 미리보기: 값이 예시라는 표시를 그래프 안에 넣는다 */
  example?: boolean;
  /** 가로축을 나이 대신 "검사 때 · 1년 뒤…"로 (span[0]이 검사 나이). 검사일부터 3년 카드용 */
  yearAxis?: boolean;
}) {
  const [A0, A1] = span;
  // 검사일부터 3년 그래프는 50~60대가 읽기 쉽게 글자·이름표를 키우고 높이도 조금 늘린다 (2026-12-17 오늘 화면 간소화)
  const HT = yearAxis ? 244 : H;
  const x = (age: number) => PAD.l + ((age - A0) / (A1 - A0)) * (W - PAD.l - PAD.r);
  const ages = AGES.filter((a) => a >= A0 && a <= A1);
  const ageTicks = A1 - A0 > 10 ? [40, 45, 50, 55, 59].filter((a) => a >= A0 && a <= A1) : ages;
  const uid = useId().replace(/:/g, "");
  const on = useReveal([points.map((p) => `${p.age}:${p.ldl}`).join(",")]);
  const pts = points.filter((p) => p.age >= 40 && p.age <= 59).sort((a, b) => a.age - b.age);
  const last = pts[pts.length - 1];
  const fc = (forecast ?? []).filter((p) => p.age >= 40 && p.age <= 59);
  const fcLine = last && fc.length ? [{ age: last.age, v: last.ldl }, ...fc.map((p) => ({ age: p.age, v: p.ldl }))] : [];
  // 예측 범위 띠: 마지막 검사 점(폭 0)에서 시작해 예측 점의 lo~hi로 벌어진다
  const fcPts: ForecastPoint[] = last ? [{ age: last.age, ldl: last.ldl, lo: last.ldl, hi: last.ldl }, ...fc] : [];
  const [Y0, Y1] = yRange([...pts.map((p) => p.ldl), ...fc.flatMap((p) => [p.ldl, p.lo ?? p.ldl, p.hi ?? p.ldl])]);
  const y = (v: number) => PAD.t + (1 - (Math.min(Math.max(v, Y0), Y1) - Y0) / (Y1 - Y0)) * (HT - PAD.t - PAD.b);
  // 범위 띠는 y(세로축)를 정한 뒤에 만든다 (전에는 y보다 먼저 불러 forecast에 lo·hi를 주면 화면이 멈췄다)
  const fcBand = fc.length && fc.every((p) => p.lo != null && p.hi != null)
    ? `M${fcPts.map((p) => `${x(p.age).toFixed(1)},${y(p.hi!).toFixed(1)}`).join("L")}L${fcPts.slice().reverse().map((p) => `${x(p.age).toFixed(1)},${y(p.lo!).toFixed(1)}`).join("L")}Z`
    : null;
  const bandPath = (lo: number, hi: number) => {
    const top = ages.map((a) => `${x(a).toFixed(1)},${y(cut(a, hi)).toFixed(1)}`);
    const bot = ages.slice().reverse().map((a) => `${x(a).toFixed(1)},${y(cut(a, lo)).toFixed(1)}`);
    return `M${top.join("L")}L${bot.join("L")}Z`;
  };
  const linePath = (ps: { age: number; v: number }[]) => ps.map((p, i) => `${i ? "L" : "M"}${x(p.age).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
  // 눈금은 40 간격(80·120·160·200…), 범위가 넓어지면 따라 늘어난다
  const ticks: number[] = [];
  for (let t = Math.ceil((Y0 + 1) / 40) * 40; t < Y1; t += 40) ticks.push(t);
  const yrLabel = (a: number) => (a === A0 ? "검사 때" : `${a - A0}년 뒤`);

  const label = pts.length
    ? `나이별 LDL-C 그래프(mg/dL). 같은 나이 한국 여성 범위 위에 내 검사 값 ${pts.map((p) => `만 ${p.age}세 ${p.ldl}`).join(", ")}${fc.length ? `, 예측 선 만 ${fc[fc.length - 1].age}세 ${fc[fc.length - 1].ldl}` : ""}. 160 mg/dL 상담 안내 기준선.`
    : "같은 나이 한국 여성의 나이별 LDL-C 범위 그래프";

  // 말풍선: 점 위에 두고, 위쪽 여백이 모자라면 아래로 (글자 수에 맞춰 폭을 잡는다). 두 그래프가 같이 쓴다
  const bubble = (cx: number, cy: number, text: string, kind: "me" | "fc", side: "right" | "left", prefer: "above" | "below") => {
    // 3년 그래프는 큰 이름표(글자 16): 한글은 글자 폭 1em, 숫자·공백은 약 0.62em으로 폭을 잡는다
    const fs = yearAxis ? 16 : 12.5;
    const w = yearAxis ? 18 + [...text].reduce((s, ch) => s + (/[가-힣]/.test(ch) ? fs : fs * 0.62), 0) : 14 + text.length * 7.6;
    const h = yearAxis ? 30 : 22;
    const fitsAbove = cy - h - 12 >= PAD.t - 6, fitsBelow = cy + h + 14 <= HT - PAD.b;
    const above = prefer === "above" ? fitsAbove || !fitsBelow : !fitsBelow && fitsAbove;
    const bx = side === "right" ? Math.min(cx + 4, W - PAD.r - w) : Math.max(PAD.l, cx - w + 8);
    const by = above ? cy - h - 10 : cy + 12;
    const tipX = Math.min(Math.max(cx, bx + 10), bx + w - 10);
    const tip = above ? `M${tipX - 5},${by + h} L${tipX},${by + h + 6} L${tipX + 5},${by + h} Z` : `M${tipX - 5},${by} L${tipX},${by - 6} L${tipX + 5},${by} Z`;
    return (
      <g className={`lt-bub lt-bub-${kind}`}>
        <rect x={bx} y={by} width={w} height={h} rx={h / 2} />
        <path d={tip} />
        <text x={bx + w / 2} y={by + h / 2 + fs * 0.36} textAnchor="middle">{text}</text>
      </g>
    );
  };
  // 나 = 주황 공 (두 그래프 공통). 같은 화면에서 같은 값을 다른 모양으로 그리지 않는다 (2026-12-17)
  const meDefs = (
    <>
      <radialGradient id={`ltMeBall${uid}`} cx=".35" cy=".3" r=".75">
        <stop offset="0" stopColor="#ffb27f" />
        <stop offset=".6" stopColor="#f47230" />
        <stop offset="1" stopColor="#c9521a" />
      </radialGradient>
      <filter id={`ltShadow${uid}`} x="-40%" y="-40%" width="180%" height="180%">
        <feDropShadow dx="0" dy="2" stdDeviation="2.2" floodColor="#000" floodOpacity=".2" />
      </filter>
    </>
  );

  if (yearAxis) {
    const end = fc[fc.length - 1];
    const me = pts[0];
    const yrAria = me
      ? `검사일부터 ${A1 - A0}년 LDL-C 그래프(mg/dL). 검사 때 내 값 ${me.ldl}${end ? `, AI 예측 평균 흐름으로 ${end.age - A0}년 뒤 약 ${end.ldl}` : ""}. 띠는 참고 범위, 160 mg/dL 상담 안내 기준선.`
      : label;
    // 평균 말풍선은 점 아래(160 기준선 이름표와 겹치지 않게), 내 값 말풍선은 점 위가 기본
    return (
      <figure className={`ldl-traj ldl-traj-yr${on ? " on" : ""}`} style={{ margin: 0 }}>
        <svg viewBox={`0 0 ${W} ${HT}`} width="100%" role="img" aria-label={yrAria}>
          <defs>
            <linearGradient id={`ltFcBand${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#5aa0ef" stopOpacity=".35" />
              <stop offset="1" stopColor="#257de0" stopOpacity=".08" />
            </linearGradient>
            {meDefs}
            <radialGradient id={`ltFcBall${uid}`} cx=".35" cy=".3" r=".75">
              <stop offset="0" stopColor="#8cc0f7" />
              <stop offset=".6" stopColor="#257de0" />
              <stop offset="1" stopColor="#175aa8" />
            </radialGradient>
            <filter id={`ltGlow${uid}`} x="-10%" y="-40%" width="120%" height="180%">
              <feDropShadow dx="0" dy="3" stdDeviation="3" floodColor="#257de0" floodOpacity=".3" />
            </filter>
          </defs>
          <text x={PAD.l - 6} y={10} textAnchor="end" className="lt-tick lt-unit">mg/dL</text>
          {ticks.map((v) => (
            <g key={v}>
              {v !== 160 && <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} className="lt-grid" />}
              <text x={PAD.l - 6} y={y(v) + 5} textAnchor="end" className="lt-tick">{v}</text>
            </g>
          ))}
          {/* 2026-12-17 간소화: 같은 나이 범위 배경 띠는 뺐다(나·평균 흐름·참고 범위 세 가지만). 같은 나이 비교는 검사 결과 카드 '자세히 보기' */}
          <line x1={PAD.l} x2={W - PAD.r} y1={y(160)} y2={y(160)} className="lt-ref-yr" />
          {ages.map((a) => (
            <text key={a} x={x(a)} y={HT - 8} textAnchor="middle" className={`lt-tick lt-yr${a === A0 || a === A1 ? " lt-yr-end" : ""}`}>{yrLabel(a)}</text>
          ))}

          {fcBand && <path d={fcBand} className="lt-fc-band-yr" fill={`url(#ltFcBand${uid})`} />}
          {fcLine.length > 1 && <path d={linePath(fcLine)} className="lt-fc-line-yr" filter={`url(#ltGlow${uid})`} />}
          {fc.map((p) => (
            <circle key={p.age} cx={x(p.age)} cy={y(p.ldl)} r={4.5} className="lt-fc-dot" fill={`url(#ltFcBall${uid})`} filter={`url(#ltShadow${uid})`} />
          ))}
          {end && bubble(x(end.age), y(end.ldl), `${example ? "예시 평균" : "평균"} ${end.ldl}`, "fc", "left", "below")}

          {me && (
            <g className="lt-me-yr">
              <circle cx={x(me.age)} cy={y(me.ldl)} r={9} fill={`url(#ltMeBall${uid})`} filter={`url(#ltShadow${uid})`} />
              {bubble(x(me.age), y(me.ldl), `${example ? "예시" : "나"} ${me.ldl}`, "me", "right", "above")}
            </g>
          )}
          {example && <text x={PAD.l + 6} y={PAD.t + 12} className="lt-example">예시 화면 · 실제 계산 아님</text>}
        </svg>
        <figcaption className="lt-legend">
          <span><i className="lt-sw lt-sw-ball" />{example ? "예시 검사 값" : "나 (검사 값)"}</span>
          {fc.length > 0 && <span><i className="lt-sw lt-sw-fcyr" />AI 예측 (평균 흐름)</span>}
          {fcBand && <span><i className="lt-sw lt-sw-fcband" />참고 범위</span>}
          {/* 그래프 안 이름표는 예측 선(≈160)·평균 말풍선과 겹쳐서 범례로 (2026-12-23) */}
          <span><i className="lt-sw lt-sw-ref" />160 상담 안내 기준</span>
        </figcaption>
      </figure>
    );
  }

  return (
    <figure className={`ldl-traj${on ? " on" : ""}`} style={{ margin: 0 }}>
      <svg viewBox={`0 0 ${W} ${HT}`} width="100%" role="img" aria-label={label}>
        <defs>{meDefs}</defs>
        <text x={PAD.l - 6} y={10} textAnchor="end" className="lt-tick">mg/dL</text>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} className={v === 160 ? "lt-ref" : "lt-grid"} />
            <text x={PAD.l - 6} y={y(v) + 3.5} textAnchor="end" className="lt-tick">{v}</text>
          </g>
        ))}
        <path d={bandPath(10, 90)} className="lt-band-outer" />
        <path d={bandPath(25, 75)} className="lt-band-inner" />
        <path d={linePath(ages.map((a) => ({ age: a, v: cut(a, 50) })))} className="lt-median" />
        {ageTicks.map((a) => (
          <text key={a} x={x(a)} y={HT - 8} textAnchor="middle" className="lt-tick">{a}세</text>
        ))}

        {fcBand && <path d={fcBand} className="lt-fc-band" />}
        {fcLine.length > 1 && <path d={linePath(fcLine)} className="lt-fc-line" />}
        {fc.length > 0 && (
          <text x={x(fc[fc.length - 1].age)} y={y(fc[fc.length - 1].ldl) - 8} textAnchor="end" className="lt-fc-label">
            {example ? "예시 흐름" : "평균 흐름"} {fc[fc.length - 1].ldl}
          </text>
        )}

        {pts.length > 1 && <path d={linePath(pts.map((p) => ({ age: p.age, v: p.ldl })))} className="lt-me-line" />}
        {pts.map((p, i) => {
          const isLast = i === pts.length - 1;
          // 말풍선은 점 위가 기본. 평균 흐름 이름표가 있거나 160 기준선 이름표 바로 아래면 점 아래로 (이름표끼리 겹치지 않게)
          const below = fc.length > 0 || (p.ldl < 160 && y(p.ldl) - y(160) < 28);
          return (
            <g key={`${p.age}-${i}`} className="lt-me">
              <circle cx={x(p.age)} cy={y(p.ldl)} r={isLast ? 9 : 6} fill={`url(#ltMeBall${uid})`} filter={`url(#ltShadow${uid})`} />
              {isLast && bubble(x(p.age), y(p.ldl), `${example ? "예시" : "나"} ${p.ldl}`, "me", x(p.age) > W - 90 ? "left" : "right", below ? "below" : "above")}
            </g>
          );
        })}
        {example && <text x={PAD.l + 6} y={PAD.t + 12} className="lt-example">예시 화면 · 실제 계산 아님</text>}
      </svg>
      <figcaption className="lt-legend">
        <span><i className="lt-sw lt-sw-ball" />{example ? "예시 검사 값" : "나 (검사 값)"}</span>
        <span><i className="lt-sw lt-sw-band" />같은 나이 여성 가운데 50%·80%</span>
        <span><i className="lt-sw lt-sw-med" />중앙값</span>
        {fc.length > 0 && <span><i className="lt-sw lt-sw-fc" />{example ? "예시 흐름" : "AI 예측 (평균 흐름)"}</span>}
        {/* 그래프 안 이름표는 360px에서 오른쪽이 잘려서 범례로 (2026-12-23) */}
        <span><i className="lt-sw lt-sw-ref" />160 mg/dL 상담 안내 기준</span>
      </figcaption>
    </figure>
  );
}
