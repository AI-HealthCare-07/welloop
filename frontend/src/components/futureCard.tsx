// 내 LDL 콜레스테롤, 검사일부터 3년 — 개인 미래 추이 카드 (2026-12-11 시안 v2, 2026-12-14 채택 권고안 #178 4절 반영).
// - 예측 값: ldl-forecast-v0.1.1-candidate (탐색 후보, #172·#183). 검사 당시 값에서 3년 뒤까지 그린다.
//   홀드아웃 결과(#188)는 집단 수준 점검이라 화면 문구의 근거로 쓰지 않는다 (결과 문서 6.2).
// - 그래프는 태은님 LdlTrajectory의 forecast 자리를 쓴다 (#170). 2026-12-16부터 yearAxis(시안 B): '검사 때 · 1년 뒤…' 축, 나 주황 공·평균 파랑 선.
// - 병행 규칙 (#178 2절): 화면의 위험 숫자는 3년 확률 모델(unified-pct-v0.2-candidate) 하나뿐이다.
//   값 예측에서 계산한 "10명 중 N명"은 쓰지 않고, 확률 카드를 이 카드 안에 넣는다(risk).
// - 값 예측은 그래프의 선·띠로만 보여 준다 (#178 2절, #189 시윤님 리뷰 1). 큰 숫자·증감 배지·정상/경계/높음 색 구분과
//   "만 ○세부터 160을 넘을 수 있어요" 문장은 뺐다. 출발·3년 뒤 값은 작은 글씨 한 줄로만 적는다.
import type { ReactNode } from "react";
import { LdlTrajectory } from "./ldlTrajectory";
import type { Stage } from "../logic/demoPredict";
import { forecastLdl, forecastLdlPrior, type PriorLdl } from "../logic/ldlForecast";

export function FutureCard({ age, stage, ldl, prior, example = false, risk }: {
  /** LDL-C 검사 당시 만 나이 */
  age: number;
  stage: Stage;
  ldl: number;
  /** 지난 검사 LDL-C 평균·개수 (2026-12-21). 있으면 이전 검사를 함께 쓰는 판(ldl-forecast-v0.3.1-candidate)으로 그린다. 쓸 수 있는지는 부르는 쪽이 canUsePrior로 확인 */
  prior?: PriorLdl;
  /** 입력 전 미리보기 */
  example?: boolean;
  /** 3년 확률 카드 (ResultHero embedded). 화면의 위험 숫자는 이것 하나 */
  risk?: ReactNode;
}) {
  const rows = prior ? forecastLdlPrior(age, stage, ldl, prior.mean) : forecastLdl(age, stage, ldl);
  if (!rows.length) return null;
  const end = rows[rows.length - 1];
  const years = rows.length;

  return (
    <div className={`card fu${example ? " fu-example" : ""}`}>
      {/* 제목 크기는 '내 검사 결과'(lr-title)와 같게 (2026-12-17) */}
      <h2 className="lr-title">내 LDL 콜레스테롤, 검사일부터 {years}년</h2>
      {/* 2026-12-17 오늘 화면 간소화: 그래프를 바로 보이게 부제는 예시 표시만 남긴다. 모델 설명은 설정 > AI 예측 안내 (2026-12-18) */}
      {example && <p className="sub" style={{ margin: 0 }}>예시 화면 · 실제 계산 아님</p>}

      <LdlTrajectory points={[{ age, ldl }]} forecast={rows} example={example} yearAxis span={[age, end.age]} />
      {/* 연구 모델 그림임을 알 수 있게 3년 숫자 카드와 같은 한 줄, 그래프 바로 밑·값 상자 위 (#246 도엽님 리뷰) */}
      <p className="hero-note" style={{ margin: "4px 0 8px" }}>연구용 참고값 · 진단 아님</p>
      {/* 출발 값·3년 뒤 평균 흐름 값은 작은 글씨 한 줄로만 (DR-031). 2026-12-17 간소화: 나이를 빼 짧게.
          화살표(→)는 내 값이 그렇게 된다는 뜻으로 읽힐 수 있어 쓰지 않고, 범례와 같은 "AI 예측 … 평균"으로 적는다 (2026-12-21 "비슷한 사람들 평균"에서 바꿈, 명석님 제안) */}
      {/* 2026-12-17: 값 한 줄과 고정 안내를 네모 칸 하나에. 붉은색은 건강관리 안내의 주의 항목 몫이라, 이 상자는 시인성용 주황(warn)으로 */}
      <div className="notice warn fu-box">
        <div>
          <p className="fu-line">
            검사 때 {ldl} · AI 예측 {years}년 뒤 평균 약 {end.ldl} mg/dL
          </p>
          {/* 이전 검사를 함께 썼다는 사실만 작은 글씨 한 줄로 (DR-031 ②). 평균 값은 적지 않는다: 숫자가 늘면 무엇이 내 값인지 헷갈린다 */}
          {prior && <p className="fu-line">지난 검사 {prior.n}번의 값도 함께 반영했어요.</p>}

          {/* 평균 흐름 고정 안내(DR-031 ③)는 2026-12-18 멘토링으로 설정 > AI 예측 안내로 옮겼다 */}
        </div>
      </div>

      {risk && <div className="fu-risk">{risk}</div>}
    </div>
  );
}
