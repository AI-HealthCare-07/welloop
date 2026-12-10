import { useNavigate } from "react-router-dom";
import { GuidanceCard } from "../components/ui";
import { LdlResultCard } from "../components/ldlResultCard";
import { ResearchCalcCard } from "../components/researchCalcCard";
import { ageOn, fromKey } from "../logic/dates";
import { PredShap } from "../components/predShap";
import { buildGuidance } from "../logic/guidance";
import { STAGE_KO } from "../logic/demoPredict";
import { FIXED_NOTICES, PREDICTION_ENABLED, REASON_TEXT, judgeUser, type UserJudgment } from "../logic/judgeUser";
import { useApp } from "../state/AppState";
import { WeekStreak } from "./notiStreak";
import { judgmentFromServer } from "../api/assessment";
import { EmergencyInfoCard } from "../components/emergencyCard";

const tgLabel = { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" } as const;

/**
 * 오늘 화면 배치 (2026-12-10 사용자 이해도 개선).
 * "new": 내 검사 결과(진료지침 기준 비교·같은 나이 백분위)를 맨 위에, 교육용 연구 계산은 접힌 카드로 아래에 둔다.
 * "old": 이전 배치(연구용 계산 카드 먼저 + 고정 안내 4개 + SHAP). 팀 결정에 따라 되돌릴 수 있게 남겨 둔다.
 */
const RESULT_LAYOUT: "new" | "old" = "new";

// 평가 결과·오늘 화면 (§2 분기표, REQ-PRED-001~010).
// A: 검사 등록 안내 · B: 연구용 3년 예측 확률 + 고정 안내 + SHAP · C: 사유별 안내. 모든 분기에 공통 건강관리 안내.
// 확률은 등급·점수로 바꾸지 않는다(SR-012). 실제 출시 때는 PREDICTION_ENABLED=false로 B도 안내만 보여 준다(SR-040).
export default function Today() {
  const nav = useNavigate();
  const { profile, assessment, selectedChallenges, live, server } = useApp();
  const c = assessment.checkup;
  // 서버 모드: GET /determinations/latest (분기·확률·SHAP·사유 문구·안내). 판정이 아직 없으면(평가 전) 결과 카드를 숨긴다.
  const j = !assessment.consent_health_data ? null
    : live ? (server.determination ? judgmentFromServer(server.determination, profile, server.questionnaire, c) : null)
    : judgeUser(profile, assessment);

  if (RESULT_LAYOUT === "new") {
    const hasLdl = assessment.consent_health_data && c?.ldl != null;
    const examDate = c?.exam_date ?? null;
    const ageAtExam = profile.birth_date ? ageOn(profile.birth_date, examDate ? fromKey(examDate) : new Date()) : null;
    // 검사 결과 카드가 LDL 해석을 맡으므로 공통 안내에서 겹치는 LDL 문구는 뺀다
    const LDL_DUP = ["검사 결과를 기록했어요", "가까운 시일 안에 진료", "검사 결과는 의료진과 상의", "중성지방이 400 이상이라", "검사일로부터 2년이 지났어요"];
    const guidance = buildGuidance(assessment).filter((g) => !LDL_DUP.some((d) => g.text.includes(d)));
    return (
      <>
        <h1>오늘의 건강</h1>
        {assessment.consent_health_data && <WeekStreak compact />}
        {hasLdl && (
          <LdlResultCard
            ldl={c!.ldl!}
            examDate={examDate}
            ageAtExam={ageAtExam}
            female={profile.sex === "FEMALE"}
            tgOver400={c!.tg_status === "GE_400"}
            expired={!!j?.expired}
            onChallenge={() => nav(selectedChallenges.length > 1 ? "/challenges" : "/challenges/pick")}
            onReport={() => nav("/report")}
            onEdit={() => nav("/checkup")}
          />
        )}
        {assessment.consent_health_data && !hasLdl && (
          <div className="card">
            <h2>검사 결과를 넣어 보세요</h2>
            <p className="sub" style={{ margin: "0 0 10px" }}>건강검진 LDL 콜레스테롤 값을 넣으면 진료지침 기준과 비교해 드려요. 검사 결과가 없어도 챌린지와 기록은 바로 쓸 수 있어요.</p>
            <button className="primary" style={{ width: "100%" }} onClick={() => nav("/checkup")}>검진 결과 넣기</button>
          </div>
        )}
        {j && <ResearchSection j={j} onCheckup={() => nav("/checkup")} onReport={() => nav("/report")} />}
        <GuidanceCard items={guidance} />
        <EmergencyInfoCard />
        <button className="primary" style={{ width: "100%" }} onClick={() => nav(selectedChallenges.length > 1 ? "/challenges" : "/challenges/pick")}>
          {selectedChallenges.length > 1 ? "오늘의 챌린지 하러 가기" : "맞춤 챌린지 보기"}
        </button>
      </>
    );
  }

  return (
    <>
      <h1>평가를 마쳤어요</h1>
      {assessment.consent_health_data && <WeekStreak compact />}
      {j && <ResultCard j={j} onCheckup={() => nav("/checkup")} onReport={() => nav("/report")} />}
      <GuidanceCard items={buildGuidance(assessment)} />
      <EmergencyInfoCard />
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

// 연구 계산 영역 (new 배치): B는 접힌 카드, C는 "이번엔 보여 드리지 않아요" 한 줄 + 사유, A는 숨김(검사 넣기 카드가 대신).
const NEW_REASON_TEXT: Partial<Record<string, string>> = {
  AGE_OUT_OF_RANGE: "이 계산은 만 42~56세 여성 자료로만 만들어서 이번엔 보여 드리지 않아요.",
  SEX_NOT_FEMALE: "이 계산은 여성 자료로만 만들어서 이번엔 보여 드리지 않아요.",
};

function ResearchSection({ j, onCheckup, onReport }: { j: UserJudgment; onCheckup: () => void; onReport: () => void }) {
  // 처리 실패를 분기보다 먼저 본다: 서버 FAILED는 branch가 없어 C로 읽힐 수 있다 (REQ-PRED-012, #138 리뷰)
  if (j.failed) {
    return <div className="card"><div className="notice warn"><span>!</span><span>{j.serverNotices?.[0] ?? "교육용 연구 계산을 지금은 하지 못했어요. 입력한 정보와 다른 기능은 그대로예요."}</span></div></div>;
  }
  if (j.branch === "A") return null;
  if (j.branch === "B") {
    if (!PREDICTION_ENABLED || j.predictionDisabled) return null;
    if (j.failed || !j.result || j.result.probability == null) {
      return <div className="card"><div className="notice warn"><span>!</span><span>{j.serverNotices?.[0] ?? "교육용 연구 계산을 지금은 하지 못했어요. 입력한 정보와 다른 기능은 그대로예요."}</span></div></div>;
    }
    return <ResearchCalcCard r={j.result} stage={j.stage} examDate={j.examDate} age={j.age} onReport={onReport} />;
  }
  return (
    <div className="card">
      <h2 style={{ marginBottom: 6 }}>교육용 연구 계산 (3년)</h2>
      {j.reasons.map((r, i) => (
        <p key={`${r}-${i}`} className="sub" style={{ margin: "0 0 6px" }}>· {NEW_REASON_TEXT[r] ?? j.reasonTexts?.[i] ?? REASON_TEXT[r] ?? r}</p>
      ))}
      <p className="sub" style={{ margin: "4px 0 0" }}>위의 검사 결과 비교, 챌린지, 기록은 모두 그대로 쓸 수 있어요.</p>
      {j.reasons.includes("TG_UNKNOWN") && <button className="ghost" style={{ width: "100%", marginTop: 8 }} onClick={onCheckup}>중성지방 상태 고치기</button>}
    </div>
  );
}

function ResultCard({ j, onCheckup, onReport }: { j: UserJudgment; onCheckup: () => void; onReport: () => void }) {
  const stageLine = (
    <p className="sub" style={{ margin: "0 0 8px" }}>
      문진으로 본 현재 폐경 단계: <b>{STAGE_KO[j.stage]}</b> (진단 아님)
    </p>
  );

  if (j.branch === "A") {
    return (
      <div className="card">
        <h2>연구용 계산 결과</h2>
        {stageLine}
        <p style={{ margin: "0 0 6px", fontWeight: 700 }}>{j.expired ? "검사일로부터 2년이 지난 검사예요" : "아직 계산할 검사 결과가 없어요"}</p>
        {j.reasons.map((r, i) => <p key={r} className="sub" style={{ margin: "0 0 8px" }}>{j.reasonTexts?.[i] ?? REASON_TEXT[r]}</p>)}
        <button className="ghost" style={{ width: "100%" }} onClick={onCheckup}>검사 결과 등록하기</button>
      </div>
    );
  }

  if (j.branch === "C") {
    return (
      <div className="card">
        <h2>연구용 계산 결과</h2>
        {stageLine}
        <p style={{ margin: "0 0 6px", fontWeight: 700 }}>이번에는 계산하지 않아요</p>
        {j.reasons.map((r, i) => (
          <div key={`${r}-${i}`} className={`notice ${r === "LDL_TG_OVER_400" || r === "LDL_GE_160" ? "warn" : ""}`}>
            <span>ⓘ</span><span>{j.reasonTexts?.[i] ?? REASON_TEXT[r] ?? r}</span>
          </div>
        ))}
        {j.reasons.includes("TG_UNKNOWN") && <button className="ghost" style={{ width: "100%" }} onClick={onCheckup}>중성지방 상태 고치기</button>}
      </div>
    );
  }

  // B
  if (!PREDICTION_ENABLED || j.predictionDisabled) {
    // 실제 출시 모드: 내부 추론을 하지 않고 공통 건강관리 안내만 (SR-040). 서버도 같은 스위치로 예측을 막는다.
    return null;
  }
  if (j.failed || !j.result || j.result.probability == null) {
    return (
      <div className="card">
        <h2>연구용 계산 결과</h2>
        <div className="notice warn"><span>!</span><span>{j.serverNotices?.[0] ?? "지금은 계산하지 못했어요. 입력한 정보는 그대로 있고 다시 넣을 필요가 없어요. 챌린지와 기록은 계속 쓸 수 있어요."}</span></div>
      </div>
    );
  }
  const r = j.result;
  const p = r.probability!;
  return (
    <div className="card">
      <h2>연구용 모델 계산 ({r.horizonYears}년)</h2>
      {stageLine}
      <div style={{ textAlign: "center", marginTop: 4 }}>
        <span className="big-num">{(p * 100).toFixed(1)}<span className="sub"> %</span></span>
      </div>
      <p className="sub" style={{ margin: "6px 0 8px" }}>
        {r.outcome}에 대해 연구용 모델이 계산한 값이에요. 기준 LDL 콜레스테롤 검사일 {j.examDate} · 검사 당시 만 {j.age}세.
      </p>
      {(j.stage === "late" || j.stage === "post") && (
        <div className="notice warn"><span>⚠</span><span>이 단계는 값이 크게 달라질 수 있어요. 숫자 하나로 받아들이지 말아 주세요.</span></div>
      )}
      {FIXED_NOTICES.map((t) => (
        <div key={t} className="notice"><span>ⓘ</span><span>{t}</span></div>
      ))}
      <p className="sub" style={{ margin: "0 0 12px" }}>모델 {r.modelVersion} · 미국 SWAN 자료로 학습했어요. LDL 콜레스테롤 수치만으로 판단하는 것보다 낫다는 뜻이 아니에요.</p>
      {r.contributions && (
        <PredShap
          items={r.contributions.items}
          consult={<><br /><button className="link" style={{ padding: 0, color: "var(--accent)" }} onClick={onReport}>의료진과 상담할 때 쓸 리포트 보기 ›</button></>}
        />
      )}
    </div>
  );
}
