import { useNavigate } from "react-router-dom";
import { GuidanceCard } from "../components/ui";
import { buildGuidance } from "../logic/guidance";
import { useApp } from "../state/AppState";

const tgLabel = { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" } as const;

// 평가 결과·오늘 화면. 예측 확률·등급은 표시하지 않는다 (REQ-PRED-006, REQ-DASH-003).
export default function Today() {
  const nav = useNavigate();
  const { assessment, selectedChallenges } = useApp();
  const c = assessment.checkup;

  return (
    <>
      <h1>평가를 마쳤어요</h1>
      <GuidanceCard items={buildGuidance(assessment)} />
      {assessment.consent_health_data && c?.ldl != null && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 style={{ margin: 0 }}>내가 입력한 검사 결과</h2>
            {c.exam_date && <span className="chip">{c.exam_date}</span>}
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 10 }}>
            <span className="sub" style={{ margin: 0 }}>LDL 콜레스테롤</span>
            <span><span className="big-num" style={{ fontSize: 28 }}>{c.ldl}</span><span className="sub"> mg/dL</span></span>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 6 }}>
            <span className="sub" style={{ margin: 0 }}>중성지방</span>
            <span className="chip">{tgLabel[c.tg_status]}</span>
          </div>
        </div>
      )}
      {assessment.consent_health_data && (
        <button className="card list-row" style={{ width: "100%", textAlign: "left" }} onClick={() => nav("/checkup")}>
          <div className="ico">🩺</div>
          <div><div className="t">{c?.ldl != null ? "검진 결과 고치기·새로 넣기" : "검진 결과 넣기"}</div><div className="d">결과지 사진·PDF 또는 직접 입력</div></div>
          <span style={{ marginLeft: "auto" }}>›</span>
        </button>
      )}
      <button className="primary" style={{ width: "100%" }} onClick={() => nav(selectedChallenges.length > 1 ? "/challenges" : "/challenges/pick")}>
        {selectedChallenges.length > 1 ? "오늘의 챌린지 하러 가기" : "맞춤 챌린지 보기"}
      </button>
    </>
  );
}
