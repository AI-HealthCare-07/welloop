// 내 LDL 콜레스테롤, 검사일부터 3년 — 개인 미래 추이 카드 (2026-12-11 시안 v2, 2026-12-14 채택 권고안 #178 4절 반영).
// - 예측 값: ldl-forecast-v0.1.1-candidate (탐색 후보, #172·#183). 검사 당시 값에서 3년 뒤까지 그린다.
//   홀드아웃 결과(#188)는 집단 수준 점검이라 화면 문구의 근거로 쓰지 않는다 (결과 문서 6.2).
// - 그래프는 태은님 LdlTrajectory의 forecast 자리를 쓴다 (#170). 같은 나이 한국 여성 범위 위에 예측 선·범위 띠.
// - 병행 규칙 (#178 2절): 화면의 위험 숫자는 3년 확률 모델(unified-pct-v0.2-candidate) 하나뿐이다.
//   값 예측에서 계산한 "10명 중 N명"은 쓰지 않고, 확률 카드를 이 카드 안에 넣는다(risk).
// - 값 예측은 그래프의 선·띠로만 보여 준다 (#178 2절, #189 시윤님 리뷰 1). 큰 숫자·증감 배지·정상/경계/높음 색 구분과
//   "만 ○세부터 160을 넘을 수 있어요" 문장은 뺐다. 출발·3년 뒤 값은 작은 글씨 한 줄로만 적는다.
import type { ReactNode } from "react";
import { LdlTrajectory } from "./ldlTrajectory";
import type { Stage } from "../logic/demoPredict";
import { FORECAST_VERSION, forecastLdl } from "../logic/ldlForecast";

export function FutureCard({ age, stage, ldl, example = false, risk, onStart }: {
  /** LDL-C 검사 당시 만 나이 */
  age: number;
  stage: Stage;
  ldl: number;
  /** 입력 전 미리보기 */
  example?: boolean;
  /** 3년 확률 카드 (ResultHero embedded). 화면의 위험 숫자는 이것 하나 */
  risk?: ReactNode;
  onStart?: () => void;
}) {
  const rows = forecastLdl(age, stage, ldl);
  if (!rows.length) return null;
  const end = rows[rows.length - 1];
  const years = rows.length;

  return (
    <div className={`card fu${example ? " fu-example" : ""}`}>
      <h2 style={{ margin: "0 0 2px" }}>내 LDL 콜레스테롤, 검사일부터 {years}년</h2>
      <p className="sub" style={{ margin: 0 }}>{example ? "예시 화면 · 실제 계산 아님" : "검사 값과 나이·폐경 단계로 그려 본 평균적인 흐름 (연구 모델)"}</p>

      <LdlTrajectory points={[{ age, ldl }]} forecast={rows} example={example} span={[Math.max(40, age - 1), Math.min(59, end.age + 1)]} />
      <p className="fu-line">
        검사 때 {ldl} mg/dL (만 {age}세) · 비슷한 조건의 평균적인 흐름으로는 {years}년 뒤 약 {end.ldl} mg/dL (만 {end.age}세)
      </p>

      {risk && <div className="fu-risk">{risk}</div>}

      {onStart && <button className="primary fu-go" onClick={onStart}>오늘부터 관리 시작하기</button>}
      <details className="lr-src">
        <summary>그래프 읽는 법·근거</summary>
        <p>
        예측 선은 비슷한 조건 사람들의 평균적인 흐름이고, 개인별로 크게 다를 수 있어요. 띠는 연구 자료에서 비슷한 조건 사람들의 값이 대부분 들어왔던 참고 범위이고, 내 실제 값은 이 범위를 벗어날 수 있어요.
        미국 여성 추적 자료(SWAN)로 만든 탐색 모델이고 한국인으로 검증하지 않았어요 · {FORECAST_VERSION}
        </p>
      </details>
    </div>
  );
}
