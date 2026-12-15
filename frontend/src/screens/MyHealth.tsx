import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { GuidanceCard } from "../components/ui";
import { useReveal } from "../components/motion";
import { weeklyRatesFromDashboard } from "../api/engagement";
import { buildGuidance } from "../logic/guidance";
import { addDays, shortLabel, todayKey, weekKeys } from "../logic/dates";
import { weeklyRates as w0 } from "../mocks/data";
import { useApp } from "../state/AppState";
import { hasHistoryBefore } from "../logic/notiStreak";

// 내 건강(대시보드, 4.7). 실측·기록 기반이며 예측 확률·추이는 표시하지 않는다 (REQ-DASH-001~005).
// 혈압·허리둘레·LDL은 사용자가 남긴 기록에서만 보여 주고, 없으면 "기록 없음"으로 둔다 (목업 값 미사용, REQ-DASH-005).
export default function MyHealth() {
  const nav = useNavigate();
  const { assessment, profile, logs, live, server, sv } = useApp();
  // 서버 모드: GET /dashboard 의 challenge_achievement_trends. 목업 모드: 시드 주간 달성률
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (live) sv.loadDashboard().catch((e) => setErr(e?.detail ?? "대시보드를 불러오지 못했어요."));
  }, [live]); // eslint-disable-line react-hooks/exhaustive-deps
  // 목업 예시 달성률은 지난 기록이 있는 가짜 사용자에게만 (새 사용자로 시작하면 빈칸)
  const weekly = live ? weeklyRatesFromDashboard(server.dashboard) : hasHistoryBefore(logs, weekKeys(todayKey())[0]) ? w0() : [];

  const t = todayKey();
  // 기간 버튼: 2주·1달·3달 (2026-12-10 인터페이스 개선 1단계)
  const [days, setDays] = useState<14 | 30 | 90>(14);
  const weekOn = useReveal([weekly.length]);
  const bp = Array.from({ length: days }, (_, i) => {
    const k = addDays(t, i - (days - 1));
    const v = logs.homeBp?.[k];
    return { date: shortLabel(k), sbp: v?.sbp ?? null, dbp: v?.dbp ?? null };
  });
  const hasBp = bp.some((d) => d.sbp != null);
  const weekBp = weekKeys().map((k) => logs.homeBp?.[k]).filter((v): v is NonNullable<typeof v> => !!v);
  const weekAvg = weekBp.length >= 3 // 최소 관측 3일 (TBD-013 제안, 평균 방식 TBD-024)
    ? `${Math.round(weekBp.reduce((s, v) => s + v.sbp, 0) / weekBp.length)}/${Math.round(weekBp.reduce((s, v) => s + v.dbp, 0) / weekBp.length)}`
    : null;

  const ck = assessment.checkup;
  const waistKeys = Object.keys(logs.waistLog ?? {}).sort();
  const waistNow = waistKeys.length ? logs.waistLog![waistKeys[waistKeys.length - 1]] : ck?.waist_cm ?? null;
  const waistDelta = waistKeys.length >= 2
    ? Math.round((logs.waistLog![waistKeys[waistKeys.length - 1]] - logs.waistLog![waistKeys[waistKeys.length - 2]]) * 10) / 10
    : null;

  return (
    <>
      <h1>내 건강</h1>
      <GuidanceCard items={buildGuidance(assessment, profile.sex)} />
      <div className="card">
        <h2>주간 달성률</h2>
        {err && <div className="notice warn"><span>!</span><span>{err}</span></div>}
        {!err && weekly.length === 0 && <p className="sub" style={{ margin: 0 }}>기록 없음 · 챌린지를 시작하면 주마다 쌓여요.</p>}
        <div className="bars">
          {weekly.map((w, i) => (
            <div key={w.week} className={`bar${i === weekly.length - 1 ? " now" : ""}`}>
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
        <h2>혈압</h2>
        <div className="seg-mini" role="group" aria-label="기간">
          {([14, 30, 90] as const).map((d) => (
            <button key={d} type="button" className={days === d ? "on" : ""} aria-pressed={days === d} onClick={() => setDays(d)}>
              {d === 14 ? "2주" : d === 30 ? "1달" : "3달"}
            </button>
          ))}
        </div>
        {hasBp ? (
          <>
            <BpChart data={bp} />
            <div className="sub" style={{ margin: "6px 0 0" }}><span style={{ color: "var(--accent)" }}>●</span> 위 <span style={{ color: "var(--sage)" }}>●</span> 아래</div>
          </>
        ) : (
          <p className="sub" style={{ margin: 0 }}>기록 없음 · 기록 탭에서 가정혈압을 남기면 여기에 보여요.</p>
        )}
        <p className="sub" style={{ margin: "6px 0 0" }}>이번 주 평균: {weekAvg ? `${weekAvg} mmHg (${weekBp.length}일)` : `기록 없음 (3일 이상 재면 보여요)`}</p>
        {/* 검진 혈압은 출처를 나눠 보여 주고 가정혈압 평균에는 넣지 않는다 (IN-064, REQ-LOG-002) */}
        {ck?.sbp != null && ck.dbp != null && (
          <p className="sub" style={{ margin: "4px 0 0" }}>
            검진 혈압: {ck.sbp}/{ck.dbp} mmHg{ck.exam_date ? ` · ${ck.exam_date} 검진에서 잰 값` : ""} · 위 평균에는 넣지 않아요
          </p>
        )}
      </div>
      <div className="stat-grid">
        <div className="stat">
          <div className="k">LDL{ck?.ldl != null && ck.exam_date ? ` · ${ck.exam_date.slice(2).split("-").join(".")}` : ""}</div>
          {ck?.ldl != null ? <div className="v">{ck.ldl}<span className="u">mg/dL</span></div> : <div className="v" style={{ fontSize: "var(--fs-md)", color: "var(--muted)" }}>기록 없음</div>}
        </div>
        <div className="stat">
          <div className="k">허리둘레 (실측)</div>
          {waistNow != null ? <div className="v">{waistNow}<span className="u">cm</span></div> : <div className="v" style={{ fontSize: "var(--fs-md)", color: "var(--muted)" }}>기록 없음</div>}
          {waistDelta != null && <div className="k">지난 기록보다 {waistDelta > 0 ? "+" : ""}{waistDelta} cm</div>}
        </div>
      </div>
      <button className="card list-row" style={{ width: "100%", textAlign: "left" }} onClick={() => nav("/report")}>
        <div className="ico">📄</div><div className="t">건강관리 리포트 (의료진 상담용)</div><span style={{ marginLeft: "auto" }}>›</span>
      </button>
    </>
  );
}

// 기록 없는 날은 선을 끊는다 (임의로 이어 그리지 않음, REQ-DASH-005)
// 기간이 바뀌면 선을 왼쪽부터 다시 그린다. 점(30일 이하)을 누르면 그날 값을 보여 준다.
function BpChart({ data }: { data: { date: string; sbp: number | null; dbp: number | null }[] }) {
  // 세로축은 기본 60~170이고, 그보다 높거나 낮은 값이 있으면 넓힌다. 190/55·230 같은 안전 관련 값이 그래프 밖으로 나가지 않게.
  const W = 300, H = 110;
  const vals = data.flatMap((d) => [d.sbp, d.dbp]).filter((v): v is number => v != null);
  const min = Math.min(60, Math.floor((Math.min(...vals, 60) - 5) / 10) * 10);
  const max = Math.max(170, Math.ceil((Math.max(...vals, 170) + 5) / 10) * 10);
  const grid = max >= 200 ? [80, 120, 160, 200] : [80, 120, 160];
  const [pick, setPick] = useState<number | null>(null);
  const on = useReveal([data.length]);
  useEffect(() => setPick(null), [data.length]);
  const x = (i: number) => 16 + (i * (W - 32)) / Math.max(1, data.length - 1);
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
  const picked = pick != null ? data[pick] : null;
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`최근 ${data.length}일 혈압`}>
        {grid.map((g) => (
          <g key={g}>
            <line x1="16" x2={W - 8} y1={y(g)} y2={y(g)} stroke="var(--line)" />
            <text x="0" y={y(g) + 3.5} fontSize="10" fill="var(--muted)">{g}</text>
          </g>
        ))}
        {pick != null && <line x1={x(pick)} x2={x(pick)} y1="8" y2={H - 14} stroke="var(--muted)" strokeDasharray="2 2" />}
        {segs("sbp").map((d, i) => <path key={`s${data.length}-${i}`} d={d} pathLength={1} className={`bp-line${on ? " on" : ""}`} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />)}
        {segs("dbp").map((d, i) => <path key={`d${data.length}-${i}`} d={d} pathLength={1} className={`bp-line${on ? " on" : ""}`} fill="none" stroke="var(--sage)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />)}
        {dots && data.map((d, i) => d.sbp == null ? null : (
          <g key={i} onClick={() => setPick(pick === i ? null : i)} style={{ cursor: "pointer" }}
            role="button" tabIndex={0} aria-label={`${d.date} ${d.sbp}/${d.dbp ?? "-"} mmHg`}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPick(pick === i ? null : i); } }}>
            {/* 누르는 범위: 점 사이 간격만큼 (최소 12), 50·60대 손가락에 맞게 */}
            <rect x={x(i) - Math.max(6, (W - 32) / Math.max(1, data.length - 1) / 2)} y="0" width={Math.max(12, (W - 32) / Math.max(1, data.length - 1))} height={H - 14} fill="transparent" />
            <circle cx={x(i)} cy={y(d.sbp)} r={pick === i ? 4 : 2.5} fill="var(--accent)" />
            {d.dbp != null && <circle cx={x(i)} cy={y(d.dbp)} r={pick === i ? 4 : 2.5} fill="var(--sage)" />}
          </g>
        ))}
        {[0, Math.floor(data.length / 2), data.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 1} fontSize="10" fill="var(--muted)" textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"}>{data[i].date}</text>
        ))}
      </svg>
      <p className="sub" style={{ margin: "4px 0 0", minHeight: 18 }} aria-live="polite">
        {picked?.sbp != null ? <><b>{picked.date}</b> · {picked.sbp}/{picked.dbp} mmHg</> : dots ? "점을 누르면 그날 값을 볼 수 있어요." : ""}
      </p>
    </>
  );
}
