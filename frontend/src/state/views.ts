// 화면이 쓰는 계산값을 모드에 맞게 고른다.
// mock: logic/*.ts가 기기 기록으로 계산 · live(VITE_USE_MOCK=false): 서버 응답(추천·진행 현황·구슬·안전 제한)을 매퍼로 바꿔 쓴다.
import { useApp } from "./AppState";
import { bpHoldInfo, bpHoldLockText, marbleCounts, recommend, weeklyProgress, type BpHoldReason, type ChallengeView, type Code, type WeeklyProgress } from "../logic/challenges";
import { marblesFromServer, progressFromActive, todayStatusFromActive, viewsFromServer } from "../api/challenges";

export function useChallengeViews(): ChallengeView[] {
  const { live, server, assessment, profile, logs } = useApp();
  if (!live) return recommend(assessment, profile, logs);
  const views = viewsFromServer(server.recommendations, server.active);
  // 혈압·증상을 넣는 즉시 걸린 제한(logs.bpHold)은 서버 챌린지 상태를 다시 받기 전에도 잠근다 (SR-035)
  const hold = logs.bpHold;
  if (!hold) return views;
  return views.map((v) => (v.locked || !v.code.startsWith("ACT-") ? v : { ...v, reason: null, recommended: false, preselect: false, locked: bpHoldLockText(hold.reason), lockKind: "BP" }));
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

// TODO(데모 체크용, 나중에 지움 — #154·#181): 시연 계정은 레포에 넣지 않는다(#175 리뷰). VITE_DEMO_EMAILS(쉼표로 여러 개)로 받고,
// 운영 자동 배포는 Actions 변수 DEMO_EMAILS, 수동 배포는 deployment.sh 실행 때 DEMO_EMAILS, 로컬은 .env.local에 둔다 (#264). 지금은 구슬 왕 예시에만 쓴다
const DEMO_EMAILS = (import.meta.env.VITE_DEMO_EMAILS ?? "").split(",").map((s: string) => s.trim().toLowerCase()).filter(Boolean);
export const isDemo = (live: boolean, email: string | null) => !live || (!!email && DEMO_EMAILS.includes(email.toLowerCase()));

/** 모은 구슬(누적) — 주머니·생활통지표·금연·구슬치기가 모두 이 값을 본다. */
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
