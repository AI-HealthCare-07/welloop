import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { GuidanceCard } from "../components/ui";
import { api } from "../api/client";
import { buildGuidance } from "../logic/guidance";
import { bpSeries as bp0, records as r0, weeklyRates as w0 } from "../mocks/data";
import { useApp } from "../state/AppState";

// 내 건강(대시보드, 4.7). 실측·기록 기반이며 예측 확률·추이는 표시하지 않는다 (REQ-DASH-001~005).
export default function MyHealth() {
  const nav = useNavigate();
  const { assessment } = useApp();
  const [weekly, setWeekly] = useState(w0);
  const [bp, setBp] = useState(bp0);
  const [r, setR] = useState(r0);
  useEffect(() => {
    api.weeklyChallengeRates().then(setWeekly);
    api.bloodPressure().then(setBp);
    api.recordsSummary().then(setR);
  }, []);

  return (
    <>
      <h1>내 건강</h1>
      <GuidanceCard items={buildGuidance(assessment)} />
      <div className="card">
        <h2>주간 달성률</h2>
        <div className="bars">
          {weekly.map((w) => (
            <div key={w.week} className="bar">
              {w.rate == null ? (
                <div className="b empty">-</div>
              ) : (
                <>
                  <span className="n">{w.rate}</span>
                  <div className="b" style={{ height: `${Math.max(8, w.rate * 0.8)}px` }} />
                </>
              )}
              <span>{w.week}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="card">
        <h2>혈압 · 2주</h2>
        <BpChart data={bp} />
        <div className="sub" style={{ margin: "6px 0 0" }}><span style={{ color: "var(--accent)" }}>●</span> 위 <span style={{ color: "var(--sage)" }}>●</span> 아래</div>
      </div>
      <div className="stat-grid">
        <div className="stat"><div className="k">LDL · {r.ldl.exam_date.slice(2).split("-").join(".")}</div><div className="v">{r.ldl.value}<span className="u">mg/dL</span></div></div>
        <div className="stat"><div className="k">허리둘레</div><div className="v">{r.waist_cm}<span className="u">cm</span></div><div className="k">{r.waist_delta > 0 ? "+" : ""}{r.waist_delta} cm</div></div>
      </div>
      <button className="card list-row" style={{ width: "100%", textAlign: "left" }} onClick={() => nav("/report")}>
        <div className="ico">📄</div><div className="t">건강관리 리포트 (의료진 상담용)</div><span style={{ marginLeft: "auto" }}>›</span>
      </button>
    </>
  );
}

// 기록 없는 날은 선을 끊는다 (임의로 이어 그리지 않음, REQ-DASH-005)
function BpChart({ data }: { data: { date: string; sbp: number | null; dbp: number | null }[] }) {
  const W = 300, H = 110, min = 60, max = 170;
  const x = (i: number) => 16 + (i * (W - 32)) / (data.length - 1);
  const y = (v: number) => H - 14 - ((v - min) / (max - min)) * (H - 28);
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
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="최근 2주 혈압">
      {[80, 120, 160].map((g) => (
        <g key={g}>
          <line x1="16" x2={W - 8} y1={y(g)} y2={y(g)} stroke="var(--line)" />
          <text x="0" y={y(g) + 3} fontSize="8" fill="var(--muted)">{g}</text>
        </g>
      ))}
      {segs("sbp").map((d, i) => <path key={`s${i}`} d={d} fill="none" stroke="var(--accent)" strokeWidth="2" />)}
      {segs("dbp").map((d, i) => <path key={`d${i}`} d={d} fill="none" stroke="var(--sage)" strokeWidth="2" />)}
      {data.map((d, i) => (
        <g key={i}>
          {d.sbp != null && <circle cx={x(i)} cy={y(d.sbp)} r="2.5" fill="var(--accent)" />}
          {d.dbp != null && <circle cx={x(i)} cy={y(d.dbp)} r="2.5" fill="var(--sage)" />}
        </g>
      ))}
      {[0, Math.floor(data.length / 2), data.length - 1].map((i) => (
        <text key={i} x={x(i)} y={H - 2} fontSize="8" fill="var(--muted)" textAnchor="middle">{data[i].date}</text>
      ))}
    </svg>
  );
}
