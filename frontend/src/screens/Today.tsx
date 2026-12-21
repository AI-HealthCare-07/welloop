import { useNavigate } from "react-router-dom";
import { GuidanceCard } from "../components/ui";
import { TodayHeader } from "../components/todayHeader";
import { LdlResultCard } from "../components/ldlResultCard";
import { ResearchCalcCard } from "../components/researchCalcCard";
import { ageOn, fromKey } from "../logic/dates";
import { PredShap } from "../components/predShap";
import { buildGuidance } from "../logic/guidance";
import { STAGE_KO } from "../logic/demoPredict";
import { FIXED_NOTICES, PREDICTION_ENABLED, REASON_TEXT, judgeUser, ldlExpired, type UserJudgment } from "../logic/judgeUser";
import { useApp } from "../state/AppState";
import { WeekStreak } from "./notiStreak";
import { judgmentFromServer } from "../api/assessment";
import { EmergencyInfoCard } from "../components/emergencyCard";
import { CheckupSteps } from "../components/viz3";
import { CalcChecklist } from "../components/todayViz";
import { ResultHero, ResultPreview } from "../components/resultHero";
import { LdlTrajectory } from "../components/ldlTrajectory";
import { FutureCard } from "../components/futureCard";
import { NoticeLinks } from "../components/noticeLinks";
import { canForecast, pastForecastCheck } from "../logic/ldlForecast";
import { ForecastCheckCard } from "../components/forecastCheck";
import { overallWeekRate } from "../logic/notiStreak";
import { todayKey, weekKeys } from "../logic/dates";

const tgLabel = { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" } as const;

/**
 * 오늘 화면 배치 (2026-12-10 사용자 이해도 개선).
 * "new": 내 검사 결과(검사일·값·기존 상담 안내·같은 나이 백분위)와 교육용 연구 계산(중립 막대·고정 안내 한 상자·쉬운 SHAP)을 영역을 나눠 모두 보여 준다.
 * "old": 이전 배치(연구용 계산 카드 먼저 + 고정 안내 4개 + SHAP). 팀 결정에 따라 되돌릴 수 있게 남겨 둔다.
 */
const RESULT_LAYOUT: "new" | "old" = "new";

// 평가 결과·오늘 화면 (§2 분기표, REQ-PRED-001~010).
// A: 검사 등록 안내 · B: 연구용 3년 예측 확률 + 고정 안내 + SHAP · C: 사유별 안내. 모든 분기에 공통 건강관리 안내.
// 확률은 등급·점수로 바꾸지 않는다(SR-012). 실제 출시 때는 PREDICTION_ENABLED=false로 B도 안내만 보여 준다(SR-040).
export default function Today() {
  const nav = useNavigate();
  const { profile, assessment, selectedChallenges, live, server, logs } = useApp();
  const c = assessment.checkup;
  // 서버 모드: GET /determinations/latest (분기·확률·SHAP·사유 문구·안내). 판정이 아직 없으면(평가 전) 결과 카드를 숨긴다.
  const j = !assessment.consent_health_data ? null
    : live ? (server.determination ? judgmentFromServer(server.determination, profile, server.questionnaire, c) : null)
    : judgeUser(profile, assessment);

  if (RESULT_LAYOUT === "new") {
    const hasLdl = assessment.consent_health_data && c?.ldl != null;
    const examDate = c?.exam_date ?? null;
    // 검사일부터 2년 지남 (DR-030). 머리 알약과 검사 결과 카드가 같은 값을 쓴다 (#177 명석님·시윤님 리뷰)
    const expired = ldlExpired(j?.expired, examDate);
    const ageAtExam = profile.birth_date ? ageOn(profile.birth_date, examDate ? fromKey(examDate) : new Date()) : null;
    // 검사 결과 카드가 같은 내용(검사 기록·만료·160·190·TG 400 상담)을 보여 주므로 공통 안내에서는 뺀다
    // 2026-12-16: "검사 결과가 없어도 챌린지·기록을 쓸 수 있어요"는 검진 넣기 카드·예시 카드에 같은 말이 있어 안내 목록에서는 뺀다
    const guidance = buildGuidance(assessment, profile.sex).filter((g) => !(hasLdl && g.kind === "ldl_result") && g.kind !== "no_checkup");
    // 이번 주 달성률 0~1, 미집계 null (REQ-DASH-005). 서버 모드는 GET /challenges/active 값(%)
    const weekRate = !assessment.consent_health_data ? null : live
      ? (server.active?.overall_weekly_rate == null ? null : Math.min(server.active.overall_weekly_rate / 100, 1))
      : overallWeekRate(selectedChallenges, logs, weekKeys(todayKey()));
    // 달성률이 쌓였으면 하는 챌린지가 있다 → 고르기 대신 하러 가기 (#218 리뷰 3)
    const started = weekRate != null || selectedChallenges.length > 1;
    const goChallenges = () => nav(started ? "/challenges" : "/challenges/pick");
    // 같은 나이 그래프는 국건영 표가 있는 여성 40~59세만 (그 밖은 기존 값 막대·점 그림)
    const female = profile.sex === "FEMALE";
    const heroOk = hasLdl && female && ageAtExam != null && ageAtExam >= 40 && ageAtExam <= 59;
    // 입력 전 확률 예시는 A 분기(LDL-C만 없고 다른 제외 사유가 없는 사람)에게만, 출시 모드 아님(SR-040).
    // A 판정에 성별·나이·Q0(생리 영향 요인)·폐경 단계 판정·진단·복약·모름이 모두 들어 있다 (#170 시윤님 리뷰)
    const previewOk = PREDICTION_ENABLED && j?.branch === "A";
    const showCalc = !!j && j.branch === "B" && PREDICTION_ENABLED && !j.predictionDisabled && !j.failed && j.result?.probability != null;
    // 검사일부터 3년 카드 (2026-12-11, 3년은 #178 권고안): 연구 계산 대상(B)이고 예측 모델 학습 범위 안일 때만. 그래프는 이 카드로 옮기고 검사 결과 카드는 같은 나이 점 100개로
    const showFuture = showCalc && heroOk && canForecast(ageAtExam, j!.stage, c!.ldl!);
    // 지난 검사로 그려 본 예측 vs 이번 값 (2026-12-21): 지난 검사 중 가장 최근이면서 견줄 수 있는 것 하나.
    // 여성·건강정보 동의·폐경 단계 판정됨·콜레스테롤 약 복용 아님일 때만 (약을 쓰면 값이 약 때문에 달라져 견줄 수 없다, 모델 제외 조건).
    // 이번 값이 160 이상이라 3년 그래프가 안 나오는 사람에게도 보인다 (지난 값이 학습 범위 안이면).
    const pastCheck = hasLdl && female && PREDICTION_ENABLED && j?.stage && assessment.lipid_med !== "YES" && profile.birth_date
      ? (assessment.checkup_history ?? [])
          .map((h) => pastForecastCheck(h, h.exam_date ? ageOn(profile.birth_date!, fromKey(h.exam_date)) : null, c!, ageAtExam, j.stage))
          .find((r) => r != null) ?? null
      : null;
    // 3년 확률 카드 (unified-pct-v0.2-candidate). 화면의 위험 숫자는 이것 하나다 (#178 병행 규칙 1).
    // 숫자 밑 "연구용 참고값 · 진단 아님" 한 줄이 늘 함께 나오고, 나머지 MSG-018은 맨 밑 바로가기 → 설정 > AI 예측 안내 (2026-12-18, #246).
    const riskHero = (embedded: boolean) => (
      <ResultHero
        embedded={embedded}
        probability={j!.result!.probability!}
        unstable={j!.stage === "late" || j!.stage === "post"}
        details={<ResearchCalcCard embedded r={j!.result!} stage={j!.stage} examDate={j!.examDate} age={j!.age} onReport={() => nav("/report")} />}
      />
    );
    return (
      <>
        {/* 머리: 날짜 · 한 줄 제목 · 연속 주 · 요일 띠 (2026-12-11 참고 시안, 12-16 알약 빼고 제목 한 줄) */}
        <TodayHeader consent={assessment.consent_health_data} />
        {/* 2026-12-16 오늘 화면 정리: 가장 먼저 할 행동(오늘 챌린지)을 맨 위로. 맨 아래 버튼·추이 카드 버튼은 이것과 겹쳐 뺐다 */}
        <TodayPlan rate={weekRate} started={started} onGo={goChallenges} />
        {/* 2026-12-18: 검진 결과 수정·추가는 챌린지 카드 밑에 따로 한 줄 버튼으로 (검사 결과 카드 사이에 끼어 어색하다는 의견, 시윤님).
            1년에 한두 번 쓰는 버튼이라 꽉 찬 주황 버튼 대신, 주황 테두리·글자로 눈에 띄는 목록 줄 모양. 검사 결과가 없으면 "검사 결과를 넣어 보세요" 카드를 쓴다 */}
        {hasLdl && (
          <button type="button" className="card list-row edit-row" style={{ width: "100%", textAlign: "left" }} onClick={() => nav("/checkup")}>
            <div className="ico" aria-hidden="true">🩺</div>
            <div><div className="t">검진 결과 수정·추가</div><div className="d">결과지 사진·PDF 또는 직접 입력</div></div>
            <span className="edit-row-go" aria-hidden="true">›</span>
          </button>
        )}
        {/* 2026-12-10 사용자 의견: 내 검사 결과를 맨 위에 크게, 같은 나이 그래프를 이 카드 안에 */}
        {hasLdl && (
          <LdlResultCard
            ldl={c!.ldl!}
            examDate={examDate}
            ageAtExam={ageAtExam}
            female={profile.sex === "FEMALE"}
            tgOver400={c!.tg_status === "GE_400"}
            expired={expired}
            chart={heroOk && !showFuture ? <LdlTrajectory points={[{ age: ageAtExam!, ldl: c!.ldl! }]} /> : undefined}
            showWindow={profile.sex === "FEMALE" && (j?.branch === "B" || expired)}
            onReport={() => nav("/report")}
          />
        )}
        {showFuture && (
          <FutureCard
            age={ageAtExam!}
            stage={j!.stage}
            ldl={c!.ldl!}
          />
        )}
        {pastCheck && <ForecastCheckCard check={pastCheck} />}
        {/* AI 예측 (교육용): 3년 그래프 바로 아래, 접힌 카드 하나 (2026-12-16 사용자 요청, #218 리뷰 1). LDL 추이 카드 안에 넣던 것(#178 4절)도 여기로.
            B는 큰 숫자 카드, C·실패는 기존 조건 목록 */}
        {showCalc
          ? riskHero(false)
          : j && <ResearchSection j={j} onCheckup={() => nav("/checkup")} onReport={() => nav("/report")} onSettings={() => nav("/settings")} />}
        {/* 검사 결과 없음: 검진 넣기 카드는 늘 펼치고, A 분기 예시는 접어서 그 아래에 (#218 리뷰 2, 실제 결과보다 크게 보이지 않게) */}
        {assessment.consent_health_data && !hasLdl && (
          <div className="card">
            <h2>검사 결과를 넣어 보세요</h2>
            <CheckupSteps />
            <p className="sub" style={{ margin: "0 0 10px" }}>검사 결과가 없어도 챌린지와 기록은 바로 쓸 수 있어요.</p>
            <button className="primary" style={{ width: "100%" }} onClick={() => nav("/checkup")}>검진 결과 넣기</button>
          </div>
        )}
        {assessment.consent_health_data && !hasLdl && previewOk && <ResultPreview onCheckup={() => nav("/checkup")} />}
        {guidance.length > 0 && <GuidanceCard items={guidance} />}
        <EmergencyInfoCard />
        {/* 맨 밑: 숫자·그래프·비교 기준 설명 바로가기 (#246 리뷰, 카드 안 링크 대신 한곳에 모음). 카드 없이 작은 글자, 보이는 카드에 맞는 것만 */}
        <NoticeLinks
          ai={showCalc || showFuture || (assessment.consent_health_data && !hasLdl && previewOk)}
          basis={hasLdl}
          footer
        />
      </>
    );
  }

  return (
    <>
      <h1>평가를 마쳤어요</h1>
      {assessment.consent_health_data && <WeekStreak compact />}
      {j && <ResultCard j={j} onCheckup={() => nav("/checkup")} onReport={() => nav("/report")} />}
      <GuidanceCard items={buildGuidance(assessment, profile.sex)} />
      <EmergencyInfoCard />
      {assessment.consent_health_data && c?.ldl != null && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 style={{ margin: 0 }}>내가 입력한 검사 결과</h2>
            {c.exam_date && <span className="chip">{c.exam_date}</span>}
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 10 }}>
            <span className="sub" style={{ margin: 0 }}>LDL 콜레스테롤</span>
            <span><span className="big-num" style={{ fontSize: "calc(28px * var(--ui-scale))" }}>{c.ldl}</span><span className="sub"> mg/dL</span></span>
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

// 오늘 할 일 (2026-12-16): 이번 주 달성률 링 + 챌린지 버튼 하나. 가장 먼저 할 행동을 맨 위에 둔다.
// "실패"·점수 표현은 쓰지 않는다(설계서 6.3). 미집계는 0%로 그리지 않고 빈 링 + "—" (REQ-DASH-005).
function TodayPlan({ rate, started, onGo }: { rate: number | null; started: boolean; onGo: () => void }) {
  const R = 26, C = 2 * Math.PI * R;
  const pct = rate == null ? null : Math.round(rate * 100);
  return (
    <div className="card" style={{ display: "flex", alignItems: "center", gap: 14 }}>
      <svg width="64" height="64" viewBox="0 0 64 64" role="img" aria-label={pct == null ? "이번 주 기록 없음" : `이번 주 달성률 ${pct}%`} style={{ flex: "none" }}>
        <circle cx="32" cy="32" r={R} fill="none" stroke="var(--accent-soft)" strokeWidth="8" />
        {pct != null && <circle cx="32" cy="32" r={R} fill="none" stroke="var(--accent)" strokeWidth="8" strokeLinecap="round"
          strokeDasharray={`${C * rate!} ${C}`} transform="rotate(-90 32 32)" />}
        <text x="32" y="37" textAnchor="middle" style={{ fontSize: "var(--fs-md)" }} fontWeight="700" fill="var(--ink)">{pct == null ? "—" : `${pct}%`}</text>
      </svg>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div className="sub" style={{ margin: "0 0 6px" }}>이번 주 달성률</div>
        <button className="primary" style={{ width: "100%", fontSize: "var(--fs-base)" }} onClick={onGo}>
          {started ? "오늘의 챌린지 하러 가기" : "맞춤 챌린지 보기"}
        </button>
      </div>
    </div>
  );
}

// 사용자가 답·검사 결과를 바꿔서 풀 수 있는 계산 제외 사유. 나머지(나이·진단·복약·LDL 160·TG 400 등)는 경고처럼 보이지 않게 회색 힌트 (#218 리뷰)
const FIXABLE_REASONS: readonly string[] = ["LDL_MISSING", "LDL_EXPIRED", "TG_UNKNOWN", "DX_OR_MED_UNKNOWN", "STAGE_UNKNOWN"];

// 연구 계산 영역 (new 배치): B는 접힌 카드, C는 "이번엔 보여 드리지 않아요" 한 줄 + 사유, A는 숨김(검사 넣기 카드가 대신).
const NEW_REASON_TEXT: Partial<Record<string, string>> = {
  AGE_OUT_OF_RANGE: "이 계산은 만 42~56세 여성 자료로만 만들어서 이번엔 보여 드리지 않아요.",
  SEX_NOT_FEMALE: "이 계산은 여성 자료로만 만들어서 이번엔 보여 드리지 않아요.",
};

function ResearchSection({ j, onCheckup, onReport, onSettings }: { j: UserJudgment; onCheckup: () => void; onReport: () => void; onSettings: () => void }) {
  // 처리 실패를 분기보다 먼저 본다: 서버 FAILED는 branch가 없어 C로 읽힐 수 있다 (REQ-PRED-012, #138 리뷰)
  if (j.failed) {
    return <div className="card"><div className="notice warn"><span>!</span><span>{j.serverNotices?.[0] ?? "교육용 연구 계산을 지금은 하지 못했어요. 입력한 정보와 다른 기능은 그대로예요."}</span></div></div>;
  }
  if (j.branch === "A") return null;
  if (j.branch === "B") {
    if (!PREDICTION_ENABLED || j.predictionDisabled) return null;
    if (!j.result || j.result.probability == null) {
      return <div className="card"><div className="notice warn"><span>!</span><span>{j.serverNotices?.[0] ?? "교육용 연구 계산을 지금은 하지 못했어요. 입력한 정보와 다른 기능은 그대로예요."}</span></div></div>;
    }
    return <ResearchCalcCard r={j.result} stage={j.stage} examDate={j.examDate} age={j.age} onReport={onReport} />;
  }
  const fixable = j.reasons.filter((r) => FIXABLE_REASONS.includes(r)).length;
  return (
    <details className="card fold">
      <summary className="fold-sum"><h2 style={{ margin: 0 }}>AI 예측 (교육용)</h2>{fixable > 0 ? <span className="fold-hint warn">확인 필요 {fixable}</span> : <span className="fold-hint muted">이번엔 계산 안 해요</span>}</summary>
      {/* 2026-12-10: 사유 글머리표 → 계산 조건 목록. 사유 문구는 그대로, 바꿀 수 있는 답은 바로 고치러 가기 */}
      <p className="sub" style={{ margin: "0 0 6px" }}>아래 조건이 모두 맞을 때만 계산해요.</p>
      <CalcChecklist
        reasons={j.reasons}
        // 서버가 expired를 false로 보내도 날짜로 직접 본다 — ldlExpired 하나로 통일 (#166·#177 리뷰)
        ldl={!j.examDate ? "missing" : ldlExpired(j.expired, j.examDate) ? "expired" : "valid"}
        ageBasis={j.ageBasis}
        text={(code) => { const i = j.reasons.indexOf(code as never); if (code === "AGE_OUT_OF_RANGE") return j.ageBasis === "current" ? "지금 나이가 만 42~56세 밖이라 계산하지 않아요. 유효한 검사가 없어 지금 나이로 봤어요." : "검사 당시 나이가 만 42~56세 밖이라 계산하지 않아요. 이 계산은 만 42~56세 여성 자료로만 만들었어요."; return NEW_REASON_TEXT[code] ?? j.reasonTexts?.[i] ?? REASON_TEXT[code as keyof typeof REASON_TEXT] ?? code; }}
        action={(code) =>
          code === "NO_CHECKUP" || code === "OLD_CHECKUP" || code === "LDL_EXPIRED"
            ? code !== "OLD_CHECKUP" && <button className="link" style={{ padding: 0, justifySelf: "start", color: "var(--accent)" }} onClick={onCheckup}>검진 결과 넣기 ›</button>
          : code === "TG_UNKNOWN" ? <button className="link" style={{ padding: 0, justifySelf: "start", color: "var(--accent)" }} onClick={onCheckup}>중성지방 상태 고치기 ›</button>
          : code === "DX_OR_MED_UNKNOWN" ? <button className="link" style={{ padding: 0, justifySelf: "start", color: "var(--accent)" }} onClick={onSettings}>설정에서 답 바꾸기 ›</button>
          : null}
      />
      <p className="sub" style={{ margin: "10px 0 0" }}>검사 결과 기록, 챌린지, 건강 기록은 모두 그대로 쓸 수 있어요.</p>
    </details>
  );
}

function ResultCard({ j, onCheckup, onReport }: { j: UserJudgment; onCheckup: () => void; onReport: () => void }) {
  // 남성은 폐경 단계를 묻지 않아 단계 줄을 숨긴다 (계산 제외 사유 문구는 그대로 보여 준다)
  const stageLine = j.reasons.includes("SEX_NOT_FEMALE") ? null : (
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
