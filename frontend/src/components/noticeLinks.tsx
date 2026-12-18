// 설정 "안내" 바로가기 두 줄 (2026-12-18 멘토링 후속, #246 리뷰).
// 설정 화면과 오늘 화면 맨 밑에서 같은 모양으로 쓴다. 누르면 설정 안의 안내 화면으로 들어간다.
import { useNavigate } from "react-router-dom";
import "./todayViz.css";

export function NoticeLinks({ ai = true, basis = true }: {
  /** AI 예측 안내 줄 (3년 숫자·LDL 흐름 그래프가 보일 때) */
  ai?: boolean;
  /** 검사 결과 비교 기준 줄 (검사 결과 카드가 보일 때) */
  basis?: boolean;
}) {
  const nav = useNavigate();
  if (!ai && !basis) return null;
  return (
    <div className="card">
      <h2>안내</h2>
      {ai && (
        <button type="button" className="set-row" onClick={() => nav("/settings/ai-notice")}>
          <span><b>AI 예측 안내</b><small>교육용 AI 연구 계산과 LDL 흐름 그래프</small></span><span aria-hidden="true">›</span>
        </button>
      )}
      {basis && (
        <button type="button" className="set-row" onClick={() => nav("/settings/checkup-basis")}>
          <span><b>검사 결과 비교 기준</b><small>같은 나이 비교와 LDL 160·190 상담 기준</small></span><span aria-hidden="true">›</span>
        </button>
      )}
    </div>
  );
}
