import { useNavigate } from "react-router-dom";
import { smokingStreak } from "../logic/challenges";
import { addDays, todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";

// 금연 출석부 SMK-10 (챌린지 설계서 v0.3 5.3).
// - 흡연한 날·기록 없는 날은 표시 없는 빈칸. "결석·실패" 같은 표현을 쓰지 않는다 (SR-034).
// - "피웠다 / 안 피웠다"만 받는다. 개비 수는 받지 않는다.
export default function Smoking() {
  const nav = useNavigate();
  const { logs, setLogs } = useApp();
  const t = todayKey();
  const yesterday = addDays(t, -1);
  const { streak, total } = smokingStreak(logs);
  const weeks = [-21, -14, -7, 0].map((off) => weekKeys(addDays(t, off)));

  const mark = (day: string, v: "NO_SMOKE" | "SMOKED") => setLogs((l) => ({ ...l, smoking: { ...l.smoking, [day]: v } }));

  return (
    <>
      <div className="board">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h1>금연 출석부</h1>
          <button className="chip" onClick={() => nav("/challenges/smoking-help")}>금연 도움말</button>
        </div>
        <p style={{ margin: "6px 0 10px", fontWeight: 700 }}>개근 {streak}일째 · 정근 {total}일</p>
        <div className="attend">
          {"월화수목금토일".split("").map((d) => <span key={d} className="h">{d}</span>)}
          {weeks.flat().map((k) => (
            <span key={k} className={`cell ${k === t ? "today" : ""}`} title={k}>
              {logs.smoking[k] === "NO_SMOKE" ? "출" : ""}
            </span>
          ))}
        </div>
      </div>

      <div className="card">
        <h2>오늘 담배(전자담배 포함)를 피우지 않았나요?</h2>
        {logs.smoking[t] ? (
          <p className="sub" style={{ margin: 0 }}>
            {logs.smoking[t] === "NO_SMOKE" ? "오늘 출석했어요." : "괜찮아요, 내일 다시 출석해요. 지금까지 지킨 날은 그대로예요."}
            <button className="link" onClick={() => setLogs((l) => { const s = { ...l.smoking }; delete s[t]; return { ...l, smoking: s }; })}>고치기</button>
          </p>
        ) : (
          <div className="grid2">
            <button className="primary" onClick={() => mark(t, "NO_SMOKE")}>피우지 않았어요</button>
            <button className="ghost" onClick={() => mark(t, "SMOKED")}>피웠어요</button>
          </div>
        )}
        {!logs.smoking[yesterday] && (
          <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>
            어제 기록이 비어 있어요. 오늘까지는 남길 수 있어요.
            <button className="link" onClick={() => mark(yesterday, "NO_SMOKE")}>어제 피우지 않았어요</button>
          </p>
        )}
      </div>
      <p className="sub">개근 5일마다, 정근 100일마다 호박색 구슬을 받아요. 다시 피워도 받은 구슬은 그대로예요.</p>
    </>
  );
}

// 금연 도움말 (설계서 5.3). 출처가 있는 안내만 둔다.
export function SmokingHelp() {
  const nav = useNavigate();
  return (
    <>
      <h1>금연 도움말</h1>
      <div className="card">
        <h2>혼자 하지 않아도 돼요</h2>
        <div className="notice"><span>☎</span><span>금연상담전화 <b className="copyable">1544-9030</b> (무료)</span></div>
        <div className="notice"><span>🏥</span><span>가까운 보건소 금연클리닉에서 상담과 금연 보조제를 받을 수 있어요.</span></div>
        <p className="sub" style={{ margin: 0 }}>담배를 줄이는 것보다 끊는 것을 목표로 해요 (이상지질혈증 진료지침 G1).</p>
      </div>
      <div className="card">
        <h2>간접흡연</h2>
        <p className="sub" style={{ margin: 0 }}>간접흡연은 안전한 양이 없어요. 집 안과 차 안에서는 피우지 않는 것이 가족을 지키는 방법이에요 (G12·G13).</p>
      </div>
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav(-1)}>돌아가기</button>
    </>
  );
}
