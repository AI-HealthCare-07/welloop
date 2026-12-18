// 오늘 화면 맨 위 결과 카드 (2026-12-10 멘토링 반영).
// - 큰 숫자 하나 + 쉬운 말 한 줄 + 내 LDL 흐름 그래프. 넣은 값·SHAP·긴 안내는 아래 "자세히 보기"로 접는다.
// - 항상 붙는 안내(MSG-018)는 숫자 바로 아래 핵심 한 줄 + '주의 안내 ›' 펼치기(FixedNotice, 2026-12-16). 자세히 보기 안의 같은 안내 상자는 겹쳐서 뺐다(2026-12-17 시윤님 피드백, 항목은 '주의 안내 ›'에 모두 있음).
// - 확률은 등급·점수·색 구간으로 바꾸지 않는다(SR-012). "100명 중 ○명" 같은 빈도 문장은 실제 발생으로 읽힐 수 있어 쓰지 않는다
//   (#170 명석님 리뷰, 쓰려면 SR-012 담당 확인 뒤).
// - MSG-018(결과 화면 항상 표시) 항목을 모두 보인다: 검사일·모델 버전·외부 점검 기준 미달 포함 (#170 명석님 리뷰).
// - 입력 전(검사 없음)에는 예시 값으로 같은 카드를 미리 보여 주고 "예시 화면 · 실제 계산 아님"을 그래프와 숫자에 붙인다.
//   예시 확률도 실제 모델(predictDemo)로 계산해 화면과 모델이 어긋나지 않게 한다 (#170 리뷰).
// - 예측 선(forecast): 미리보기는 예시 값에 LDL-C 값 예측(ldl-forecast-v0.1.1, 탐색 후보)을 붙인다. 실제 결과는 futureCard.tsx (2026-12-11).
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { LdlTrajectory } from "./ldlTrajectory";
import { predictDemo } from "../logic/demoPredict";
import { forecastLdl } from "../logic/ldlForecast";
import { useCountUp } from "./motion";

/**
 * 고정 안내(MSG-018, 설계서 6.2). 2026-12-16 오늘 화면 정리: 핵심 한 줄(연구용 참고값·진단 아님·한국인 검증 아님·검사일부터 3년)은 숫자 바로 아래에 늘 보이고,
 * 나머지 항목은 "주의 안내 ›"를 누르면 펼쳐진다. 항목은 줄이지 않았다:
 * 연구용·진단 아님·예방 효과 아님 / 높게 나올 수 있음 / CHARLS 기준 미달·한국인 검증 아님 / 검사일부터 3년 / 모델 버전.
 * MSG-018 "항상 표시"를 "핵심 한 줄 항상 + 펼치기"로 바꾸는 것이라 문구 담당(시윤님) 확인 대상 (PR 본문에 적음).
 */
// 왜 이런 안내가 붙는지: 예전엔 "자세히 보기" 안에 따로 있었는데, 2026-12-17 시윤님 리뷰(#224)로 "주의 안내" 한 곳에 합쳤다.
export const WHY_NOTICE =
  "이 모델은 미국 SWAN 자료로 만들었어요. 이전 버전(v0.1)을 중국 CHARLS 자료로 점검했을 때 맞히는 힘(AUROC)이 미리 정한 기준 0.75에 못 미쳤고, " +
  "LDL 수치 하나만 본 것과 비슷했으며, 계산값이 높은 쪽은 실제보다 약 3배 높게 나왔어요. 현행 v0.2는 백분위 표만 바꾼 버전이고 따로 외부 검증을 하지 않았어요. " +
  "그래서 교육용으로만 보여 드리고, 실제 서비스에서는 이 계산을 빼요.";

function FixedNotice({ examDate, modelVersion, why = false }: { examDate: string | null; modelVersion?: string; why?: boolean }) {
  return (
    <details className="warn-fold hero-fold">
      {/* 검사일과 "검사일부터 3년(이용일 아님)"은 늘 보이는 줄에 둔다 (DR-030, #219 태은님 리뷰) */}
      <summary>연구용 참고값 · 진단 아님 · 한국인 검증 아님 · 검사일{examDate ? ` ${examDate}` : ""}부터 3년(이용일 아님) · <b>주의 안내 ›</b></summary>
      {/* 2026-12-18 멘토링: 펼친 안에는 MSG-018 항목 중 위 줄에 없는 것만(예방 효과 아님·높게 나올 수 있음·CHARLS 기준 미달·모델 버전).
          진단 아님·한국인 검증 아님·검사일부터 3년은 위 줄과 겹쳐 뺐고, 긴 "왜 이런 안내가 붙나요?"는 설정 > AI 예측 안내로 옮겼다 */}
      <div className="warn-fold-body">
        검증되지 않은 연구용 모델이 계산한 값이에요 · 예방 효과 아님 · 높게 나올 수 있음 · 외부 점검(중국 CHARLS) 기준 미달
        {modelVersion && <small>모델 {modelVersion}</small>}
        {why && <Link className="warn-fold-more" to="/settings#ai-notice">왜 이런 안내가 붙나요? ›</Link>}
      </div>
    </details>
  );
}

/**
 * 교육용 AI 연구 계산 카드 (계산 대상 B만).
 * - LDL 추이 카드(futureCard)를 보여 줄 때는 그 카드 안에 embedded로 넣는다. 그래프와 숫자를 함께, 위험 숫자는 이것 하나 (#178 4절, #189).
 * - 추이 카드가 없을 때(학습 범위 밖 등)는 따로 카드로, 검사 결과·건강관리 안내 아래에 둔다 (2026-12-10 사용자 의견: 교육용 계산은 더 아래로).
 */
export function ResultHero({ probability, examDate, modelVersion, unstable, details, embedded = false }: {
  /** 0~1 */
  probability: number;
  examDate: string | null;
  modelVersion: string;
  /** 이행기 후기·폐경 후: 값이 크게 달라질 수 있음 */
  unstable?: boolean;
  /** 자세히 보기 안에 넣을 내용 (넣은 값·SHAP·원문 안내) */
  details?: ReactNode;
  /** LDL 추이 카드(futureCard) 안에 넣을 때: 카드 테두리 없이 (#178 4절, 숫자 하나) */
  embedded?: boolean;
}) {
  const p = probability * 100;
  const shown = useCountUp(p);
  return (
    // 2026-12-16 사용자 요청: 제목만 보이게 접는다(처음엔 접힘). 숫자와 고정 안내(MSG-018)는 펼친 안에 늘 함께 있다.
    // #178 4절 "접지 않음"과 다르므로 팀 확인 필요.
    <details className={`${embedded ? "hero-embedded" : "card"} fold`}>
      <summary className="fold-sum">{embedded ? <h3 style={{ margin: 0 }}>교육용 AI 연구 계산 (3년)</h3> : <h2 style={{ margin: 0 }}>교육용 AI 연구 계산 (3년)</h2>}<span className="fold-hint">가능성 숫자</span></summary>
      <div className="hero-num" aria-label={`3년 안에 가능성 ${p.toFixed(1)}%`}><b>{shown.toFixed(1)}</b><span>%</span></div>
      <p className="hero-say">
        검사일부터 <b>3년 안에</b> LDL이 <b>160 mg/dL 이상이 되거나</b> 콜레스테롤 약을 시작할 가능성이에요.
      </p>
      <FixedNotice examDate={examDate} modelVersion={modelVersion} why />
      {unstable && <p className="sub" style={{ margin: "-4px 0 8px" }}>⚠ 지금 폐경 단계에서는 값이 크게 달라질 수 있어요. 숫자 하나로 받아들이지 말아 주세요.</p>}
      {details && (
        <details className="hero-more">
          <summary>자세히 보기 ›</summary>
          {details}
        </details>
      )}
    </details>
  );
}

// 입력 전 미리보기: 예시 사용자(만 48세, LDL 137, 이행기 초기, 중성지방 400 미만)의 화면. 확률은 실제 모델로 계산한다.
const SAMPLE = { age: 48, ldl: 137 };
const SAMPLE_P = predictDemo({ age: SAMPLE.age, stage: "early", ldl: SAMPLE.ldl, tgStatus: "lt400" }).probability ?? 0;

const SAMPLE_FC = forecastLdl(SAMPLE.age, "early", SAMPLE.ldl);

export function ResultPreview({ onCheckup }: { onCheckup: () => void }) {
  return (
    // 2026-12-16 (#218 리뷰 2): 실제 결과 카드처럼 접어 둔다. 예시 숫자와 고정 안내는 펼친 안에 함께 있다
    <details className="card hero-preview fold">
      <summary className="fold-sum"><h2 style={{ margin: 0 }}>검사 결과를 넣으면 이렇게 보여 드려요</h2><span className="fold-hint">예시</span></summary>
      <p className="sub" style={{ margin: "0 0 8px" }}>건강검진 결과지의 LDL 콜레스테롤과 같은 검사의 중성지방(400 미만인지)이 있으면 돼요. 아래는 예시 화면이에요.</p>
      <div className="hero-num" aria-label={`예시 ${(SAMPLE_P * 100).toFixed(1)}%`}><b>{(SAMPLE_P * 100).toFixed(1)}</b><span>% · 예시</span></div>
      <p className="hero-say" style={{ fontSize: "var(--fs-sm)" }}>검사일부터 3년 안에 LDL이 160 mg/dL 이상이 되거나 콜레스테롤 약을 시작할 가능성 (예시 값)</p>
      {/* 예시 확률에도 고정 안내를 붙인다 (MSG-018 항상 표시, BAN-D01) */}
      <FixedNotice examDate={null} />
      <LdlTrajectory points={[{ age: SAMPLE.age, ldl: SAMPLE.ldl }]} forecast={SAMPLE_FC} example yearAxis span={[SAMPLE.age, SAMPLE.age + SAMPLE_FC.length]} />
      <button className="primary" style={{ width: "100%", marginTop: 10, fontSize: "var(--fs-base)", padding: "14px 0" }} onClick={onCheckup}>내 결과 보기 · 검진 결과 넣기</button>
      <p className="sub" style={{ margin: "8px 0 0" }}>검사 결과를 넣어도 연구 계산 조건(검사 당시 만 42~56세, LDL 160 mg/dL 미만, 중성지방 400 미만 확인 등)을 모두 맞춰야 결과가 나와요. 검사 결과가 없어도 챌린지와 기록은 바로 쓸 수 있어요.</p>
    </details>
  );
}
