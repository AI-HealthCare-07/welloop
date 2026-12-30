// 서버에 아직 남기지 못한 응급 제한 (SR-035, #286 시윤 리뷰).
// 응급 의심 증상을 고르면 먼저 기기에 표시를 남기고, 서버가 받았다고 답할 때만 지운다.
// 그래서 전송이 모두 실패하거나 도중에 앱을 닫아도 새로고침·재로그인 뒤에 잠금이 풀리지 않는다.
// 계정별로 고른 화면과 시각만 둔다. 어떤 증상인지는 남기지 않는다.

export type EmergencySource = "BP_LOG" | "EXERCISE_LOG";
export interface PendingEmergency { source: EmergencySource; since: string }

const KEY = "welloop-pending-emergency";
// 저장소를 못 쓰는 브라우저에서는 앱을 닫을 때까지만 메모리에 둔다
let memory: Record<string, PendingEmergency> | null = null;

function read(): Record<string, PendingEmergency> {
  if (memory) return memory;
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return v && typeof v === "object" ? v : {};
  } catch { return {}; }
}
function write(all: Record<string, PendingEmergency>) {
  try {
    if (Object.keys(all).length) localStorage.setItem(KEY, JSON.stringify(all));
    else localStorage.removeItem(KEY);
    memory = null;
  } catch { memory = all; }
}

export const getPendingEmergency = (userId: number): PendingEmergency | null => read()[userId] ?? null;

/** 이미 있으면 처음 고른 시각을 지킨다 */
export function markPendingEmergency(userId: number, source: EmergencySource, nowIso: string) {
  const all = read();
  if (!all[userId]) write({ ...all, [userId]: { source, since: nowIso } });
}

/** 서버가 받았거나, 의료진 확인으로 풀었거나, 건강정보 동의를 철회했거나, 탈퇴했을 때 */
export function clearPendingEmergency(userId: number) {
  const { [userId]: _, ...rest } = read();
  write(rest);
}
