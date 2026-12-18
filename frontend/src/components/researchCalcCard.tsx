// 교육용 연구 계산 카드 — 오늘 화면에서 '내 검사 결과'와 다른 영역으로, 펼친 상태로 보여 준다(#142 리뷰).
// - 확률은 0~100% 중립 막대로만 시각화한다. 기준선·색 구간·등급·점수로 바꾸지 않는다(SR-012).
// - MSG-018 고정 안내 4개(연구용·진단 아님·예방 효과 아님 / CHARLS 기준 미달·한국인 검증 아님 / 높게 잡힐 수 있음 /
//   검사일부터 3년)를 한 상자에 담는다. CHARLS 점검은 v0.1 기준이고 현행 v0.2는 독립 외부 검증을 하지 않았음을 밝힌다.
// - 2026-12-17 시윤님 피드백: 오늘 화면 맨 위 카드의 "자세히 보기"(embedded) 안에서는 겹치는 설명을 뺀다.
//   결과 정의 문단은 큰 숫자 아래 문장과 같고, 안내 상자는 숫자 아래 "주의 안내 ›"(FixedNotice, MSG-018 전 항목)와 같다.
//   따로 보이는 카드(embedded 아님)는 위 카드가 없으므로 그대로 둔다.
//   넣은 값 이름은 REQ-PRED-009 그대로(검사 당시 / 현재, #224 명석님 리뷰).
//   #224 리뷰(시윤님): 넣은 값 소개는 "계산에 사용된 정보"로, "왜 이런 안내가 붙나요?"는 "주의 안내 ›" 한 곳으로 합친다.
// - 결과 정의는 정확한 표현 그대로: "LDL-C 160 mg/dL 이상 또는 지질강하제 시작".
// - SHAP은 방향만 쉬운 문장으로(SR-027: 원인·예방 효과 아님).
// - 막대는 처음 보일 때 한 번 차오른다(움직임 줄이기 설정이면 바로 표시). SHAP은 가운데 0에서 양쪽으로 뻗는 회색 막대로,
//   색이 좋음·나쁨처럼 읽히지 않게 방향(▲▼)으로만 구분한다(2026-12-10 인터페이스 개선).
import type { DemoResult, Stage } from "../logic/demoPredict";
import { STAGE_KO } from "../logic/demoPredict";
import { useCountUp, useReveal } from "./motion";
import { WHY_NOTICE } from "./resultHero";

// 모델 입력 3개 그대로 (z = LDL-C 나이별 백분위, 검사 당시 나이, 현재 폐경 단계)
const SHAP_TEXT: Record<number, { name: string; fixed: boolean }> = {
  0: { name: "LDL-C 백분위가", fixed: false },
  1: { name: "검사 당시 나이가", fixed: true },
  2: { name: "현재 폐경 단계가", fixed: true },
};
// 소수 넷째 자리에서 0이면 '영향 없음'으로 보여 준다(0을 '올림'으로 표시하지 않음, #142 리뷰)
const isZero = (v: number) => Math.abs(v) < 0.00005;

export function ResearchCalcCard({ r, stage, examDate, age, onReport, embedded = false }: {
  r: DemoResult; stage: Stage; examDate: string | null; age: number | null; onReport: () => void;
  /** 오늘 화면 맨 위 카드의 "자세히 보기" 안에 넣을 때: 카드 테두리·제목·큰 숫자 막대 없이 (숫자는 위 카드에 이미 있음) */
  embedded?: boolean;
}) {
  const p = r.probability! * 100;
  const items = r.contributions?.items ?? [];
  const max = Math.max(...items.map((x) => Math.abs(x.value)), 1e-6);
  const unstable = stage === "late" || stage === "post";
  const shown = useCountUp(p);
  const on = useReveal([p]);
  return (
    <div className={embedded ? undefined : "card"}>
      {!embedded && <h2 style={{ marginBottom: 4 }}>교육용 AI 연구 계산 ({r.horizonYears}년)</h2>}
      {/* 2026-12-18 멘토링: 오늘 화면(embedded)에서는 "계산에 사용된 정보" 목록을 빼고 설정 > AI 예측 안내에서 설명한다.
          입력 세 가지의 이름은 아래 "무엇이 계산값을 움직였나요?"(REQ-PRED-009)에 그대로 있다 */}
      {!embedded && (
        <p className="sub" style={{ margin: "0 0 6px" }}>
          검사일 {examDate ?? "-"}부터 3년 안에 <b>LDL-C 160 mg/dL 이상 또는 지질강하제 시작</b>이 나타날 가능성을
          미국 SWAN 자료로 만든 연구 모델이 계산한 값이에요. 모델에 넣은 값은 세 가지예요.
        </p>
      )}
      {!embedded && (
      <ul className="sub" style={{ margin: "0 0 10px", paddingLeft: 18, lineHeight: 1.6 }}>
        <li><b>LDL-C 백분위</b>: 검사 당시 같은 나이 한국 여성 중 내 위치</li>
        <li><b>검사 당시 나이</b>: 만 {age ?? "-"}세</li>
        <li><b>현재 폐경 단계</b>: 문진으로 본 {STAGE_KO[stage]} (진단 아님)</li>
      </ul>
      )}

      {/* 중립 막대: 0~100%, 구간·색 구분 없음 */}
      {!embedded && <>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
        <span className="sub" style={{ margin: 0 }}>연구 모델 계산값</span>
        <span className="big-num" style={{ fontSize: "calc(28px * var(--ui-scale))", fontVariantNumeric: "tabular-nums" }}>{shown.toFixed(1)}<span className="sub"> %</span></span>
      </div>
      <div style={{ height: 10, borderRadius: 5, background: "var(--accent-soft)", overflow: "hidden", marginTop: 6 }} aria-label={`연구 모델 계산값 ${p.toFixed(1)}%`}>
        <div className="grow-x" style={{ width: on ? `${Math.min(Math.max(p, 0), 100)}%` : 0, height: "100%", background: "var(--ink)", opacity: 0.55 }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "var(--fs-2xs)", opacity: 0.6, marginTop: 2 }}>
        <span>0%</span><span>50%</span><span>100%</span>
      </div>
      {unstable && <p className="sub" style={{ margin: "6px 0 0" }}>⚠ 이 단계는 값이 크게 달라질 수 있어요.</p>}
      </>}

      {/* 안내 상자(MSG-018 원문)는 따로 보이는 카드에서만. embedded면 위 카드의 "주의 안내 ›"에 같은 항목이 다 있다. */}
      {!embedded && <div className="notice" style={{ marginTop: 10 }}>
        <span>ⓘ</span>
        <span>
          검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님.
          외부 자료(중국 CHARLS) 점검에서 기준 미달(이전 버전 v0.1 기준이며, 현행 v0.2는 독립 외부 검증을 하지 않았어요) · 한국인 검증 아님.
          확률이 실제보다 높게 잡혀 있을 수 있어요.
          <br /><b>LDL-C 검사일부터 3년 기준</b>(이용일부터 아님) · 모델 {r.modelVersion}
        </span>
      </div>}

      {items.length > 0 && (
        <>
          <h2 style={{ margin: "14px 0 4px", fontSize: "var(--fs-md)" }}>무엇이 계산값을 움직였나요?</h2>
          {items.map((it, i) => {
            const zero = isZero(it.value);
            const up = it.value > 0;
            const meta = SHAP_TEXT[i] ?? { name: it.feature, fixed: true };
            const w = zero ? 0 : Math.max(4, Math.round((Math.abs(it.value) / max) * 50)); // 가운데 기준 한쪽 최대 50%
            return (
              <div key={it.feature} style={{ margin: "8px 0" }}>
                <div style={{ fontSize: "var(--fs-xs)" }}>
                  <b>{meta.name}</b> {zero ? <>계산값에 <b>영향을 주지 않았어요</b></> : <>계산값을 <b>{up ? "올렸어요 ▲" : "내렸어요 ▼"}</b></>}
                  {meta.fixed && <span className="sub" style={{ margin: 0 }}> · 생활습관으로 바뀌는 부분은 아니에요</span>}
                </div>
                <div className="diverge" aria-hidden="true">
                  <span className="mid" />
                  <span className="grow-x" style={{ [up ? "left" : "right"]: "50%", width: on ? `${w}%` : 0 }} />
                </div>
              </div>
            );
          })}
          <p className="sub" style={{ margin: "6px 0 0" }}>
            계산에 어떻게 쓰였는지만 보여 줘요. 원인이나 예방 효과가 아니에요. LDL 관리는{" "}
            <button className="link" style={{ padding: 0, color: "var(--accent)" }} onClick={onReport}>상담 리포트</button>를 들고 의료진과 정해요.
          </p>
        </>
      )}

      {/* embedded면 위 카드 "주의 안내 ›" 안에 같은 설명이 있다 (#224 시윤님 리뷰: 한 곳으로 합침) */}
      {!embedded && (
        <details style={{ marginTop: 10 }}>
          <summary className="sub" style={{ cursor: "pointer" }}>왜 이런 안내가 붙나요? ›</summary>
          <p className="sub" style={{ lineHeight: 1.6 }}>{WHY_NOTICE}</p>
        </details>
      )}
    </div>
  );
}
