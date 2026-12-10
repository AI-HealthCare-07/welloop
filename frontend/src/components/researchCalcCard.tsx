// 연구용 3년 계산 카드 — 오늘 화면에서 검사 결과 카드 아래, 기본은 접힌 상태.
// MSG-018 고정 안내 4개(연구용·진단 아님·예방 효과 아님 / CHARLS 기준 미달·한국인 검증 아님 / 높게 잡힐 수 있음 /
// 검사일부터 3년)의 내용을 한 상자에 모두 담는다. 숫자 옆에서 빠지지 않게 펼친 화면 맨 위에 둔다.
// SHAP은 방향만 쉬운 말로(SR-027: 원인·예방 효과 아님). 확률은 등급·점수로 바꾸지 않는다(SR-012).
import type { DemoResult, Stage } from "../logic/demoPredict";
import { STAGE_KO } from "../logic/demoPredict";

const SHAP_TEXT: Record<number, { name: string; fixed: boolean }> = {
  0: { name: "LDL 콜레스테롤 값이", fixed: false },
  1: { name: "검사 당시 나이가", fixed: true },
  2: { name: "폐경 단계가", fixed: true },
};

export function ResearchCalcCard({ r, stage, examDate, age, onReport }: {
  r: DemoResult; stage: Stage; examDate: string | null; age: number | null; onReport: () => void;
}) {
  const p = (r.probability! * 100).toFixed(1);
  const items = r.contributions?.items ?? [];
  const max = Math.max(...items.map((x) => Math.abs(x.value)), 1e-6);
  const unstable = stage === "late" || stage === "post";
  return (
    <div className="card">
      <details>
        <summary style={{ cursor: "pointer", listStyle: "none" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 style={{ margin: 0 }}>교육용 연구 계산 (3년)</h2>
            <span className="chip">펼쳐 보기 ›</span>
          </div>
          <p className="sub" style={{ margin: "6px 0 0" }}>AI 연구 모델이 어떻게 계산하는지 볼 수 있어요. 진료 판단에는 쓰지 않아요.</p>
        </summary>

        <div className="notice" style={{ marginTop: 12 }}>
          <span>ⓘ</span>
          <span>
            검증되지 않은 교육용 연구 모델이에요. 진단이나 예방 효과가 아니에요. 한국인으로 확인되지 않았고
            (중국 자료 점검에서 기준 미달) 실제보다 높게 나올 수 있어요.
            <br /><b>검사일 {examDate ?? "-"}부터 3년 기준</b>(이용일부터 아님) · 모델 {r.modelVersion}
          </span>
        </div>

        <p style={{ margin: "10px 0 4px", lineHeight: 1.6 }}>
          검사 당시 만 {age ?? "-"}세 · {STAGE_KO[stage]} · LDL 값이 비슷한 미국 여성 자료로 계산하면,
          <b> 3년 안에 LDL이 160을 넘거나 콜레스테롤 약을 시작한 경우</b>가
        </p>
        <div style={{ textAlign: "center" }}>
          <span className="big-num" style={{ fontSize: 30 }}>{p}<span className="sub"> %</span></span>
          {unstable && <div className="sub" style={{ marginTop: 2 }}>⚠ {STAGE_KO[stage]}는 계산값이 크게 흔들려요</div>}
        </div>

        {items.length > 0 && (
          <>
            <h2 style={{ margin: "14px 0 4px", fontSize: 15 }}>무엇이 계산값을 움직였나요?</h2>
            {items.map((it, i) => {
              const up = it.value >= 0;
              const meta = SHAP_TEXT[i] ?? { name: it.feature, fixed: true };
              const w = Math.max(4, Math.round((Math.abs(it.value) / max) * 100));
              return (
                <div key={it.feature} style={{ margin: "8px 0" }}>
                  <div style={{ fontSize: 13 }}>
                    <b>{meta.name}</b> 계산값을 <b style={{ color: up ? "var(--warn-ink)" : "var(--accent)" }}>{up ? "올렸어요 ▲" : "내렸어요 ▼"}</b>
                    {meta.fixed && <span className="sub" style={{ margin: 0 }}> · 생활습관으로 바뀌는 부분은 아니에요</span>}
                  </div>
                  <div style={{ height: 6, marginTop: 4, background: "var(--accent-soft)", borderRadius: 4 }}>
                    <div style={{ width: `${w}%`, height: "100%", borderRadius: 4, background: up ? "var(--warn-ink)" : "var(--accent)", opacity: 0.8 }} />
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

        <details style={{ marginTop: 10 }}>
          <summary className="sub" style={{ cursor: "pointer" }}>왜 이런 안내가 붙나요? ›</summary>
          <p className="sub" style={{ lineHeight: 1.6 }}>
            이 모델은 미국 SWAN 자료로 만들었고, 중국 CHARLS 자료로 점검했을 때 맞히는 힘(AUROC)이 미리 정한 기준 0.75에 못 미쳤어요.
            LDL 수치 하나만 본 것과 비슷했고, 계산값이 높은 쪽은 실제보다 약 3배 높게 나왔어요. 그래서 교육용으로만 보여 드리고,
            실제 서비스에서는 이 계산을 빼요.
          </p>
        </details>
      </details>
    </div>
  );
}
