import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented, TopBar } from "../components/ui";
import { PERSONAS, STAGE_KO, pctCitation, predictDemo } from "../logic/demoPredict";
import { PredShap } from "../components/predShap";

// 교육용 예측 시연 모드 (REQ-PRED-014, #92 제안).
// - 실제 계정 데이터와 분리된 가상 인물만 쓴다. 실제 기록을 불러오거나 저장하지 않는다.
// - 계산은 브라우저에서 한다 (logic/demoPredict.ts, 통합 모델 unified-pct-v0.2-candidate, DR-030).
// - 상단 표시와 모델 버전은 항상 보여 준다.
// - LDL-C 슬라이더는 "출발 LDL-C가 다른 가상 인물"을 보여 주는 것이다. 같은 사람의 변화나 생활습관 효과로 쓰지 않는다 (SR-028·029).

export default function DemoMode() {
  const nav = useNavigate();
  const [key, setKey] = useState(PERSONAS[1].key);
  const persona = PERSONAS.find((x) => x.key === key)!;
  const [ldl, setLdl] = useState<number | null>(persona.data.ldl);

  const choose = (k: string) => {
    setKey(k);
    setLdl(PERSONAS.find((x) => x.key === k)!.data.ldl);
  };
  const r = useMemo(() => predictDemo({ ...persona.data, ldl }), [persona, ldl]);
  const canSlide = persona.data.ldl != null;

  return (
    <div className="phone">
      <div className="demo-banner">{r.labels.join(" · ")}</div>
      <TopBar onBack={() => nav(-1)} />
      <div className="content">
        <h1>AI 예측 시연</h1>
        <p className="sub">실제 계정·건강기록과 분리된 가상 인물로 연구용 모델이 어떻게 계산하는지 보여 줘요.</p>

        <div className="card">
          <h2>가상 인물</h2>
          <Segmented options={PERSONAS.map((x, i) => ({ value: x.key, label: String(i + 1) }))} value={key} onChange={choose} />
          <p style={{ margin: "10px 0 4px", fontWeight: 700 }}>{persona.title}</p>
          <p className="sub" style={{ margin: 0 }}>{persona.story}</p>
          <p className="sub" style={{ margin: "6px 0 0" }}>
            검사 당시 만 {persona.data.age}세 · {STAGE_KO[persona.data.stage]}
          </p>
        </div>

        {canSlide && (
          <div className="card">
            <h2>출발 LDL-C가 다른 가상 인물: {ldl} mg/dL</h2>
            <input type="range" min={80} max={170} value={ldl ?? 0} onChange={(e) => setLdl(Number(e.target.value))} aria-label="가상 인물의 LDL-C" />
            <p className="sub" style={{ margin: "6px 0 0" }}>같은 사람의 LDL-C가 바뀐 게 아니라, 나이·폐경 단계는 같고 검사 결과만 다른 가상 인물이에요.</p>
          </div>
        )}

        <div className="card">
          <h2>연구용 모델 계산 ({r.horizonYears}년)</h2>
          {r.branch === "B" && r.probability != null ? (
            <>
              <div style={{ textAlign: "center", marginTop: 4 }}>
                <span className="big-num">{(r.probability * 100).toFixed(1)}<span className="sub"> %</span></span>
              </div>
              <p className="sub" style={{ margin: "6px 0 0" }}>{r.outcome}에 대해 모델이 계산한 값이에요. 이 사람의 위험이나 발병 확률이라는 뜻이 아니에요.</p>
              <p className="sub" style={{ margin: "4px 0 0" }}>가상 인물의 LDL-C 검사일부터 3년 기준(이용일부터 아님)이에요. 확률이 높게 잡혀 있을 수 있어요.</p>
              {(persona.data.stage === "late" || persona.data.stage === "post") && (
                // REQ-PRED-014 (#106): 이행기 후기·폐경 후는 값의 흔들림이 커서 안내를 고정하고 확률 범위는 보여 주지 않는다 (#102)
                <div className="notice warn" style={{ marginTop: 8, marginBottom: 0 }}>
                  <span>⚠</span><span>이 단계는 값이 크게 달라질 수 있어요. 숫자 하나로 받아들이지 말아 주세요.</span>
                </div>
              )}
            </>
          ) : (
            <>
              <p style={{ margin: "4px 0", fontWeight: 700 }}>{r.branch === "A" ? "예측하지 않아요 (A)" : "예측하지 않아요 (C)"}</p>
              {r.reasons.map((x) => (
                <p key={x.code} className="sub" style={{ margin: "2px 0" }}>{x.message}</p>
              ))}
              <p className="sub" style={{ margin: "6px 0 0" }}>
                {r.branch === "A" ? "실제 서비스라면 검진을 안내해요." : "실제 서비스라면 사유별 안내와 진료 상담을 안내해요."}
              </p>
            </>
          )}
        </div>

        {r.branch === "B" && r.contributions && (
          <div className="card">
            <PredShap items={r.contributions.items} />
          </div>
        )}

        <div className="card">
          <h2>같은 나이 한국 여성과 비교 (모델 아님)</h2>
          <div style={{ textAlign: "center", fontSize: "var(--fs-base)", fontWeight: 700, margin: "4px 0 6px" }}>
            {r.ldlPercentile ? r.ldlPercentile.label : ldl == null ? "LDL-C 값이 없어요" : "이 나이는 기준표가 없어요 (40~59세)"}
          </div>
          {r.ldlPercentile && (
            <p className="sub" style={{ margin: 0 }}>
              국건영 2022~2024 여성의 직접 측정값·계산값을 함께 쓴 기준 집단 통계예요. 예측이나 위험도가 아니고, 정상·비정상 판단도 아니에요.
              <br />
              출처: {pctCitation}
            </p>
          )}
        </div>

        {/* 외부 검증 카드: 태은님 PR #97의 카드를 그대로 옮겼다. 근거는 docs/planning/WELLOOP_CHARLS_외부검증_결과.md */}
        <div className="card">
          <h2>이 모델을 믿기 어려운 이유</h2>
          <div className="val-rows">
            <div><span>미국 자료(SWAN) 안에서</span><b>0.81</b></div>
            <div><span>중국 자료(CHARLS)로 외부 점검</span><b>0.61</b></div>
            <div><span>LDL 수치 하나만 썼을 때</span><b>0.62</b></div>
          </div>
          <p className="sub" style={{ margin: "8px 0 0", lineHeight: 1.6 }}>
            맞히는 힘(AUROC, 0.5는 찍기)은 외부 자료에서 미리 정한 기준 0.75에 못 미쳤고, LDL 수치 하나만 쓴 것과 같았어요.
            예측이 높은 상위 10%는 실제(15.0%)보다 약 3배 높게(42.7%) 예측했어요. 그래서 지금 교육 프로젝트에서는 고정 안내와 함께
            연구용 결과로만 보여 주고, 실제 출시 때는 개인 예측과 SHAP을 빼고 검진 결과와 진료지침 기준(160·190) 안내로 가요(SR-040).
            (도엽님 세 자료 정리, 2026-12-07 · 한국인 검증은 아님)
          </p>
        </div>

        {r.notes.map((n) => (
          <div key={n} className="notice"><span>ⓘ</span><span>{n}</span></div>
        ))}
        <div className="notice">
          <span>ⓘ</span>
          <span>
            이 숫자는 가상 인물의 연구용 계산이에요. 생활습관이나 챌린지의 효과가 아니며, LDL-C 수치만으로 판단하는 것보다 낫다는 뜻도 아니에요.
            모델 {r.modelVersion} · 미국 SWAN 자료로 학습했어요.
          </span>
        </div>
      </div>
    </div>
  );
}
