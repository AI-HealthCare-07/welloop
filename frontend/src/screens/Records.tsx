import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented } from "../components/ui";
import { api } from "../api/client";
import { records as initial } from "../mocks/data";

// 기록 탭: 혈압·허리둘레·증상(MRS)·LDL, 복약, 수면. 수면은 챌린지가 아닌 건강 기록이다.
export default function Records() {
  const nav = useNavigate();
  const [r, setR] = useState(initial);
  const [med, setMed] = useState<"YES" | "NO" | "UNKNOWN">("NO");
  useEffect(() => { api.recordsSummary().then(setR); }, []);

  return (
    <>
      <h1>기록</h1>
      <div className="stat-grid">
        <Stat ico="♥" k="혈압" v={`${r.bp.sbp}/${r.bp.dbp}`} u="mmHg" />
        <Stat ico="📏" k="허리둘레" v={String(r.waist_cm)} u="cm" />
        <Stat ico="💬" k="증상" v={String(r.mrs_total)} u="/ 44" />
        <Stat ico="⚗" k="LDL" v={String(r.ldl.value)} u="mg/dL" />
      </div>
      <div className="notice"><span>ⓘ</span><span>평균을 내려면 이번 주에 2일 더 재 주세요</span></div>
      <button className="ghost" style={{ width: "100%", marginBottom: 12 }} onClick={() => nav("/checkup")}>🩺 검진 결과 넣기 (사진·PDF·직접)</button>
      <div className="card">
        <div className="list-row" style={{ marginBottom: 10 }}><div className="ico">💊</div><div className="t">콜레스테롤 약</div></div>
        <Segmented options={[{ value: "YES", label: "먹어요" }, { value: "NO", label: "안 먹어요" }, { value: "UNKNOWN", label: "모름" }]} value={med} onChange={setMed} />
      </div>
      <div className="card">
        <div className="list-row" style={{ marginBottom: 10 }}>
          <div className="ico">🕒</div>
          <div><div className="t">수면·기상 시간</div><div className="d">☾ {r.sleep.slept} → {r.sleep.woke}</div></div>
        </div>
        <div className="grid2">
          <button className="ghost">잘게요</button>
          <button className="ghost">일어났어요</button>
        </div>
        <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>챌린지가 아니라 건강 기록이에요</p>
      </div>
    </>
  );
}

function Stat({ ico, k, v, u }: { ico: string; k: string; v: string; u: string }) {
  return (
    <div className="stat">
      <div className="ico" style={{ width: 30, height: 30, borderRadius: 8, background: "var(--accent-soft)", display: "grid", placeItems: "center", marginBottom: 6 }}>{ico}</div>
      <div className="k">{k}</div>
      <div className="v">{v}<span className="u">{u}</span></div>
    </div>
  );
}
