import { useEffect, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { GuidanceCard } from "../components/ui";
import { useReveal } from "../components/motion";
import { weeklyRatesFromDashboard } from "../api/engagement";
import { buildGuidance } from "../logic/guidance";
import { addDays, fromKey, shortLabel, todayKey, weekKeys } from "../logic/dates";
import { bmiOf, datedCheckups, dotDate, latestWaist, latestWeight, waistSeries, type Measured } from "../logic/bodyTrends";
import { weeklyRates as w0 } from "../mocks/data";
import { useApp } from "../state/AppState";
import { hasHistoryBefore, overallWeekRate } from "../logic/notiStreak";
import { BP_WEEK_MIN_DAYS, averageBp, dayReadings, weeklyHomeBp } from "../logic/bpStats";
import type { BpReading } from "../types";

// 내 건강(대시보드, 4.7). 실측·기록 기반이며 예측 확률·추이는 표시하지 않는다 (REQ-DASH-001~005).
// 혈압·허리둘레·체중·LDL은 사용자가 남긴 기록과 넣은 검사 결과에서만 보여 주고, 없으면 "기록 없음"으로 둔다 (목업 값 미사용, REQ-DASH-005).
// - LDL-C: 검사마다 점 하나. 검사 사이를 선으로 잇지 않는다 (기록 없는 구간을 이어 그리지 않음).
// - 혈압: 가정혈압 선 + 검진에서 잰 값은 네모 점으로 따로. 검진값은 가정혈압 주간 평균에 넣지 않는다 (IN-064).
// - 허리둘레: 직접 잰 값과 검진값 중 실제 측정일이 가장 늦은 값을 최신값으로 쓰고 측정일을 적는다 (IN-063, DR-023).
// - BMI: 키·체중으로 계산한 참고값. 비만 단계 같은 판정 말은 붙이지 않는다 (SR-021).
type Period = 14 | 30 | 90 | 365;
const PERIODS: { d: Period; label: string }[] = [{ d: 14, label: "2주" }, { d: 30, label: "1달" }, { d: 90, label: "3달" }, { d: 365, label: "1년" }];

export default function MyHealth() {
  const nav = useNavigate();
  const { assessment, profile, logs, live, server, sv, selectedChallenges } = useApp();
  // 서버 모드: GET /dashboard 의 challenge_achievement_trends. 목업 모드: 시드 주간 달성률
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (live) sv.loadDashboard().catch((e) => setErr(e?.detail ?? "대시보드를 불러오지 못했어요."));
  }, [live]); // eslint-disable-line react-hooks/exhaustive-deps
  // 목업 예시 달성률은 지난 기록이 있는 가짜 사용자에게만 (새 사용자로 시작하면 빈칸)
  const weekly = live ? weeklyRatesFromDashboard(server.dashboard) : hasHistoryBefore(logs, weekKeys(todayKey())[0]) ? w0(overallWeekRate(selectedChallenges, logs, weekKeys(todayKey()))) : [];

  const t = todayKey();
  // 이번 주 막대만 진하게. 서버 대시보드는 지난주까지라 그때는 강조 없이 '지난 N주'로 적는다 (2026-12-22 UX 점검)
  const thisWeek = shortLabel(weekKeys(t)[0]);
  // 기간 버튼: 2주·1달·3달·1년. 혈압·허리둘레·체중 그래프에 함께 적용 (LDL은 검사가 드물어 전체 이력)
  const [days, setDays] = useState<Period>(14);
  const weekOn = useReveal([weekly.length]);
  const keys = Array.from({ length: days }, (_, i) => addDays(t, i - (days - 1)));
  const checkups = datedCheckups(assessment);
  // 같은 날 여러 번 잰 날은 그날 측정값들의 평균을 한 점으로 그리고, 점을 누르면 그날 값을 모두 보여 준다 (#275 후속)
  const bp = keys.map((k) => {
    const readings = dayReadings(logs, k);
    const a = averageBp(readings);
    return { date: shortLabel(k), sbp: a?.sbp ?? null, dbp: a?.dbp ?? null, readings };
  });
  // 검진 혈압은 위(수축기)만 있어도 보여 준다. 검진 API가 아래(이완기)를 아직 저장·응답하지 않는다 (#271 서버 모드 확인)
  const bpMarks = checkups
    .filter((c) => c.sbp != null && keys.includes(c.exam_date))
    .map((c) => ({ i: keys.indexOf(c.exam_date), sbp: c.sbp!, dbp: c.dbp ?? null }));
  const hasBp = bp.some((d) => d.sbp != null) || bpMarks.length > 0;
  // 이번 주 평균: 잰 날 5일 이상, 그 주 첫 측정일은 빼고 같은 날 여러 번 잰 값도 모두 (설계서 8장 G9, logic/bpStats.ts)
  const wk = weeklyHomeBp(logs, weekKeys());
  const ck = assessment.checkup;
  const lastCkBp = [...checkups].reverse().find((c) => c.sbp != null) ?? (ck?.sbp != null ? ck : null);

  const ldl = checkups.filter((c) => c.ldl != null).map((c) => ({ date: c.exam_date, v: c.ldl! }));
  const undatedLdl = ldl.length === 0 && ck?.ldl != null ? ck.ldl : null;

  const waist = latestWaist(logs, assessment);
  const waistByDate = new Map(waistSeries(logs, assessment).map((m) => [m.date, m]));
  const waistData = keys.map((k) => ({ label: shortLabel(k), v: waistByDate.get(k)?.v ?? null, checkup: waistByDate.get(k)?.source === "checkup" }));
  const weight = latestWeight(logs, assessment);
  const weightData = keys.map((k) => ({ label: shortLabel(k), v: logs.weightLog?.[k] ?? null }));
  const bmi = bmiOf(assessment.height_cm, weight?.v);

  return (
    <>
      <h1>내 건강</h1>
      <GuidanceCard items={buildGuidance(assessment, profile.sex)} />
      <div className="card">
        <h2>주간 챌린지 달성률{weekly.length > 0 && !weekly.some((w) => w.week === thisWeek) && <span className="sub" style={{ fontWeight: 400 }}> · 지난 {weekly.length}주</span>}</h2>
        {err && <div className="notice warn"><span>!</span><span>{err}</span></div>}
        {!err && weekly.length === 0 && <p className="sub" style={{ margin: 0 }}>기록 없음 · 챌린지를 시작하면 주마다 쌓여요.</p>}
        <div className="bars">
          {weekly.map((w, i) => (
            <div key={w.week} className={`bar${w.week === thisWeek ? " now" : ""}`}>
              {w.rate == null ? (
                <div className="b empty">-</div>
              ) : (
                <>
                  <span className="n">{w.rate}</span>
                  <div className="b" style={{ height: weekOn ? `${Math.max(8, w.rate * 0.8)}px` : 0 }} />
                </>
              )}
              <span>{w.week}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h2>LDL 콜레스테롤</h2>
        {ldl.length > 0 ? (
          <>
            <LdlChart points={ldl} />
            <p className="sub" style={{ margin: "6px 0 0" }}>
              {/* 최근 검사 값과, 그 값이 바로 전 검사보다 얼마나 바뀌었는지. 다른 검사와는 점을 눌러 최근 값과 비교 (LdlChart) */}
              최근 검사 <b>{ldl[ldl.length - 1].v} mg/dL</b> · {dotDate(ldl[ldl.length - 1].date)}
              {ldl.length >= 2 && <><br />{dotDate(ldl[ldl.length - 2].date)} 검사({ldl[ldl.length - 2].v} mg/dL)보다 {changeText(ldl[ldl.length - 1].v - ldl[ldl.length - 2].v)}</>}
            </p>
            {ldl.length === 1 && <p className="sub" style={{ margin: "4px 0 0" }}>검사 결과가 2번 이상 쌓이면 변화가 보여요.</p>}
          </>
        ) : undatedLdl != null ? (
          <p className="sub" style={{ margin: 0 }}>최근 검사: <b>{undatedLdl} mg/dL</b> · 검사일 없음</p>
        ) : (
          <p className="sub" style={{ margin: 0 }}>기록 없음 · 검진 결과를 넣으면 여기에 보여요.</p>
        )}
        {(ldl.length > 0 || undatedLdl != null) && (
          <p className="sub" style={{ margin: "4px 0 0", fontSize: "var(--fs-xs)" }}>검사한 날의 값이라 지금 상태와 다를 수 있어요.</p>
        )}
        {ldl.length === 0 && undatedLdl == null && (
          <button className="link" style={{ marginTop: 6, minHeight: 44 }} onClick={() => nav("/checkup")}>검진 결과 넣기 ›</button>
        )}
      </div>

      <div className="seg-mini" role="group" aria-label="그래프 기간 (혈압·허리둘레·체중)">
        {PERIODS.map((p) => (
          <button key={p.d} type="button" className={days === p.d ? "on" : ""} aria-pressed={days === p.d} onClick={() => setDays(p.d)}>{p.label}</button>
        ))}
      </div>
      <div className="card">
        <h2>혈압</h2>
        {hasBp ? (
          <>
            <BpChart data={bp} marks={bpMarks} />
            <div className="sub" style={{ margin: "6px 0 0" }}>
              ● 가정에서 잰 값 · □ 검진에서 잰 값
            </div>
          </>
        ) : (
          <p className="sub" style={{ margin: 0 }}>기록 없음 · 기록 탭에서 가정혈압을 남기면 여기에 보여요.</p>
        )}
        <p className="sub" style={{ margin: "6px 0 0" }}>
          이번 주 평균: {wk.avg
            ? <b>{wk.avg.sbp}/{wk.avg.dbp} mmHg</b>
            : `${BP_WEEK_MIN_DAYS}일 재면 보여 줘요 · 지금 ${wk.measuredDays}일`}
        </p>
        {/* 검진 혈압은 출처를 나눠 보여 주고 가정혈압 평균에는 넣지 않는다 (IN-064, REQ-LOG-002) */}
        {lastCkBp && (
          <p className="sub" style={{ margin: "4px 0 0" }}>
            최근 검진: {bpText(lastCkBp.sbp!, lastCkBp.dbp)}{lastCkBp.exam_date ? ` · ${dotDate(lastCkBp.exam_date)}` : ""}
          </p>
        )}
      </div>

      <div className="card">
        <h2>허리둘레 · 체중</h2>
        <div className="stat-grid" style={{ marginBottom: 6 }}>
          <div className="stat">
            <div className="k">허리둘레 (실측){waist.now ? ` · ${measuredLabel(waist.now)}` : ""}</div>
            {waist.now ? <div className="v">{waist.now.v}<span className="u">cm</span></div> : <div className="v" style={{ fontSize: "var(--fs-md)", color: "var(--muted)" }}>기록 없음</div>}
            {waist.now && waist.prev && <div className="k">지난 측정({measuredLabel(waist.prev)})보다 {signed(Math.round((waist.now.v - waist.prev.v) * 10) / 10)} cm</div>}
          </div>
          <div className="stat">
            <div className="k">BMI (키·체중으로 계산)</div>
            {bmi != null ? <div className="v">{bmi}</div> : <div className="v" style={{ fontSize: "var(--fs-md)", color: "var(--muted)" }}>{weight ? "키 정보 없음" : "기록 없음"}</div>}
            {bmi != null && weight && <div className="k">키 {assessment.height_cm}cm · 체중 {weight.v}kg ({measuredLabel(weight)}) 기준 참고값</div>}
          </div>
        </div>
        <h3 className="trend-h3">허리둘레</h3>
        {waistData.some((d) => d.v != null) ? (
          <SeriesChart data={waistData} unit="cm" color="var(--accent)" name="허리둘레" />
        ) : (
          <p className="sub" style={{ margin: 0 }}>이 기간에 잰 허리둘레가 없어요.</p>
        )}
        <h3 className="trend-h3">체중</h3>
        {weightData.some((d) => d.v != null) ? (
          <SeriesChart data={weightData} unit="kg" color="var(--sage)" name="체중" />
        ) : (
          <p className="sub" style={{ margin: 0 }}>이 기간에 남긴 체중 기록이 없어요.</p>
        )}
        <p className="sub" style={{ margin: "8px 0 0", fontSize: "var(--fs-xs)" }}>잰 날만 점으로 보여 줘요. 재지 않은 날은 비워 둬요.</p>
      </div>

      <button className="card list-row" style={{ width: "100%", textAlign: "left" }} onClick={() => nav("/report")}>
        <div className="ico">📄</div><div className="t">건강관리 리포트 (의료진 상담용)</div><span style={{ marginLeft: "auto" }}>›</span>
      </button>
    </>
  );
}

/** 검진 혈압 글자: 이완기압이 없으면 "수축기압 128 mmHg" */
const bpText = (sbp: number, dbp: number | null | undefined) => (dbp != null ? `${sbp}/${dbp} mmHg` : `수축기압 ${sbp} mmHg`);
/** 최근 값 - 그때 값 → "42 낮아졌어요" / "10 높아졌어요" / "같아요" */
const changeText = (d: number) => (d === 0 ? "같아요" : `${Math.abs(Math.round(d * 10) / 10)} ${d < 0 ? "낮아졌어요" : "높아졌어요"}`);
const signed = (n: number) => (n > 0 ? `+${n}` : String(n));
/** 측정일·출처: "12/18 실측", "6/12 검진", "가입 때 입력" */
function measuredLabel(m: Measured): string {
  if (m.source === "initial") return "가입 때 입력";
  if (!m.date) return "검진 · 날짜 없음";
  return `${shortLabel(m.date)} ${m.source === "checkup" ? "검진" : "실측"}`;
}

// LDL-C 검사값: 검사마다 점 하나. 검사 사이를 잇지 않는다 (REQ-DASH-005). 160·190 상담 안내는 검사 결과 카드(오늘 화면)에 있다.
// - 가로 위치는 검사일 간격에 맞춘다 (1년 간격과 1달 간격이 같은 거리로 보이지 않게, #271 시윤 리뷰).
// - 검사가 많아 글자가 겹치면 값·날짜 글자를 일부만 쓰고(최근 검사는 항상), 점을 누르면 그 검사의 값을 아래에 보여 준다.
function LdlChart({ points }: { points: { date: string; v: number }[] }) {
  const W = 300, H = 108, L = 30, R = W - 30;
  const vals = points.map((p) => p.v);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = Math.max(10, (hi - lo) * 0.2);
  const min = lo - pad, max = hi + pad;
  const ms = points.map((p) => fromKey(p.date).getTime());
  const span = ms[ms.length - 1] - ms[0];
  const xs = points.map((_, i) => (points.length === 1 || span === 0 ? (L + R) / 2 : L + ((ms[i] - ms[0]) / span) * (R - L)));
  const y = (v: number) => H - 24 - ((v - min) / (max - min)) * (H - 46);
  // 오른쪽(최근)부터 글자를 놓고, 이미 놓은 글자와 너무 가까우면 건너뛴다
  const keep = (gap: number) => {
    const out = new Set<number>();
    let lastX = Infinity;
    for (let i = points.length - 1; i >= 0; i--) if (lastX - xs[i] >= gap) { out.add(i); lastX = xs[i]; }
    return out;
  };
  const valueAt = keep(26), dateAt = keep(46);
  const last = points.length - 1;
  // 겹쳐서 빠진 날짜는 둘째 줄에 (첫 검사 날짜가 안 보이던 문제, 2026-12-22 UX 점검)
  const date2At = new Set<number>();
  { let lastX = Infinity; for (let i = last; i >= 0; i--) if (!dateAt.has(i) && lastX - xs[i] >= 46) { date2At.add(i); lastX = xs[i]; } }
  const VH = H + (date2At.size ? 12 : 0);
  const [pick, setPick] = useState<number | null>(null);
  const picked = pick != null ? points[pick] : null;
  const latest = points[points.length - 1]; // 비교 기준: 가장 최근 검사
  const dense = valueAt.size < points.length;
  return (
    <>
      <svg viewBox={`0 0 ${W} ${VH}`} width="100%" role="img" aria-label={`LDL 검사 결과 ${points.map((p) => `${dotDate(p.date)} ${p.v}`).join(", ")} mg/dL`}>
        <line x1="8" x2={W - 8} y1={H - 20} y2={H - 20} stroke="var(--line)" />
        {points.map((p, i) => (
          <g key={p.date} onClick={() => setPick(pick === i ? null : i)} style={{ cursor: "pointer" }} role="button" tabIndex={0}
            aria-label={`${dotDate(p.date)} 검사 ${p.v} mg/dL`}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPick(pick === i ? null : i); } }}>
            {/* 누르는 범위: 이웃 검사와의 가운데까지 (가까운 검사끼리 겹치지 않게) */}
            <rect x={i === 0 ? xs[i] - 14 : (xs[i - 1] + xs[i]) / 2} y="0" width={(i === last ? xs[i] + 14 : (xs[i] + xs[i + 1]) / 2) - (i === 0 ? xs[i] - 14 : (xs[i - 1] + xs[i]) / 2)} height={H - 20} fill="transparent" />
            <circle cx={xs[i]} cy={y(p.v)} r={i === last || pick === i ? 5 : 4} fill={i === last ? "var(--accent)" : "var(--card)"} stroke="var(--accent)" strokeWidth="2" />
            {(valueAt.has(i) || pick === i) && (
              <text x={xs[i]} y={y(p.v) - 9} fontSize="11" fontWeight={i === last ? 700 : 400} fill="var(--ink)" textAnchor="middle">{p.v}</text>
            )}
            {(dateAt.has(i) || date2At.has(i)) && (
              <text x={xs[i]} y={date2At.has(i) ? H + 7 : H - 5} fontSize="10" fill="var(--muted)" textAnchor={points.length > 1 && i === 0 ? "start" : i === last && points.length > 1 ? "end" : "middle"}
                dx={points.length > 1 && i === 0 ? -8 : i === last && points.length > 1 ? 8 : 0}>{dotDate(p.date)}</text>
            )}
          </g>
        ))}
      </svg>
      {(dense || pick != null || points.length >= 2) && (
        <p className="sub" style={{ margin: "2px 0 0", minHeight: 18 }} aria-live="polite">
          {picked ? (
            pick === points.length - 1
              ? <><b>{dotDate(picked.date)}</b> 검사 · {picked.v} mg/dL (최근)</>
              : <><b>{dotDate(picked.date)}</b> 검사 {picked.v} mg/dL → 최근 {latest.v} mg/dL, {changeText(latest.v - picked.v)}</>
          ) : points.length >= 2 ? "점을 누르면 최근 검사와 비교해 볼 수 있어요." : "점을 누르면 그 검사의 값을 볼 수 있어요."}
        </p>
      )}
    </>
  );
}

// 하루 한 값인 지표(허리둘레·체중). 이웃한 날끼리만 선으로 잇고, 잰 날은 점으로 보여 준다. 검진값은 네모 점.
function SeriesChart({ data, unit, color, name }: { data: { label: string; v: number | null; checkup?: boolean }[]; unit: string; color: string; name: string }) {
  const W = 300, H = 92;
  const vals = data.map((d) => d.v).filter((v): v is number => v != null);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = Math.max(1, (hi - lo) * 0.25);
  const min = Math.floor(lo - pad), max = Math.ceil(hi + pad);
  const [pick, setPick] = useState<number | null>(null);
  useEffect(() => setPick(null), [data.length]);
  const x = (i: number) => 30 + (i * (W - 38)) / Math.max(1, data.length - 1);
  const y = (v: number) => H - 14 - ((v - min) / (max - min)) * (H - 26);
  const segs: string[] = [];
  let cur = "";
  data.forEach((d, i) => {
    if (d.v == null) { if (cur) segs.push(cur); cur = ""; return; }
    cur += `${cur ? "L" : "M"}${x(i)},${y(d.v)} `;
  });
  if (cur) segs.push(cur);
  const step = (W - 38) / Math.max(1, data.length - 1);
  const picked = pick != null ? data[pick] : null;
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`${name} ${vals.length}번 잰 기록`}>
        {[min, max].map((g) => (
          <g key={g}>
            <line x1="30" x2={W - 8} y1={y(g)} y2={y(g)} stroke="var(--line)" />
            <text x="0" y={y(g) + 3.5} fontSize="10" fill="var(--muted)">{g}</text>
          </g>
        ))}
        {segs.filter((s) => s.includes("L")).map((s, i) => <path key={i} d={s} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />)}
        {data.map((d, i) => d.v == null ? null : (
          <g key={i} onClick={() => setPick(pick === i ? null : i)} style={{ cursor: "pointer" }} role="button" tabIndex={0}
            aria-label={`${d.label} ${d.v}${unit}${d.checkup ? " 검진" : ""}`}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPick(pick === i ? null : i); } }}>
            <rect x={x(i) - Math.max(8, step / 2)} y="0" width={Math.max(16, step)} height={H - 14} fill="transparent" />
            {d.checkup
              ? <rect x={x(i) - 4} y={y(d.v) - 4} width="8" height="8" fill="var(--card)" stroke={color} strokeWidth="2" />
              : <circle cx={x(i)} cy={y(d.v)} r={pick === i ? 4.5 : 3.5} fill={color} />}
          </g>
        ))}
        {[0, data.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 1} fontSize="10" fill="var(--muted)" textAnchor={i === 0 ? "start" : "end"}>{data[i].label}</text>
        ))}
      </svg>
      <p className="sub" style={{ margin: "2px 0 0", minHeight: 18 }} aria-live="polite">
        {picked?.v != null ? <><b>{picked.label}</b> · {picked.v} {unit}{picked.checkup ? " (검진)" : ""}</> : "점을 누르면 그날 값을 볼 수 있어요."}
      </p>
    </>
  );
}

// 기록 없는 날은 선을 끊는다 (임의로 이어 그리지 않음, REQ-DASH-005)
// 기간이 바뀌면 선을 왼쪽부터 다시 그린다. 점(30일 이하)을 누르면 그날 값을 보여 준다.
// marks: 검진에서 잰 혈압 (네모 점, 가정혈압 선과 잇지 않음)
function BpChart({ data, marks = [] }: { data: { date: string; sbp: number | null; dbp: number | null; readings?: BpReading[] }[]; marks?: { i: number; sbp: number; dbp: number | null }[] }) {
  // 세로축은 기본 60~170이고, 그보다 높거나 낮은 값이 있으면 넓힌다. 190/55·230 같은 안전 관련 값이 그래프 밖으로 나가지 않게.
  const W = 300, H = 110;
  const vals = [...data.flatMap((d) => [d.sbp, d.dbp]), ...marks.flatMap((m) => [m.sbp, m.dbp])].filter((v): v is number => v != null);
  const min = Math.min(60, Math.floor((Math.min(...vals, 60) - 5) / 10) * 10);
  const max = Math.max(170, Math.ceil((Math.max(...vals, 170) + 5) / 10) * 10);
  const grid = max >= 200 ? [80, 120, 160, 200] : [80, 120, 160];
  const [pick, setPick] = useState<number | null>(null);
  const on = useReveal([data.length]);
  useEffect(() => setPick(null), [data.length]);
  const R = 54; // 오른쪽 여백: 선 끝에 "수축기압"·"이완기압" 이름을 바로 붙인다 (범례 색 맞추기 대신)
  const x = (i: number) => 16 + (i * (W - 16 - R)) / Math.max(1, data.length - 1);
  const y = (v: number) => H - 14 - ((v - min) / (max - min)) * (H - 28);
  const dots = data.length <= 30;
  const segs = (key: "sbp" | "dbp") => {
    const out: string[] = [];
    let cur = "";
    data.forEach((d, i) => {
      const v = d[key];
      if (v == null) { if (cur) out.push(cur); cur = ""; return; }
      cur += `${cur ? "L" : "M"}${x(i)},${y(v)} `;
    });
    if (cur) out.push(cur);
    return out;
  };
  // 선 이름 위치: 각 선의 마지막 값 높이 (가정혈압이 없으면 마지막 검진 값). 두 이름이 겹치지 않게 12 이상 띄운다
  const lastOf = (key: "sbp" | "dbp") => {
    for (let i = data.length - 1; i >= 0; i--) { const v = data[i][key]; if (v != null) return v; }
    const m = [...marks].sort((a, b) => b.i - a.i).find((mk) => mk[key] != null);
    return m ? m[key] : null;
  };
  const ls = lastOf("sbp"), ld = lastOf("dbp");
  let lsY = ls != null ? y(ls) : null, ldY = ld != null ? y(ld) : null;
  if (lsY != null && ldY != null && ldY - lsY < 12) { const mid = (lsY + ldY) / 2; lsY = mid - 6; ldY = mid + 6; }
  const picked = pick != null ? data[pick] : null;
  const pickedMark = pick != null ? marks.find((m) => m.i === pick) : undefined;
  const hit = (i: number) => (
    <rect x={x(i) - Math.max(6, (W - 16 - R) / Math.max(1, data.length - 1) / 2)} y="0" width={Math.max(12, (W - 16 - R) / Math.max(1, data.length - 1))} height={H - 14} fill="transparent" />
  );
  const toggle = (i: number) => setPick(pick === i ? null : i);
  const onKey = (i: number) => (e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(i); } };
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`최근 ${data.length}일 혈압`}>
        {grid.map((g) => (
          <g key={g}>
            <line x1="16" x2={W - R + 4} y1={y(g)} y2={y(g)} stroke="var(--line)" />
            <text x="0" y={y(g) + 3.5} fontSize="10" fill="var(--muted)">{g}</text>
          </g>
        ))}
        {pick != null && <line x1={x(pick)} x2={x(pick)} y1="8" y2={H - 14} stroke="var(--muted)" strokeDasharray="2 2" />}
        {segs("sbp").map((d, i) => <path key={`s${data.length}-${i}`} d={d} pathLength={1} className={`bp-line${on ? " on" : ""}`} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />)}
        {segs("dbp").map((d, i) => <path key={`d${data.length}-${i}`} d={d} pathLength={1} className={`bp-line${on ? " on" : ""}`} fill="none" stroke="var(--sage)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />)}
        {dots && data.map((d, i) => d.sbp == null ? null : (
          <g key={i} onClick={() => toggle(i)} style={{ cursor: "pointer" }}
            role="button" tabIndex={0} aria-label={`${d.date} ${(d.readings?.length ?? 0) > 1 ? `${d.readings!.length}번 잰 평균 ` : ""}${d.sbp}/${d.dbp ?? "-"} mmHg`} onKeyDown={onKey(i)}>
            {/* 누르는 범위: 점 사이 간격만큼 (최소 12), 50·60대 손가락에 맞게 */}
            {hit(i)}
            <circle cx={x(i)} cy={y(d.sbp)} r={pick === i ? 4 : 2.5} fill="var(--accent)" />
            {d.dbp != null && <circle cx={x(i)} cy={y(d.dbp)} r={pick === i ? 4 : 2.5} fill="var(--sage)" />}
          </g>
        ))}
        {/* 기간이 길어 누르는 점을 숨길 때도, 하루만 잰 날이 선이 없어 사라지지 않게 작은 점은 남긴다 */}
        {!dots && data.map((d, i) => d.sbp == null ? null : (
          <g key={`p${i}`}>
            <circle cx={x(i)} cy={y(d.sbp)} r="1.6" fill="var(--accent)" />
            {d.dbp != null && <circle cx={x(i)} cy={y(d.dbp)} r="1.6" fill="var(--sage)" />}
          </g>
        ))}
        {marks.map((m) => (
          <g key={`m${m.i}`} onClick={() => toggle(m.i)} style={{ cursor: "pointer" }}
            role="button" tabIndex={0} aria-label={`${data[m.i].date} 검진 혈압 ${bpText(m.sbp, m.dbp)}`} onKeyDown={onKey(m.i)}>
            {hit(m.i)}
            <rect x={x(m.i) - 4} y={y(m.sbp) - 4} width="8" height="8" fill="var(--card)" stroke="var(--accent)" strokeWidth="2" />
            {m.dbp != null && <rect x={x(m.i) - 4} y={y(m.dbp) - 4} width="8" height="8" fill="var(--card)" stroke="var(--sage)" strokeWidth="2" />}
          </g>
        ))}
        {lsY != null && <text x={W - R + 8} y={lsY + 3.5} fontSize="10" fontWeight="600" fill="var(--accent)" aria-hidden="true">수축기압</text>}
        {ldY != null && <text x={W - R + 8} y={ldY + 3.5} fontSize="10" fontWeight="600" fill="var(--sage)" aria-hidden="true">이완기압</text>}
        {[0, Math.floor(data.length / 2), data.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 1} fontSize="10" fill="var(--muted)" textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"}>{data[i].date}</text>
        ))}
      </svg>
      <p className="sub" style={{ margin: "4px 0 0", minHeight: 18 }} aria-live="polite">
        {picked && (picked.sbp != null || pickedMark) ? (
          <>
            <b>{picked.date}</b>
            {picked.sbp != null && ((picked.readings?.length ?? 0) > 1
              ? <> · {picked.readings!.length}번 잰 평균 <b>{picked.sbp}/{picked.dbp}</b> mmHg
                  <span style={{ display: "block", fontSize: "var(--fs-xs)" }}>{picked.readings!.map((r) => `${r.sbp}/${r.dbp}`).join(" · ")}</span></>
              : <> · {picked.sbp}/{picked.dbp} mmHg</>)}
            {pickedMark && <> · 검진 {bpText(pickedMark.sbp, pickedMark.dbp)}</>}
          </>
        ) : dots || marks.length ? "점을 누르면 그날 값을 볼 수 있어요." : ""}
      </p>
    </>
  );
}
