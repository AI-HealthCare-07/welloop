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

// TODO(데모 체크용, 나중에 지움 — #154·#181): 시연 계정은 레포에 넣지 않고 시연 PC의 .env.local VITE_DEMO_EMAILS(쉼표로 여러 개)에만 둔다 (#175 리뷰)
const DEMO_EMAILS = (import.meta.env.VITE_DEMO_EMAILS ?? "").split(",").map((s: string) => s.trim().toLowerCase()).filter(Boolean);
export const isDemo = (live: boolean, email: string | null) => !live || (!!email && DEMO_EMAILS.includes(email.toLowerCase()));

/** 모은 구슬(누적). 데모(가짜 데이터 모드·시연용 계정)에서만 종류별 2개씩 더한다 — 주머니·생활통지표·금연·구슬치기가 모두 이 값을 본다. */
export function useMarbles() {
  const { live, server, logs, auth } = useApp();
  const m = live ? marblesFromServer(server.marbles) : marbleCounts(logs);
  const bonus = isDemo(live, auth.email) ? 2 : 0; // TODO(데모 체크용, 나중에 지움)
  return { ...m, glass: m.glass + bonus, cider: m.cider + bonus, amber: m.amber + bonus, total: m.total + bonus * 3 };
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
