import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented, TopBar } from "../components/ui";
import { ldlPercentile } from "../mocks/ldlPercentile";

// 교육용 예측 시연 모드 (REQ-PRED-014, #92 제안).
// - 실제 계정 데이터와 분리된 가상 인물만 쓴다. 실제 기록을 불러오거나 저장하지 않는다.
// - 상단 표시는 항상 고정한다.
// - 예측값은 ai_worker 시연용 엔드포인트(도엽님 담당)가 연결되면 채운다. 그 전에는 숫자를 만들지 않는다.
const personas = [
  { id: "A", name: "가상 인물 A", age: 48, waist: 84, sbp: 128, smoking: false, ldl: 142 },
  { id: "B", name: "가상 인물 B", age: 51, waist: 91, sbp: 136, smoking: true, ldl: 150 },
];

/** 같은 나이대 여성 LDL-C 분포에서의 위치 (모델 아님, #94). 5 미만·95 초과는 묶어서 보여준다. */
export function percentileText(age: number, ldl: number): string | null {
  const lo = Math.floor(age / 5) * 5;
  const band = ldlPercentile.bands[`${lo}-${lo + 4}`];
  if (!band || band.n < 100) return null;
  const pts = Object.entries(band.pcts).map(([p, v]) => [Number(p), v] as const).sort((a, b) => a[0] - b[0]);
  if (ldl < pts[0][1]) return "100명 중 5번째보다 낮은 쪽";
  if (ldl > pts[pts.length - 1][1]) return "100명 중 95번째보다 높은 쪽";
  for (let i = 1; i < pts.length; i++) {
    const [p0, v0] = pts[i - 1], [p1, v1] = pts[i];
    if (ldl <= v1) {
      const p = v1 === v0 ? p1 : p0 + ((ldl - v0) / (v1 - v0)) * (p1 - p0);
      return `100명 중 ${Math.round(p)}번째쯤`;
    }
  }
  return null;
}

async function predictDemo(_input: { model: "MODEL_1" | "MODEL_2"; ldl: number; personaId: string }): Promise<number | null> {
  // TODO(ai_worker): POST /api/v1/demo/predict 연결. 연결 전에는 null.
  return null;
}

export default function DemoMode() {
  const nav = useNavigate();
  const [pid, setPid] = useState("A");
  const [model, setModel] = useState<"MODEL_1" | "MODEL_2">("MODEL_1");
  const p = personas.find((x) => x.id === pid)!;
  const [ldl, setLdl] = useState(p.ldl);
  const [prob, setProb] = useState<number | null>(null);

  const run = async (v: number) => { setLdl(v); setProb(await predictDemo({ model, ldl: v, personaId: pid })); };

  return (
    <div className="phone">
      <div className="demo-banner">가상 데이터 · 교육용 · 예방 효과 아님 · 검증되지 않은 연구용 모델</div>
      <TopBar onBack={() => nav(-1)} />
      <div className="content">
        <h1>AI 예측 시연</h1>
        <p className="sub">실제 계정·건강기록과 분리된 가상 인물로 모델 동작을 보여 줘요.</p>
        <div className="card">
          <h2>가상 인물</h2>
          <Segmented options={personas.map((x) => ({ value: x.id, label: x.name }))} value={pid} onChange={(v) => { setPid(v); const np = personas.find((x) => x.id === v)!; setLdl(np.ldl); setProb(null); }} />
          <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>만 {p.age}세 · 허리 {p.waist}cm · 수축기 {p.sbp} · {p.smoking ? "흡연" : "비흡연"}</p>
        </div>
        <div className="card">
          <h2>모델</h2>
          <Segmented options={[{ value: "MODEL_1", label: "모델 1 (5년)" }, { value: "MODEL_2", label: "모델 2 (3년)" }]} value={model} onChange={(v) => { setModel(v); setProb(null); }} />
          {model === "MODEL_2" && <div className="notice warn" style={{ marginTop: 10 }}>모델 2는 확률이 실제보다 높게 잡혀 있을 수 있어요 (DR-010).</div>}
        </div>
        <div className="card">
          <h2>LDL-C를 바꿔 보세요: {ldl} mg/dL</h2>
          <input type="range" min={80} max={159} value={ldl} onChange={(e) => run(Number(e.target.value))} />
          <div style={{ textAlign: "center", marginTop: 12 }}>
            {prob == null ? (
              <p className="sub" style={{ margin: 0 }}>예측값은 ai_worker 시연 엔드포인트 연결 후 표시돼요.</p>
            ) : (
              <span className="big-num">{(prob * 100).toFixed(1)}<span className="sub"> %</span></span>
            )}
          </div>
        </div>
        <div className="card">
          <h2>같은 나이대 여성과 비교 (모델 아님)</h2>
          <div style={{ textAlign: "center", fontSize: 18, fontWeight: 700, margin: "4px 0 6px" }}>
            {percentileText(p.age, ldl) ?? "이 나이대는 기준표가 없어요"}
          </div>
          <p className="sub" style={{ margin: 0 }}>
            LDL-C가 낮은 쪽부터 줄을 세웠을 때의 위치예요. {ldlPercentile.label} 기준 집단 통계이고, 예측이나 위험도가 아니에요.
          </p>
        </div>
        <div className="card">
          <h2>이 모델을 믿기 어려운 이유</h2>
          <div className="val-rows">
            <div><span>미국 자료(SWAN) 안에서</span><b>0.81</b></div>
            <div><span>중국 자료(CHARLS)로 외부 점검</span><b>0.61</b></div>
            <div><span>LDL 수치 하나만 썼을 때</span><b>0.62</b></div>
          </div>
          <p className="sub" style={{ margin: "8px 0 0", lineHeight: 1.6 }}>
            맞히는 힘(AUROC, 0.5는 찍기)은 외부 자료에서 미리 정한 기준 0.75에 못 미쳤고, LDL 수치 하나만 쓴 것과 같았어요.
            예측이 높은 상위 10%는 실제(15.0%)보다 약 3배 높게(42.7%) 예측했어요. 그래서 실제 서비스에서는 개인 예측을 끄고
            검진 결과와 진료지침 기준(160·190) 안내로 가요. (도엽님 세 자료 정리, 2026-12-07 · 한국인 검증은 아님)
          </p>
        </div>
        <div className="notice">
          <span>ⓘ</span>
          <span>이 숫자는 가상 인물의 연구용 계산이에요. 생활습관이나 챌린지의 효과가 아니며, LDL-C 수치만으로 판단하는 것보다 낫다는 뜻도 아니에요.</span>
        </div>
      </div>
    </div>
  );
}
