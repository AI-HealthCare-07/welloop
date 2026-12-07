import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented, TopBar } from "../components/ui";

// 교육용 예측 시연 모드 (REQ-PRED-014, #92 제안).
// - 실제 계정 데이터와 분리된 가상 인물만 쓴다. 실제 기록을 불러오거나 저장하지 않는다.
// - 상단 표시는 항상 고정한다.
// - 예측값은 ai_worker 시연용 엔드포인트(도엽님 담당)가 연결되면 채운다. 그 전에는 숫자를 만들지 않는다.
const personas = [
  { id: "A", name: "가상 인물 A", age: 48, waist: 84, sbp: 128, smoking: false, ldl: 142 },
  { id: "B", name: "가상 인물 B", age: 51, waist: 91, sbp: 136, smoking: true, ldl: 150 },
];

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
        <div className="notice">
          <span>ⓘ</span>
          <span>이 숫자는 가상 인물의 연구용 계산이에요. 생활습관이나 챌린지의 효과가 아니며, LDL-C 수치만으로 판단하는 것보다 낫다는 뜻도 아니에요.</span>
        </div>
      </div>
    </div>
  );
}
