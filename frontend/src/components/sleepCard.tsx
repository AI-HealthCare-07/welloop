import { useState } from "react";
import { useApp } from "../state/AppState";
import { shortLabel, todayKey } from "../logic/dates";
import { checkSleep, durationLabel, latestSleep, manualSleep, markSlept, markWoke, pendingSleep, sleepMinutes, timeLabel } from "../logic/sleepLog";

// 기록 탭 수면·기상 시간 카드 (IN-067, REQ-LOG-007, 챌린지 설계서 v0.3 8장). 목표 시간·구슬·달성률은 두지 않는다.
// 가짜 데이터 모드만 이 기기에 저장한다. 서버 모드는 API 28-5·28-6(POST·GET /sleep-logs)이 아직 501이라 버튼을 잠가 둔다.
export function SleepCard() {
  const { logs, setLogs, live } = useApp();
  const [manual, setManual] = useState(false);
  const [slept, setSlept] = useState("23:00");
  const [woke, setWoke] = useState("07:00");
  const [err, setErr] = useState<string | null>(null);
  const log = logs.sleepLog;
  const pending = pendingSleep(log);
  const last = latestSleep(log);
  const mins = last ? sleepMinutes(last.entry) : null;

  const status = pending
    ? `${timeLabel(pending.entry.slept_at!)}에 잠들었어요. 깨면 '일어났어요'를 눌러 주세요.`
    : last && mins != null
      ? `${shortLabel(last.date)} · ${timeLabel(last.entry.slept_at!)} 잠 → ${timeLabel(last.entry.woke_at!)} 기상 · ${durationLabel(mins)}`
      : "기록 없음";

  const sleepNow = () => {
    const r = markSlept(log);
    if ("error" in r) { setErr(r.error); return; }
    setErr(null); setManual(false); setLogs((l) => ({ ...l, sleepLog: r.log }));
  };
  const wakeNow = () => {
    const r = markWoke(log);
    if ("error" in r) { setErr(r.error); return; }
    setErr(null);
    if ("log" in r) { setManual(false); setLogs((l) => ({ ...l, sleepLog: r.log })); return; }
    // 잘게요를 누르지 않았으면 잠든 시각을 직접 넣게 연다 (일어난 시각은 지금으로 채움)
    setWoke(timeLabel(new Date().toISOString()));
    setManual(true);
  };
  const saveManual = () => {
    const day = todayKey();
    const t = manualSleep(day, slept, woke);
    const bad = checkSleep(t.slept, t.woke);
    if (bad) { setErr(bad); return; }
    setErr(null); setManual(false);
    setLogs((l) => ({ ...l, sleepLog: { ...(l.sleepLog ?? {}), [day]: { slept_at: t.slept.toISOString(), woke_at: t.woke.toISOString() } } }));
  };

  return (
    <div className="card">
      <div className="list-row" style={{ marginBottom: 10 }}>
        <div className="ico">🕒</div>
        <div><div className="t">수면·기상 시간</div><div className="d">{live ? "기록 없음" : status}</div></div>
      </div>
      <div className="grid2">
        <button className={pending ? "primary" : "ghost"} disabled={live} onClick={sleepNow} aria-pressed={!!pending}>{pending ? "자는 중 · 다시 누르면 지금으로" : "잘게요"}</button>
        <button className="ghost" disabled={live} onClick={wakeNow}>일어났어요</button>
      </div>
      {!live && !manual && (
        <button className="link" style={{ marginTop: 8, fontSize: "var(--fs-sm)", padding: "6px 0" }} onClick={() => { setErr(null); setManual(true); }}>버튼을 못 눌렀어요 · 시각 직접 넣기 ›</button>
      )}
      {!live && manual && (
        <div style={{ marginTop: 10 }}>
          <p className="sub" style={{ margin: "0 0 6px" }}>오늘 아침 기준이에요. 잠든 시각이 낮 12시 이후면 어젯밤으로 저장해요.</p>
          <div className="grid2">
            <label className="field">잠든 시각<input type="time" value={slept} onChange={(e) => setSlept(e.target.value)} /></label>
            <label className="field">일어난 시각<input type="time" value={woke} onChange={(e) => setWoke(e.target.value)} /></label>
          </div>
          <div className="grid2" style={{ marginTop: 8 }}>
            <button className="ghost" onClick={() => { setManual(false); setErr(null); }}>취소</button>
            <button className="primary" onClick={saveManual}>저장</button>
          </div>
        </div>
      )}
      {err && <div className="notice warn" style={{ marginTop: 8 }}><span>!</span><span>{err}</span></div>}
      <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>
        {live ? "수면 기록은 서버 준비 중이에요. 챌린지가 아니라 건강 기록이에요." : "챌린지가 아니라 건강 기록이에요. 목표 시간은 없고, 잔 시간만 남겨요."}
      </p>
    </div>
  );
}
