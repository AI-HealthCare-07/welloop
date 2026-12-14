// 내 LDL 콜레스테롤, 검사일부터 3년 — 개인 미래 추이 카드 (2026-12-11 시안 v2, 2026-12-14 채택 권고안 #178 4절 반영).
// - 예측 값: ldl-forecast-v0.1.1-candidate (탐색 후보, #172·#183). 검사 당시 값에서 3년 뒤까지 그린다.
//   홀드아웃 결과(#188)는 집단 수준 점검이라 화면 문구의 근거로 쓰지 않는다 (결과 문서 6.2).
// - 그래프는 태은님 LdlTrajectory의 forecast 자리를 쓴다 (#170). 같은 나이 한국 여성 범위 위에 예측 선·범위 띠.
// - 병행 규칙 (#178 2절): 화면의 위험 숫자는 3년 확률 모델(unified-pct-v0.2-candidate) 하나뿐이다.
//   값 예측에서 계산한 "10명 중 N명"은 쓰지 않고, 확률 카드를 이 카드 안에 넣는다(risk).
// - "만 ○세부터 160을 넘을 수 있어요" 문장과 정상·경계·높음 구간(SR-012·BAN-A06 예외)은 권고안에서 팀 결정으로 남긴 항목이라 그대로 둔다.
import type { ReactNode } from "react";
import { LdlTrajectory } from "./ldlTrajectory";
import { useCountUp } from "./motion";
import type { Stage } from "../logic/demoPredict";
import { CUT, FORECAST_VERSION, firstCrossAge, forecastLdl } from "../logic/ldlForecast";

type Zone = { name: string; cls: "ok" | "mid" | "high" };
const zoneOf = (v: number): Zone => (v >= CUT ? { name: "높음", cls: "high" } : v >= 130 ? { name: "경계", cls: "mid" } : { name: "정상", cls: "ok" });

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
  const shown = useCountUp(rows.length ? rows[rows.length - 1].ldl : ldl);
  if (!rows.length) return null;
  const end = rows[rows.length - 1];
  const years = rows.length;
  const cross = firstCrossAge(rows);
  const z = zoneOf(end.ldl);
  const d = end.ldl - ldl;

  return (
    <div className={`card fu${example ? " fu-example" : ""}`}>
      <h2 style={{ margin: "0 0 2px" }}>내 LDL 콜레스테롤, 검사일부터 {years}년</h2>
      <p className="sub" style={{ margin: 0 }}>{example ? "예시 화면 · 실제 계산 아님" : "검사 값과 나이·폐경 단계로 그려 본 평균적인 흐름 (연구 모델)"}</p>

      <div className="fu-nums" aria-label={`검사 때 ${ldl}, 만 ${end.age}세 예상 ${end.ldl} mg/dL`}>
        <div><b>{ldl}</b><span>검사 때 · 만 {age}세</span></div>
        <i aria-hidden="true">→</i>
        <div className={`fu-end ${z.cls}`}><b>{Math.round(shown)}</b><span>{years}년 뒤 · 만 {end.age}세 예상</span></div>
        <div className="fu-pills">
          <em className={`soft ${z.cls}`}>{d >= 0 ? "+" : ""}{d}</em>
          <em className={z.cls}>{z.name}</em>
        </div>
      </div>

      <LdlTrajectory points={[{ age, ldl }]} forecast={rows} example={example} span={[Math.max(40, age - 1), Math.min(59, end.age + 1)]} />
      {cross != null && (
        <p className="fu-cross"><b>만 {cross}세부터</b> 160을 넘을 수 있어요</p>
      )}

      {risk && <div className="fu-risk">{risk}</div>}

      {onStart && <button className="primary fu-go" onClick={onStart}>오늘부터 관리 시작하기</button>}
      <p className="fu-note">
        예측 선은 비슷한 조건 사람들의 평균적인 흐름이고, 개인별로 크게 다를 수 있어요. 띠는 연구 자료에서 비슷한 조건 사람들의 값이 대부분 들어왔던 참고 범위이고, 내 실제 값은 이 범위를 벗어날 수 있어요.
        미국 여성 추적 자료(SWAN)로 만든 탐색 모델이고 한국인으로 검증하지 않았어요 · {FORECAST_VERSION}
      </p>
    </div>
  );
}
