import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented } from "../components/ui";
import { api } from "../api/client";
import { records as initial } from "../mocks/data";
import { bpLevel } from "../logic/challenges";
import { todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";

// 기록 탭: 혈압·허리둘레·증상(MRS)·LDL, 복약, 수면. 수면은 챌린지가 아닌 건강 기록이다.
export default function Records() {
  const nav = useNavigate();
  const [r, setR] = useState(initial);
  const [med, setMed] = useState<"YES" | "NO" | "UNKNOWN">("NO");
  const { assessment, logs } = useApp();
  useEffect(() => { api.recordsSummary().then(setR); }, []);
  const todayBp = logs.homeBp?.[todayKey()];
  const bp = todayBp ?? r.bp;

  if (!assessment.consent_health_data) {
    return (
      <>
        <h1>기록</h1>
        <div className="notice"><span>ⓘ</span><span>혈압·허리둘레·증상 같은 건강 기록은 건강정보 수집·이용에 동의해야 쓸 수 있어요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정 › 동의 관리로 가기</button>
      </>
    );
  }

  return (
    <>
      <h1>기록</h1>
      <div className="stat-grid">
        <Stat ico="♥" k={todayBp ? "혈압 (오늘)" : "혈압"} v={`${bp.sbp}/${bp.dbp}`} u="mmHg" />
        <Stat ico="📏" k="허리둘레" v={String(r.waist_cm)} u="cm" />
        <Stat ico="💬" k="증상" v={String(r.mrs_total)} u="/ 44" />
        <Stat ico="⚗" k="LDL" v={String(r.ldl.value)} u="mg/dL" />
      </div>
      <div className="notice"><span>ⓘ</span><span>평균을 내려면 이번 주에 2일 더 재 주세요</span></div>
      <HomeBpCard />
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

// 가정혈압 입력 + 현재 증상 확인 (와이어프레임 14, SR-035).
// 증상 확인은 혈압 수치와 따로 처리하고, 증상이 있으면 수치와 관계없이 119 안내로 보낸다.
function HomeBpCard() {
  const nav = useNavigate();
  const { setLogs } = useApp();
  const [sbp, setSbp] = useState("");
  const [dbp, setDbp] = useState("");
  const [symptom, setSymptom] = useState<"YES" | "NO" | null>(null);
  const [result, setResult] = useState<"HIGH" | "LOW" | "OK" | null>(null);
  const valid = Number(sbp) >= 50 && Number(sbp) <= 300 && Number(dbp) >= 30 && Number(dbp) <= 200; // 입력 범위 (NFR-103과 별개)

  const save = () => {
    const s = Number(sbp), d = Number(dbp);
    const at = new Date().toTimeString().slice(0, 5);
    setLogs((l) => ({ ...l, homeBp: { ...(l.homeBp ?? {}), [todayKey()]: { sbp: s, dbp: d, at } } }));
    setResult(bpLevel(s, d));
  };

  return (
    <div className="card">
      <h2>오늘 혈압 기록</h2>
      <div className="grid2">
        <label className="field">수축기 (위)<input inputMode="numeric" value={sbp} onChange={(e) => { setSbp(e.target.value.replace(/\D/g, "")); setResult(null); }} placeholder="예: 128" /></label>
        <label className="field">이완기 (아래)<input inputMode="numeric" value={dbp} onChange={(e) => { setDbp(e.target.value.replace(/\D/g, "")); setResult(null); }} placeholder="예: 82" /></label>
      </div>
      <p style={{ margin: "10px 0 6px", fontWeight: 700 }}>지금 이런 증상이 있나요?</p>
      <p className="sub" style={{ margin: "0 0 6px" }}>가슴 통증·숨이 참·심한 두통·어지러움이나 쓰러질 것 같음·한쪽 팔다리 힘 빠짐·말이 어눌함</p>
      <Segmented options={[{ value: "YES", label: "있어요" }, { value: "NO", label: "없어요" }]} value={symptom as "YES" | "NO"} onChange={(v) => { setSymptom(v); if (v === "YES") nav("/emergency"); }} />
      <button className="primary" style={{ width: "100%", marginTop: 10 }} disabled={!valid || symptom !== "NO"} onClick={save}>저장하기</button>
      {result === "HIGH" && (
        <div className="notice warn" style={{ marginTop: 10 }}>
          <span>⚠</span>
          <span>혈압이 매우 높아요. 1~2분 쉬고 다시 재 보세요. 다시 재도 높으면 가능한 한 빨리 의료진에게 연락하세요. 혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요.</span>
        </div>
      )}
      {result === "LOW" && (
        <div className="notice warn" style={{ marginTop: 10 }}>
          <span>⚠</span>
          <span>혈압이 낮아요. 1~2분 쉬고 다시 재 보고, 어지러움 같은 증상과 변화를 살펴보세요. 증상이 계속되면 진료를 받아 보세요. 혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요.</span>
        </div>
      )}
      {result === "OK" && <div className="notice" style={{ marginTop: 10 }}><span>✓</span><span>오늘 혈압을 기록했어요.</span></div>}
    </div>
  );
}
