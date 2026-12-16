// SHAP 막대 (REQ-PRED-009·010, SR-027). 본 흐름 B 결과와 교육용 시연이 같이 쓴다.
// - 입력 3개(LDL-C 백분위·검사 당시 나이·현재 폐경 단계)가 이번 계산값을 올렸는지 내렸는지만 보여 준다.
// - 기여값을 확률 감소량·예방 효과·원인으로 표현하지 않는다. 숫자는 보여 주지 않는다.
// - 나이·폐경 단계는 '바꿀 수 없는 특성', LDL-C는 실제 검사값이며 낮추는 방법은 의료진 상담으로 연결한다.
import type { ReactNode } from "react";

export interface ShapItem { feature: string; value: number }

export function PredShap({ items, consult }: { items: ShapItem[]; consult?: ReactNode }) {
  const max = Math.max(...items.map((x) => Math.abs(x.value)), 1e-6);
  return (
    <div>
      <h2 style={{ marginBottom: 6 }}>이번 계산에 영향을 준 입력</h2>
      <p className="sub" style={{ margin: "0 0 10px" }}>
        세 입력이 이번 계산값을 올렸는지(▲) 내렸는지(▼)만 보여 줘요. 원인이나 예방 효과를 뜻하지 않아요.
      </p>
      {items.map((it, i) => {
        const up = it.value >= 0;
        const w = Math.max(4, Math.round((Math.abs(it.value) / max) * 100));
        const fixed = i > 0; // 0: LDL-C, 1: 나이, 2: 폐경 단계
        return (
          <div key={it.feature} style={{ marginBottom: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "var(--fs-xs)" }}>
              <span>
                <b>{it.feature}</b>{" "}
                <span className={`chip ${fixed ? "" : "sage"}`}>{fixed ? "바꿀 수 없는 특성" : "실제 검사값"}</span>
              </span>
              <span style={{ fontWeight: 700, color: up ? "var(--warn-ink)" : "var(--accent)" }}>{up ? "▲ 올림" : "▼ 내림"}</span>
            </div>
            <div style={{ display: "flex", height: 10, marginTop: 4, background: "var(--accent-soft)", borderRadius: 6, overflow: "hidden" }}>
              <div style={{ flex: 1, display: "flex", justifyContent: "flex-end" }}>
                {!up && <div style={{ width: `${w}%`, background: "var(--accent)" }} />}
              </div>
              <div style={{ width: 2, background: "var(--ink)" }} />
              <div style={{ flex: 1 }}>
                {up && <div style={{ width: `${w}%`, height: "100%", background: "var(--warn-ink)" }} />}
              </div>
            </div>
            {!fixed && (
              <p className="sub" style={{ margin: "4px 0 0" }}>
                LDL 콜레스테롤 관리는 의료진과 상담해 진료지침의 생활요법 안내를 따라 주세요. 계산값을 낮추는 방법으로 쓰지 않아요.
                {consult}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
