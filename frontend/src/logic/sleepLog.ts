// 수면·기상 시간 건강 기록 (IN-067, REQ-LOG-007, 챌린지 설계서 v0.3 8장). 챌린지가 아니라 목표 수면 시간·구슬·달성률이 없다.
// 서버 sleep_logs와 같은 모양: 하루 한 줄(log_date = 일어난 날), 잠든·일어난 시각은 선택,
// 둘 다 있을 때만 잔 시간을 계산하고 일어난 시각은 잠든 시각보다 늦어야 한다 ("잘게요"만 누른 줄은 woke_at 없음).
import { addDays, toKey } from "./dates";
import type { SleepEntry } from "../types";

export type SleepLog = Record<string, SleepEntry>;

/** 잠든 시각에서 일어날 날(log_date)을 정한다: 낮 12시 이후에 잤으면 다음 날 아침, 새벽에 잤으면 그날 아침. */
export function wakeDateFor(slept: Date): string {
  const k = toKey(slept);
  return slept.getHours() >= 12 ? addDays(k, 1) : k;
}

/** 아직 "일어났어요"를 누르지 않은 줄 (최근 18시간 안에 잠든 것만) */
export function pendingSleep(log: SleepLog | undefined, now = new Date()): { date: string; entry: SleepEntry } | null {
  if (!log) return null;
  const hit = Object.entries(log)
    .filter(([, e]) => e.slept_at && !e.woke_at && now.getTime() - new Date(e.slept_at).getTime() < 18 * 3600_000)
    .sort(([a], [b]) => b.localeCompare(a))[0];
  return hit ? { date: hit[0], entry: hit[1] } : null;
}

/** 일어난 시각까지 있는 가장 최근 줄 */
export function latestSleep(log: SleepLog | undefined): { date: string; entry: SleepEntry } | null {
  if (!log) return null;
  const hit = Object.entries(log).filter(([, e]) => e.slept_at && e.woke_at).sort(([a], [b]) => b.localeCompare(a))[0];
  return hit ? { date: hit[0], entry: hit[1] } : null;
}

/** 잔 시간(분). 둘 중 하나라도 없으면 null. 서버 sleep_hours(소수 1자리)는 이 값 / 60 */
export function sleepMinutes(e: SleepEntry): number | null {
  if (!e.slept_at || !e.woke_at) return null;
  return Math.round((new Date(e.woke_at).getTime() - new Date(e.slept_at).getTime()) / 60_000);
}

/** 저장 전 확인. 문제가 없으면 null */
export function checkSleep(slept: Date, woke: Date): string | null {
  const h = (woke.getTime() - slept.getTime()) / 3600_000;
  if (h <= 0) return "일어난 시각이 잠든 시각보다 늦어야 해요.";
  if (h < 0.25) return "잠든 지 15분이 안 됐어요. 잠깐 깬 거라면 다시 잠들었다가 일어나서 눌러 주세요.";
  if (h > 16) return "16시간 넘게 잔 것으로 나와요. 시각을 다시 확인해 주세요.";
  if (woke.getTime() > Date.now() + 60_000) return "아직 오지 않은 시각은 넣을 수 없어요.";
  return null;
}

/** "잘게요": 지금을 잠든 시각으로 남긴다. 그날 줄이 아직 자는 중이면 지금으로 바꾸고, 이미 일어난 기록이 있으면 덮어쓰지 않는다. */
export function markSlept(log: SleepLog | undefined, now = new Date()): { log: SleepLog } | { error: string } {
  const date = wakeDateFor(now);
  if (log?.[date]?.woke_at) return { error: "오늘 아침 수면 기록이 이미 있어요. 고치려면 '시각 직접 넣기'를 써 주세요." };
  return { log: { ...(log ?? {}), [date]: { slept_at: now.toISOString(), woke_at: null } } };
}

/** "일어났어요": 자는 중인 줄에 지금을 일어난 시각으로 채운다. 자는 중인 줄이 없으면 manual(직접 넣기로 안내) */
export function markWoke(log: SleepLog | undefined, now = new Date()): { log: SleepLog } | { error: string } | { manual: true } {
  const p = pendingSleep(log, now);
  if (!p) return { manual: true };
  const bad = checkSleep(new Date(p.entry.slept_at!), now);
  if (bad) return { error: bad };
  return { log: { ...(log ?? {}), [p.date]: { ...p.entry, woke_at: now.toISOString() } } };
}

/** 직접 넣기: 오늘 아침 기준으로 "HH:MM" 두 개를 받는다. 잠든 시각이 낮 12시 이후면 어제 밤으로 본다. */
export function manualSleep(wakeDate: string, slept: string, woke: string): { slept: Date; woke: Date } {
  const at = (date: string, hm: string) => {
    const [y, m, d] = date.split("-").map(Number);
    const [hh, mm] = hm.split(":").map(Number);
    return new Date(y, m - 1, d, hh, mm);
  };
  const sleptDate = Number(slept.split(":")[0]) >= 12 ? addDays(wakeDate, -1) : wakeDate;
  return { slept: at(sleptDate, slept), woke: at(wakeDate, woke) };
}

const hm = (iso: string) => {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

/** 분 → "7시간 30분" */
export function durationLabel(minutes: number): string {
  const m = minutes % 60;
  return `${Math.floor(minutes / 60)}시간${m ? ` ${m}분` : ""}`;
}

export { hm as timeLabel };
