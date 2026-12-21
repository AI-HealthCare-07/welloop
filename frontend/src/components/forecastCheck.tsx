// 지난 검사 값으로 그려 본 예측과 이번 검사 값 비교 (2026-12-21). 3년 그래프 카드(FutureCard) 안에 접힌 한 줄로 들어간다.
// - 새 검사를 넣으면, 지난 검사 값으로 같은 모델(ldl-forecast-v0.1.1-candidate)을 돌린 참고 범위와 이번 값을 한 줄 막대로 견준다.
//   모델을 고치거나 다시 학습하지 않는다(DR-024). "예측이 맞았는지 스스로 확인"하는 그림이다.
// - 값 예측 표시 규칙(DR-031)을 따른다: 큰 숫자·등급·증감 배지 없이 범위 띠와 점으로만, 값에 따라 색을 바꾸지 않는다(SR-012).
//   범위 안·밖은 색이 아니라 문장으로만 알린다. 범위 밖이어도 경고처럼 보이지 않게 같은 색·같은 모양.
// - 색은 3년 그래프와 같게: 나 = 주황 공, AI 예측(평균 흐름) = 파랑 눈금, 참고 범위 = 연한 파랑 띠.
// - 2026-12-21 #261 명석님 리뷰: 따로 카드를 두면 오늘 화면이 길어져 3년 그래프 카드 안에 접어 넣었다. 3년 그래프가 나오는 사용자(B 분기)에게만 보인다.
//   첫 문장은 숫자로 시작하지 않고 무엇을 견주는지부터 적는다.
import type { PastCheck } from "../logic/ldlForecast";

export function ForecastCheckFold({ check }: { check: PastCheck }) {
  const { prevDate, prevLdl, years, mid, lo, hi, actual, inside } = check;
  // 막대 눈금: 범위·이번 값·지난 값이 모두 들어오게 양쪽 여유를 둔다
  const min = Math.min(lo, actual, prevLdl) - 12;
  const max = Math.max(hi, actual, prevLdl) + 12;
  const pos = (v: number) => `${((v - min) / (max - min)) * 100}%`;
  const yearText = Number.isInteger(years) ? `${years}년` : `${years.toFixed(1)}년`;
  const say = inside
    ? "이번 검사 값이 참고 범위 안에 들어왔어요."
    : "이번 검사 값이 참고 범위를 벗어났어요. 참고 범위는 연구 자료로 만든 것이라 실제 값은 벗어날 수 있어요.";
  return (
    <details className="fold fc-check">
      <summary className="fold-sum"><b>지난 검사로 그려 본 예측</b></summary>
      <p className="sub" style={{ margin: "0 0 4px" }}>지난 검사({prevDate})로 예측한 범위와 이번 값을 견줘 봤어요.</p>
      <div
        className="fc-bar" role="img"
        aria-label={`지난 검사 값 ${prevLdl}로 그려 본 ${yearText} 뒤 참고 범위 ${lo}에서 ${hi}, 평균 흐름 ${mid}. 이번 검사 값 ${actual}. ${inside ? "참고 범위 안" : "참고 범위 밖"}.`}
      >
        <div className="fc-bar-track" />
        <div className="fc-bar-band" style={{ left: pos(lo), width: `calc(${pos(hi)} - ${pos(lo)})` }} />
        <div className="fc-bar-mid" style={{ left: pos(mid) }} />
        <div className="fc-bar-me" style={{ left: pos(actual) }} />
        <span className="fc-bar-num" style={{ left: pos(lo) }}>{lo}</span>
        <span className="fc-bar-num" style={{ left: pos(hi) }}>{hi}</span>
        <span className="fc-bar-me-num" style={{ left: pos(actual) }}>이번 {actual}</span>
      </div>
      <div className="lt-legend fc-legend">
        <span><i className="lt-sw lt-sw-ball" />나 (이번 검사)</span>
        <span><i className="fc-sw-mid" />AI 예측 (평균 흐름)</span>
        <span><i className="lt-sw lt-sw-fcband" />참고 범위</span>
      </div>
      <p className="hero-note" style={{ margin: "6px 0 8px" }}>연구용 참고값 · 진단 아님</p>
      <div className="notice warn fu-box"><div><p className="fu-line">{say}</p></div></div>
    </details>
  );
}
