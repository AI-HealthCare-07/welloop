import { hasHistoryBefore, weekStreak } from "../logic/notiStreak";
import { todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";

// REQ-GAME-001 연속 주 (P1). 홈("오늘" 탭)에 "n주째 이어가는 중"으로 보여준다.
// 멈추면 "끊겼어요" 대신 "다시 시작해요", 최고 기록은 남긴다 (설계서 6.4).
// 연속 기록일·배지는 P2라 넣지 않았다.
export function WeekStreak({ compact = false }: { compact?: boolean }) {
  const { logs, selectedChallenges, live, server } = useApp();
  // 서버 모드: GET /gamification/summary 의 연속 주
  const g = server.gamification?.challenge_streak;
  const { current, best } = live ? { current: g?.current_weeks ?? 0, best: g?.best_weeks ?? 0 } : weekStreak(selectedChallenges, logs);
  // 이번 주에 막 시작한 사용자(지난 기록·최고 기록 없음)에게는 "다시"를 붙이지 않는다
  const before = best > 0 || (!live && hasHistoryBefore(logs, weekKeys(todayKey())[0]));
  const text = current > 0 ? `${current}주째 이어가는 중` : before ? "이번 주 다시 시작해요" : "이번 주 시작해요";
  const bestText = best > current ? ` · 최고 ${best}주` : "";
  if (compact) return <span className="chip streak">🔥 {text}{bestText}</span>;
  return (
    <div className="card" style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <span style={{ fontSize: "var(--fs-2xl)" }}>🔥</span>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontWeight: 700 }}>{text}</div>
        <div className="sub" style={{ margin: 0 }}>주간 달성률 60% 이상인 주를 이어서 세요{bestText}</div>
      </div>
    </div>
  );
}
