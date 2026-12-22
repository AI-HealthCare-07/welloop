import { useState } from "react";
import { useApp } from "../state/AppState";
import { ApiError } from "../api/client";
import { askConfirm } from "./confirmDialog";
import type { SleepEntry } from "../types";
import { shortLabel, todayKey } from "../logic/dates";
import { checkSleep, durationLabel, latestSleep, manualSleep, markSlept, markWoke, pendingSleep, sleepMinutes, timeLabel } from "../logic/sleepLog";

// 기록 탭 수면·기상 시간 카드 (IN-067, REQ-LOG-007, 챌린지 설계서 v0.3 8장). 목표 시간·구슬·달성률은 두지 않는다.
// 가짜 데이터 모드는 이 기기에, 서버 모드는 API 28-5(POST /sleep-logs)에 저장한다 (2026-12-21, 501 → 서버 연결).
/** 수면 기록 상태 한 줄: 자는 중 / 마지막 기록 / 기록 없음 (기록 탭 목록 줄에도 쓴다) */
export function sleepStatusText(log: Record<string, SleepEntry> | undefined, short = false): string {
  const pending = pendingSleep(log);
  const last = latestSleep(log);
  const mins = last ? sleepMinutes(last.entry) : null;
  if (pending) return short ? `${timeLabel(pending.entry.slept_at!)}부터 자는 중` : `${timeLabel(pending.entry.slept_at!)}에 잠들었어요. 깨면 '일어났어요'를 눌러 주세요.`;
  if (last && mins != null) return short ? `${shortLabel(last.date)} · ${durationLabel(mins)}` : `${shortLabel(last.date)} · ${timeLabel(last.entry.slept_at!)} 잠 → ${timeLabel(last.entry.woke_at!)} 기상 · ${durationLabel(mins)}`;
  return "기록 없음";
}

export function SleepCard() {
  const { logs, setLogs, live, sv } = useApp();
  const [busy, setBusy] = useState(false);
  const [manual, setManual] = useState(false);
  const [slept, setSlept] = useState("23:00");
  const [woke, setWoke] = useState("07:00");
  const [err, setErr] = useState<string | null>(null);
  const log = logs.sleepLog;
  const pending = pendingSleep(log);
  const status = sleepStatusText(log);

  // 한 줄(일어난 날 기준) 저장: 서버 모드면 서버에 보내고 응답으로 바꾸고, 가짜 데이터 모드면 기기에만 둔다
  const commit = async (date: string, entry: SleepEntry): Promise<boolean> => {
    if (!live) { setLogs((l) => ({ ...l, sleepLog: { ...(l.sleepLog ?? {}), [date]: entry } })); return true; }
    setBusy(true);
    try {
      await sv.saveSleep({ log_date: date, slept_at: entry.slept_at, woke_at: entry.woke_at });
      return true;
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : "저장하지 못했어요. 잠시 뒤 다시 눌러 주세요.");
      return false;
    } finally {
      setBusy(false);
    }
  };
  const changed = (next: Record<string, SleepEntry>) => Object.entries(next).find(([d, e]) => log?.[d] !== e)!;

  // 자는 중에 다시 누르면 "잘게요"를 취소한다 (그 줄을 지움, 12/22 명석님 의견)
  // 스치다 눌려 잠든 시각이 지워지지 않게 한 번 묻는다 (#297 태은님 리뷰)
  const cancelSleep = async () => {
    if (!pending || !(await askConfirm(`${timeLabel(pending.entry.slept_at!)}에 누른 '잘게요'를 취소할까요?`, { ok: "취소하기", cancel: "그대로 두기" }))) return;
    setErr(null);
    if (!live) {
      setLogs((l) => { const { [pending.date]: _gone, ...rest } = l.sleepLog ?? {}; return { ...l, sleepLog: rest }; });
      return;
    }
    setBusy(true);
    try {
      await sv.deleteSleep(pending.date);
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : "취소하지 못했어요. 잠시 뒤 다시 눌러 주세요.");
    } finally {
      setBusy(false);
    }
  };
  const sleepNow = async () => {
    const r = markSlept(log);
    if ("error" in r) { setErr(r.error); return; }
    setErr(null);
    if (await commit(...changed(r.log))) setManual(false);
  };
  const wakeNow = async () => {
    const r = markWoke(log);
    if ("error" in r) { setErr(r.error); return; }
    setErr(null);
    if ("log" in r) { if (await commit(...changed(r.log))) setManual(false); return; }
    // 잘게요를 누르지 않았으면 잠든 시각을 직접 넣게 연다 (일어난 시각은 지금으로 채움)
    setWoke(timeLabel(new Date().toISOString()));
    setManual(true);
  };
  const saveManual = async () => {
    const day = todayKey();
    const t = manualSleep(day, slept, woke);
    const bad = checkSleep(t.slept, t.woke);
    if (bad) { setErr(bad); return; }
    setErr(null);
    if (await commit(day, { slept_at: t.slept.toISOString(), woke_at: t.woke.toISOString() })) setManual(false);
  };

  return (
    <div className="card">
      {/* 제목은 입력 화면(h1 "수면·기상 시간")에 있어서 상태만 */}
      <p className="sub" style={{ margin: "0 0 10px" }}>{status}</p>
      <div className="grid2">
        <button className={pending ? "primary" : "ghost"} disabled={busy} onClick={pending ? cancelSleep : sleepNow} aria-pressed={!!pending}>{pending ? <>자는 중<br /><small style={{ fontWeight: 400 }}>(누르면 취소)</small></> : "잘게요"}</button>
        <button className="ghost" disabled={busy} onClick={wakeNow}>일어났어요</button>
      </div>
      {!manual && (
        <button className="link" style={{ marginTop: 8, fontSize: "var(--fs-sm)", padding: "6px 0" }} onClick={() => { setErr(null); setManual(true); }}>버튼을 못 눌렀어요 · 시각 직접 넣기 ›</button>
      )}
      {manual && (
        <div style={{ marginTop: 10 }}>
          <p className="sub" style={{ margin: "0 0 6px" }}>오늘 아침 기준이에요. 잠든 시각이 낮 12시 이후면 어젯밤으로 저장해요.</p>
          <div className="grid2">
            <label className="field">잠든 시각<input type="time" value={slept} onChange={(e) => setSlept(e.target.value)} /></label>
            <label className="field">일어난 시각<input type="time" value={woke} onChange={(e) => setWoke(e.target.value)} /></label>
          </div>
          <div className="grid2" style={{ marginTop: 8 }}>
            <button className="ghost" onClick={() => { setManual(false); setErr(null); }}>취소</button>
            <button className="primary" disabled={busy} onClick={saveManual}>{busy ? "저장 중…" : "저장"}</button>
          </div>
        </div>
      )}
      {err && <div className="notice warn" style={{ marginTop: 8 }}><span>!</span><span>{err}</span></div>}
      <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>
        챌린지가 아니라 건강 기록이에요. 목표 시간은 없고, 잔 시간만 남겨요.
      </p>
    </div>
  );
}
