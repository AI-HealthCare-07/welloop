import { useNavigate } from "react-router-dom";
import { BpHoldCard, EvidenceLink, challengeIcon, pausedText } from "./ChallengePicker";
import { dietDayRate, glassDailyCap, type Code } from "../logic/challenges";
import { todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import { useChallengeViews, useLiveTodayStatus, useMarbles, useProgress } from "../state/views";

function todayLabel() {
  const d = new Date();
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${"일월화수목금토"[d.getDay()]})`;
}

const route: Record<Code, string> = {
  "DIT-10": "/challenges/diet",
  "SMK-10": "/challenges/smoking",
  "ACT-11": "/challenges/play/ACT-11",
  "ACT-12": "/challenges/play/ACT-12",
  "ACT-13": "/challenges/play/ACT-13",
};

// 챌린지 탭 "우리 반 교실" (설계서 v0.3 5.8). 뉴트로 테마는 이 탭에만 쓴다.
export default function Challenges() {
  const nav = useNavigate();
  const { selectedChallenges, logs } = useApp();
  const mine = useChallengeViews().filter((v) => selectedChallenges.includes(v.code));
  const views = mine.filter((v) => !v.locked);
  const paused = mine.filter((v) => v.locked); // 안전 조건으로 잠긴 고른 챌린지: 조용히 빼지 않고 안내 (REQ-CHAL-008)
  const t = todayKey();
  const weeklyProgress = useProgress(); // 서버 모드: GET /challenges/active
  const liveStatus = useLiveTodayStatus();

  const todayStatus = (code: Code): string => {
    if (liveStatus) return liveStatus(code);
    if (code === "DIT-10") { const r = dietDayRate(logs.diet[t]); return r == null ? "오늘 확인 전" : `오늘 ${Math.round(r * 5)}/5 지켰어요`; }
    if (code === "SMK-10") return logs.smoking[t] === "NO_SMOKE" ? "오늘 출석" : logs.smoking[t] === "SMOKED" ? "다시 시작해요" : "오늘 기록 전";
    const n = logs.rounds[t]?.[code] ?? 0;
    return n ? `오늘 ${n}판` : "오늘 아직";
  };

  return (
    <>
      <div className="board">
        <h1>우리 반 교실</h1>
        <p style={{ fontSize: 13, opacity: 0.85, margin: "4px 0 10px" }}>오늘 할 일을 칠판에 적어 뒀어요.</p>
        <p style={{ fontWeight: 700, margin: "0 0 6px" }}>· 오늘의 할 일 · {todayLabel()}</p>
        {views.length === 0 && paused.length === 0 ? (
          <p style={{ fontSize: 12, opacity: 0.7 }}>아직 고른 챌린지가 없어요.</p>
        ) : (
          <>
            {views.map((v) => (
              <div key={v.code} style={{ fontSize: 13, display: "flex", justifyContent: "space-between", padding: "3px 0" }}>
                <span>{challengeIcon[v.category]} {v.title}</span>
                <span style={{ opacity: 0.8 }}>{todayStatus(v.code)}</span>
              </div>
            ))}
            {paused.map((v) => (
              <div key={v.code} style={{ fontSize: 13, display: "flex", justifyContent: "space-between", padding: "3px 0", opacity: 0.7 }}>
                <span>🔒 {v.title}</span>
                <span>쉬는 중</span>
              </div>
            ))}
          </>
        )}
      </div>

      <BpHoldCard />
      {paused.map((v) => (
        <div key={v.code} className="card list-row locked">
          <div className="ico">🔒</div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="t">{v.title}</div>
            <div className="d" style={{ color: "var(--warn-ink)", fontWeight: 600 }}>{pausedText(v)}</div>
            <div className="d">{v.locked}</div>
          </div>
        </div>
      ))}

      {views.map((v) => {
        const p = weeklyProgress(v.code);
        return (
          <div key={v.code} className="card list-row" role="button" tabIndex={0} style={{ width: "100%", textAlign: "left", cursor: "pointer" }}
            onClick={() => nav(route[v.code])} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) nav(route[v.code]); }}>
            <div className="ico">{challengeIcon[v.category]}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="t">{v.title} <EvidenceLink code={v.code} /></div>
              <div className="d">{p.label}</div>
              {p.target != null && (
                <div className="meter" aria-label={`이번 주 ${p.rate == null ? "기록이 없어요" : Math.round(p.rate * 100) + "%"}`}>
                  <span style={{ width: `${(p.rate ?? 0) * 100}%` }} />
                </div>
              )}
            </div>
            <span className="chip solid">{v.game ? "한 판 하기" : v.code === "DIT-10" ? "기록하기" : "출석"}</span>
          </div>
        );
      })}

      <MarbleBag />
      <div className="choices">
        <button className="ghost" onClick={() => nav("/challenges/pick")}>챌린지 고르기·바꾸기 →</button>
        <button className="ghost" onClick={() => nav("/challenges/report-card")}>생활통지표 보기 →</button>
        <button className="ghost" onClick={() => nav("/challenges/guide")}>챌린지 안내서 (근거·설명) →</button>
        <button className="ghost" onClick={() => nav("/community")}>커뮤니티 (P2 준비 중) →</button>
      </div>
    </>
  );
}

export function MarbleBag({ title = "구슬 주머니", note = "실천하면 모여요" }: { title?: string; note?: string }) {
  const { server } = useApp();
  const m = useMarbles(); // 서버 모드: GET /marbles
  const cap = server.marbles?.today_glass_status.daily_limit ?? glassDailyCap();
  const items = [
    { kind: "유리구슬", count: m.glass, desc: `게임 한 판마다 · 하루 ${cap}개까지`, color: "#5b8db8" },
    { kind: "사이다 구슬", count: m.cider, desc: "도시락 확인한 날", color: "#7fae5a" },
    { kind: "호박색 구슬", count: m.amber, desc: "개근 5일 · 정근 100일", color: "#d9822b" },
  ];
  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <h2>{title}</h2>
        <span className="sub" style={{ margin: 0 }}>{note}</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, textAlign: "center" }}>
        {items.map((x) => (
          <div key={x.kind}>
            <div style={{ background: "var(--board)", border: "4px solid var(--board-frame)", borderRadius: 6, height: 64, display: "grid", placeItems: "center" }}>
              <span style={{ width: 28, height: 28, borderRadius: "50%", background: x.color, display: "block", boxShadow: "inset -4px -4px 0 rgba(0,0,0,.15)" }} />
            </div>
            <div style={{ fontSize: 18, fontFamily: "Georgia, serif" }}>{x.count}</div>
            <div style={{ fontSize: 11, fontWeight: 600 }}>{x.kind}</div>
            <div style={{ fontSize: 10, color: "var(--muted)" }}>{x.desc}</div>
          </div>
        ))}
      </div>
      <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>
        모은 구슬 {m.total}개 · 돈이나 경품으로 바꾸지 않고, 모은 구슬 수는 줄지 않아요.
      </p>
    </div>
  );
}
