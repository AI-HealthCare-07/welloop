// 설정 "안내" 바로가기 세 줄 (2026-12-18 멘토링 후속, #246 리뷰. 챌린지 근거와 출처는 #320).
// 설정 화면은 카드(두 줄), 오늘 화면 맨 밑은 카드 없이 작은 글자 링크(footer)로 쓴다. 누르면 설정 안의 안내 화면으로 들어간다.
// 오늘 화면에서 카드로 두니 주요 내용처럼 튀어 보여서 작은 글자로 바꿈 (2026-12-18 사용자 의견).
import { useNavigate } from "react-router-dom";
import "./todayViz.css";

export function NoticeLinks({ ai = true, basis = true, footer = false }: {
  /** AI 예측 안내 줄 (3년 숫자·LDL 흐름 그래프가 보일 때) */
  ai?: boolean;
  /** 검사 결과 비교 기준 줄 (검사 결과 카드가 보일 때) */
  basis?: boolean;
  /** 오늘 화면 맨 밑: 카드 없이 회색 작은 글자 링크 */
  footer?: boolean;
}) {
  const nav = useNavigate();
  if (!ai && !basis) return null;
  if (footer) {
    return (
      <nav className="notice-foot" aria-label="안내">
        <span aria-hidden="true">ⓘ</span>
        {ai && <button type="button" onClick={() => nav("/settings/ai-notice")}>AI 예측 안내</button>}
        {ai && basis && <span aria-hidden="true">·</span>}
        {basis && <button type="button" onClick={() => nav("/settings/checkup-basis")}>검사 결과 비교 기준</button>}
      </nav>
    );
  }
  return (
    <div className="card">
      <h2>안내</h2>
      {ai && (
        <button type="button" className="set-row" onClick={() => nav("/settings/ai-notice")}>
          <span><b>AI 예측 안내</b><small>AI 예측 (교육용)과 LDL 흐름 그래프</small></span><span aria-hidden="true">›</span>
        </button>
      )}
      {basis && (
        <button type="button" className="set-row" onClick={() => nav("/settings/checkup-basis")}>
          <span><b>검사 결과 비교 기준</b><small>같은 나이 비교와 LDL 160·190 상담 기준</small></span><span aria-hidden="true">›</span>
        </button>
      )}
      <button type="button" className="set-row" onClick={() => nav("/settings/challenge-basis")}>
        <span><b>챌린지 근거와 출처</b><small>다섯 챌린지와 식단 영양 자료의 출처</small></span><span aria-hidden="true">›</span>
      </button>
    </div>
  );
}
