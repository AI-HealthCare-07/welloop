// 오늘 화면 맨 위 결과 카드 (2026-12-10 멘토링 반영).
// - 큰 숫자 하나 + 쉬운 말 한 줄 + 내 LDL 흐름 그래프. 넣은 값·SHAP·긴 안내는 아래 "자세히 보기"로 접는다.
// - 항상 붙는 안내(MSG-018)는 짧은 꼬리표로 숫자 바로 아래에 둔다. 원문 안내 상자는 자세히 보기 안에 그대로 있다.
// - 확률은 등급·점수·색 구간으로 바꾸지 않는다(SR-012). "100명 중 약 ○명"은 같은 확률을 빈도로 읽어 준 것뿐이다.
// - 입력 전(검사 없음)에는 예시 값으로 같은 카드를 미리 보여 주고 "예시 화면 · 실제 계산 아님"을 그래프와 숫자에 붙인다.
import type { ReactNode } from "react";
import { LdlTrajectory, type ForecastPoint } from "./ldlTrajectory";
import { useCountUp } from "./motion";

export const FIXED_TAGS = ["교육용 연구 계산", "진단 아님", "예방 효과 아님", "한국인 검증 아님", "높게 나올 수 있음", "검사일부터 3년"];

export function ResultHero({ ldl, ageAtExam, probability, unstable, details }: {
  ldl: number;
  ageAtExam: number;
  /** 0~1. 연구 계산을 하지 않는 사용자(C·출시 모드)는 undefined → 그래프만 */
  probability?: number;
  /** 이행기 후기·폐경 후: 값이 크게 달라질 수 있음 */
  unstable?: boolean;
  /** 자세히 보기 안에 넣을 내용 (넣은 값·SHAP·원문 안내) */
  details?: ReactNode;
}) {
  const p = probability != null ? probability * 100 : null;
  const shown = useCountUp(p ?? 0);
  return (
    <div className="card">
      <h2 style={{ margin: "0 0 6px" }}>내 LDL 콜레스테롤, 앞으로</h2>
      {p != null ? (
        <>
          <div className="hero-num" aria-label={`3년 안에 가능성 ${p.toFixed(1)}%`}><b>{shown.toFixed(1)}</b><span>%</span></div>
          <p className="hero-say">
            검사일부터 <b>3년 안에</b> LDL이 <b>160을 넘거나</b> 콜레스테롤 약을 시작할 가능성이에요.
            같은 조건 여성 <b>100명 중 약 {Math.round(p)}명</b>꼴이에요.
          </p>
          <div className="hero-tags">{FIXED_TAGS.map((t) => <span key={t}>{t}</span>)}</div>
          {unstable && <p className="sub" style={{ margin: "-4px 0 8px" }}>⚠ 지금 폐경 단계에서는 값이 크게 달라질 수 있어요. 숫자 하나로 받아들이지 말아 주세요.</p>}
        </>
      ) : (
        <p className="hero-say" style={{ marginTop: 0 }}>
          검사 당시 만 {ageAtExam}세, LDL <b>{ldl}</b>. 같은 나이 한국 여성 가운데 어디쯤인지 보여 드려요.
        </p>
      )}
      <LdlTrajectory points={[{ age: ageAtExam, ldl }]} />
      {p != null && <p className="sub" style={{ margin: "6px 0 0" }}>해마다 LDL 값을 그리는 예측 선은 연구 모델이 준비되면 이 그래프에 이어서 보여 드려요.</p>}
      {details && (
        <details className="hero-more">
          <summary>자세히 보기 ›</summary>
          {details}
        </details>
      )}
    </div>
  );
}

// 입력 전 미리보기: 예시 사용자(만 48세, LDL 137, 이행기 초기)의 화면. 예측 선은 모양을 보여 주는 예시 값이다.
const SAMPLE = { age: 48, ldl: 137, probability: 0.163 };
const SAMPLE_FORECAST: ForecastPoint[] = [
  { age: 49, ldl: 139, lo: 127, hi: 151 }, { age: 50, ldl: 141, lo: 126, hi: 156 }, { age: 51, ldl: 143, lo: 126, hi: 160 },
  { age: 52, ldl: 145, lo: 126, hi: 164 }, { age: 53, ldl: 147, lo: 126, hi: 168 },
];

export function ResultPreview({ onCheckup }: { onCheckup: () => void }) {
  return (
    <div className="card hero-preview">
      <h2 style={{ margin: "0 0 2px" }}>검사 결과를 넣으면 이렇게 보여 드려요</h2>
      <p className="sub" style={{ margin: "0 0 8px" }}>건강검진 결과지의 LDL 콜레스테롤 하나면 돼요. 아래는 예시 화면이에요.</p>
      <div className="hero-num" aria-label="예시 16.3%"><b>{(SAMPLE.probability * 100).toFixed(1)}</b><span>% · 예시</span></div>
      <p className="hero-say" style={{ fontSize: 14 }}>검사일부터 3년 안에 LDL이 160을 넘거나 콜레스테롤 약을 시작할 가능성 (예시 값)</p>
      <LdlTrajectory points={[{ age: SAMPLE.age, ldl: SAMPLE.ldl }]} forecast={SAMPLE_FORECAST} example />
      <button className="primary" style={{ width: "100%", marginTop: 10, fontSize: 16, padding: "14px 0" }} onClick={onCheckup}>내 결과 보기 · 검진 결과 넣기</button>
      <p className="sub" style={{ margin: "8px 0 0" }}>검사 결과가 없어도 챌린지와 기록은 바로 쓸 수 있어요.</p>
    </div>
  );
}
