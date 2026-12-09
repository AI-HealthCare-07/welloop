// 화면이 쓰는 계산값을 모드에 맞게 고른다.
// mock: logic/*.ts가 기기 기록으로 계산 · live(VITE_USE_MOCK=false): 서버 응답(추천·진행 현황·구슬·안전 제한)을 매퍼로 바꿔 쓴다.
import { useApp } from "./AppState";
import { bpHoldInfo, marbleCounts, recommend, weeklyProgress, type BpHoldReason, type ChallengeView, type Code, type WeeklyProgress } from "../logic/challenges";
import { marblesFromServer, progressFromActive, todayStatusFromActive, viewsFromServer } from "../api/challenges";

export function useChallengeViews(): ChallengeView[] {
  const { live, server, assessment, profile, logs } = useApp();
  return live ? viewsFromServer(server.recommendations, server.active) : recommend(assessment, profile, logs);
}

export function useProgress(): (code: Code) => WeeklyProgress {
  const { live, server, logs } = useApp();
  return (code) => (live ? progressFromActive(server.active?.items.find((i) => i.code === code && i.status !== "ENDED")) : weeklyProgress(code, logs));
}

/** live 전용: 오늘 상태 문구 (mock은 화면이 기기 기록으로 계산) */
export function useLiveTodayStatus(): ((code: Code) => string) | null {
  const { live, server } = useApp();
  if (!live) return null;
  return (code) => todayStatusFromActive(server.active?.items.find((i) => i.code === code && i.status !== "ENDED"));
}

export function useMarbles() {
  const { live, server, logs } = useApp();
  return live ? marblesFromServer(server.marbles) : marbleCounts(logs);
}

/** 혈압 안전 제한. live는 서버 GET /safety/hold 결과(logs.bpHold로 옮겨 둠)만 본다. */
export function useBpHold(): { reason: BpHoldReason; since: string | null } | null {
  const { live, assessment, logs } = useApp();
  if (live) return logs.bpHold ? { reason: logs.bpHold.reason, since: logs.bpHold.since } : null;
  return bpHoldInfo(assessment, logs);
}

export function useActiveItem(code: Code) {
  const { server } = useApp();
  return server.active?.items.find((i) => i.code === code && i.status !== "ENDED");
}
