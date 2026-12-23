import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { smokingStreak } from "../logic/challenges";
import { addDays, todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";
import { Segmented } from "../components/ui";
import { useActiveItem, useMarbles } from "../state/views";
import amberImg from "../assets/retro/c_amber.png";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { NextMarble } from "../components/viz3";
import { BackBar, BackToClass, BoardTitle, ChallengeStatus } from "./Challenges";

// 금연 출석부 SMK-10 (챌린지 설계서 v0.3 5.3).
// - 흡연한 날·기록 없는 날은 표시 없는 빈칸. "결석·실패" 같은 표현을 쓰지 않는다 (SR-034).
// - "피웠다 / 안 피웠다"만 받는다. 개비 수는 받지 않는다.
// - 금연 의향(IN-050)은 초기 문진이 아니라 처음 시작할 때 한 번 묻는다. "없음"이어도 시작할 수 있다.
export default function Smoking() {
  const nav = useNavigate();
  const { logs, setLogs, assessment, update, live, sv } = useApp();
  const t = todayKey();
  const yesterday = addDays(t, -1);
  // 서버 모드: 배정은 POST /challenges/active(SMK-10, 금연 의향·시작일), 출석은 POST /activity-logs {is_done}.
  // 개근·정근은 GET /challenges/active 의 streak_days/total_days, 이번 주 칸은 같은 응답의 recent_days(최근 7일)를 쓴다.
  const uc = useActiveItem("SMK-10");
  const req = useAsync();
  const startedOn = live ? uc?.started_on : logs.smokingStartedOn; // 서버는 시작일 전 날짜의 기록을 받지 않는다
  const notYet = !!startedOn && startedOn > t;
  const local = smokingStreak(logs);
  const { streak, total } = live ? { streak: uc?.streak_days ?? 0, total: uc?.total_days ?? 0 } : local;
  const week = weekKeys(t); // 출석부는 이번 주(월~일) 한 줄만 보여 준다
  const marbles = useMarbles();
  const [intent, setIntent] = useState<"Y" | "N" | null>(null);
  const [startOn, setStartOn] = useState(t);

  const mark = (day: string, v: "NO_SMOKE" | "SMOKED") => {
    if (live) {
      if (!uc) return;
      req.run(async () => {
        await sv.logActivity({ log_date: day, user_challenge_id: uc.user_challenge_id, is_done: v === "NO_SMOKE" });
        setLogs((l) => ({ ...l, smoking: { ...l.smoking, [day]: v } }));
      });
      return;
    }
    setLogs((l) => ({ ...l, smoking: { ...l.smoking, [day]: v } }));
  };

  // 시작 화면: 금연 의향 → 시작일 (설계서 v0.3 5.3 "시작")
  if (live ? !uc : assessment.quit_intent == null) {
    return (
      <>
        <div className="titleback"><BackBar /><h1 className="dtitle">금연 출석부 시작하기</h1></div>
        <div className="card">
          <h2>지금 금연할 생각이 있으세요?</h2>
          <Segmented<"Y" | "N" | ""> options={[{ value: "Y", label: "있어요" }, { value: "N", label: "아직 없어요" }]} value={intent ?? ""} onChange={(v) => setIntent(v || null)} />
          {intent === "N" && (
            <div className="notice" style={{ marginTop: 10 }}>
              <span>☎</span>
              <span>
                괜찮아요, 그래도 출석부는 시작할 수 있어요. 금연 상담을 받아 볼까요?
                <button className="link" style={{ padding: 0, marginLeft: 4, color: "var(--accent)" }} onClick={() => nav("/challenges/smoking-help")}>금연 도움말 보기 ›</button>
              </span>
            </div>
          )}
        </div>
        <div className="card">
          <h2>언제부터 시작할까요?</h2>
          <label className="field">시작일
            <input type="date" value={startOn} min={yesterday} onChange={(e) => setStartOn(e.target.value || t)} />
          </label>
        </div>
        <button
          className="primary" style={{ width: "100%" }} disabled={intent == null || req.busy}
          onClick={() => {
            if (live) { req.run(() => sv.startSmoking(intent === "Y", startOn)); return; }
            update("quit_intent", intent === "Y"); setLogs((l) => ({ ...l, smokingStartedOn: startOn }));
          }}
        >출석부 시작하기</button>
        <ApiNotice error={req.error} />
      </>
    );
  }

  // 3일 이상 이어서 피웠다고 기록하면 도움말 버튼을 보여준다 (설계서 v0.3 5.3 "다시 피움")
  const smokedRun = (live && !!uc?.show_quit_support) || [0, 1, 2].every((n) => logs.smoking[addDays(t, -n)] === "SMOKED") || [1, 2, 3].every((n) => logs.smoking[addDays(t, -n)] === "SMOKED");

  return (
    <div className="rpage">
      {/* 갱지 출석부 (데모 디자인). 문구는 프로토타입 그대로 */}
      <div className="dhead smkhead">
        <span className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code="SMK-10" /></h1></span>
        <button className="chip" onClick={() => nav("/challenges/smoking-help")}>금연 도움말</button>
      </div>

      <div className="card">
        {/* 연속이 멈추면 "다시 시작해요"로 통일. 정근(누적)은 그대로 (REQ-CHAL-006) */}
        <div className="scount">
          <div><span className="dkick">개근</span><b>{streak === 0 && total > 0 ? <small>다시 시작해요</small> : <>{streak}<small>일째</small></>}</b></div>
          <div><span className="dkick">정근</span><b>{total}<small>일</small></b></div>
          <div className="samber"><img src={amberImg} alt="" /><span>호박색 구슬 {marbles.amber}개</span></div>
        </div>
        {notYet && <p className="sub" style={{ margin: "8px 0 0" }}>{startedOn}부터 시작해요.</p>}
      </div>

      <div className="sgrid" aria-label="이번 주 금연 출석부">
        {"월화수목금토일".split("").map((d) => <div key={d} className="sh">{d}</div>)}
        {week.map((k) => (
          <div key={k} className={`sc ${k === t ? "today" : ""}`} title={k}>
            {logs.smoking[k] === "NO_SMOKE" ? <span className="chul">출</span> : ""}
          </div>
        ))}
      </div>

      {!notYet && <div className="card">
        <h2>오늘 담배(전자담배 포함)를 피우지 않았나요?</h2>
        {logs.smoking[t] ? (
          // 기록 후: 결과를 한 줄로 크게 보여 주고, 고치기는 무엇으로 바뀌는지 보이는 테두리 버튼으로 (2026-12-21 가독성 개선안)
          <div className="smk-done">
            {logs.smoking[t] === "NO_SMOKE" ? (
              <p className="smk-ok">
                <span className="smk-check" aria-hidden>
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 8.5l3.2 3L13 4.5" /></svg>
                </span>
                오늘 출석했어요
              </p>
            ) : (
              <p className="sub" style={{ margin: 0 }}>괜찮아요, 다시 시작해요. 지금까지 지킨 날(정근)은 그대로예요.</p>
            )}
            {live ? (
              // 서버는 같은 날 다시 보내면 덮어쓴다
              <button className="ghost" disabled={req.busy} onClick={() => mark(t, logs.smoking[t] === "NO_SMOKE" ? "SMOKED" : "NO_SMOKE")}>
                {logs.smoking[t] === "NO_SMOKE" ? "피웠어요로 고치기" : "안 피웠어요로 고치기"}
              </button>
            ) : (
              <button className="ghost" onClick={() => setLogs((l) => { const s = { ...l.smoking }; delete s[t]; return { ...l, smoking: s }; })}>고치기</button>
            )}
          </div>
        ) : (
          <div className="grid2">
            <button className="primary" disabled={req.busy} onClick={() => mark(t, "NO_SMOKE")}>피우지 않았어요</button>
            <button className="ghost" disabled={req.busy} onClick={() => mark(t, "SMOKED")}>피웠어요</button>
          </div>
        )}
        <ApiNotice error={req.error} />
        {!logs.smoking[yesterday] && (!startedOn || yesterday >= startedOn) && (
          // 어제 기록 안내: 제목 한 줄 + 설명 한 줄 + 버튼. 위 큰 버튼("피우지 않았어요")과 말이 겹치지 않게 "어제 안 피웠어요"
          <div className="smk-yday">
            <p className="smk-yday-t">어제 기록이 비어 있어요</p>
            <p className="smk-yday-d">오늘까지 남기면 개근이 이어져요.</p>
            <button className="ghost" disabled={req.busy} onClick={() => mark(yesterday, "NO_SMOKE")}>어제 안 피웠어요</button>
          </div>
        )}
      </div>}
      <ChallengeStatus code="SMK-10" />
      {smokedRun && (
        <div className="notice">
          <span>☎</span>
          <span>
            금연 상담을 받아 볼까요?
            <button className="link" style={{ padding: 0, marginLeft: 4, color: "var(--accent)" }} onClick={() => nav("/challenges/smoking-help")}>금연 도움말 보기 ›</button>
          </span>
        </div>
      )}
      {/* 다음 호박색 구슬까지 남은 날 (#151) */}
      <NextMarble streak={streak} total={total} />
      <p className="sub" style={{ margin: 0 }}>다시 피워도 받은 구슬은 그대로예요.</p>
      <BackToClass />
    </div>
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
