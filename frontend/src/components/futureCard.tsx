// 내 LDL 콜레스테롤, 앞으로 5년 — 개인 미래 추이 카드 (2026-12-11 사용자 결정: 한눈에 내 상황이 보이게, 시안 v2).
// - 예측 값: ldl-forecast-v0.1.1-candidate (탐색 후보, #172. 범위는 출발 LDL-C에 따라 달라짐). 검사 당시 값에서 5년(만 59세까지) 뒤를 그린다.
// - 그래프는 태은님 LdlTrajectory의 forecast 자리를 쓴다 (#170). 같은 나이 한국 여성 범위 위에 예측 선·범위 띠.
// - "10명 중 N명"은 교차검증 오차 범위를 정규분포로 본 추정이다. 검증된 개인 확률이 아니라고 카드 아래에 적는다.
// - 학습 프로젝트라 지금은 SR-012(색 구간·빈도 문장)·BAN-A06(경계·높음 이름)을 이 카드에서 따르지 않는다 (사용자 결정, PR에 명시).
import { LdlTrajectory } from "./ldlTrajectory";
import { useCountUp } from "./motion";
import type { Stage } from "../logic/demoPredict";
import { CUT, FORECAST_VERSION, firstCrossAge, forecastLdl, over160ByYear } from "../logic/ldlForecast";

type Zone = { name: string; cls: "ok" | "mid" | "high" };
const zoneOf = (v: number): Zone => (v >= CUT ? { name: "높음", cls: "high" } : v >= 130 ? { name: "경계", cls: "mid" } : { name: "정상", cls: "ok" });

function People({ n }: { n: number }) {
  return (
    <svg viewBox="0 0 200 26" width="100%" aria-hidden="true" className="fu-people">
      {Array.from({ length: 10 }, (_, i) => (
        <g key={i} className={i < n ? "on" : ""} style={{ animationDelay: `${i * 60}ms` }}>
          <circle cx={10 + i * 20} cy={6} r={4.6} />
          <rect x={3.5 + i * 20} y={12} width={13} height={13} rx={6} />
        </g>
      ))}
    </svg>
  );
}

export function FutureCard({ age, stage, ldl, example = false, onStart }: {
  /** LDL-C 검사 당시 만 나이 */
  age: number;
  stage: Stage;
  ldl: number;
  /** 입력 전 미리보기 */
  example?: boolean;
  onStart?: () => void;
}) {
  const rows = forecastLdl(age, stage, ldl);
  const p = over160ByYear(age, stage, ldl);
  const shown = useCountUp(rows.length ? rows[rows.length - 1].ldl : ldl);
  if (!rows.length) return null;
  const end = rows[rows.length - 1];
  const years = rows.length;
  const n10 = Math.round(p[p.length - 1] * 10);
  const cross = firstCrossAge(rows);
  const z = zoneOf(end.ldl);
  const d = end.ldl - ldl;

  return (
    <div className={`card fu${example ? " fu-example" : ""}`}>
      <h2 style={{ margin: "0 0 2px" }}>내 LDL 콜레스테롤, 앞으로 {years}년</h2>
      <p className="sub" style={{ margin: 0 }}>{example ? "예시 화면 · 실제 계산 아님" : "검사 값과 나이·폐경 단계로 계산한 연구 모델 예측"}</p>

      <div className="fu-nums" aria-label={`검사 때 ${ldl}, 만 ${end.age}세 예상 ${end.ldl} mg/dL`}>
        <div><b>{ldl}</b><span>검사 때 · 만 {age}세</span></div>
        <i aria-hidden="true">→</i>
        <div className={`fu-end ${z.cls}`}><b>{Math.round(shown)}</b><span>만 {end.age}세 예상</span></div>
        <div className="fu-pills">
          <em className={`soft ${z.cls}`}>{d >= 0 ? "+" : ""}{d}</em>
          <em className={z.cls}>{z.name}</em>
        </div>
      </div>

      <LdlTrajectory points={[{ age, ldl }]} forecast={rows} example={example} span={[Math.max(40, age - 1), Math.min(59, end.age + 1)]} />
      {cross != null && (
        <p className="fu-cross"><b>만 {cross}세부터</b> 160을 넘을 수 있어요</p>
      )}

      <div className="fu-block">
        <p className="fu-q">나와 같은 조건 10명이라면</p>
        <People n={n10} />
        <p className={`fu-a ${n10 ? "high" : "ok"}`}>
          {n10 ? `${n10}명은 ${years}년 뒤 160을 넘어요` : `${years}년 뒤 160을 넘는 사람은 1명도 안 돼요`}
        </p>
      </div>

      {onStart && <button className="primary fu-go" onClick={onStart}>오늘부터 관리 시작하기</button>}
      <p className="fu-note">
        예측 띠: 나와 같은 조건 10명 중 8명이 들어오는 범위. 사람 수는 그 범위로 계산한 추정이에요.
        미국 여성 추적 자료(SWAN)로 만든 탐색 모델이고 한국인으로 검증하지 않았어요 · {FORECAST_VERSION}
      </p>
    </div>
  );
}
