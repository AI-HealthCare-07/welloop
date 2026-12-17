// 데모 시안의 가입·초기 평가 단계. 문항은 요구사항 3장 입력 사전(IN-0xx)과 맞춘다.
// - 성별·생년월일은 직접 고르고 넣어야 넘어간다. 만 19세 미만은 가입할 수 없다 (REQ-AUTH-001, IN-007·021).
// - Q0 해당·모름이면 Q1·Q2를 묻지 않고 판정 불가(C)로 둔다. Q2는 Q1=3개월 미만일 때만 묻는다 (§3.2, REQ-ASMT-002·005).
// - 키·체중(IN-041·042), 의료진 식이 제한(IN-049)은 필수다 (REQ-ASMT-001·003).
// - 검사 결과는 §3.6 검증과 확인 화면을 거친 뒤에만 저장한다 (REQ-ASMT-004·009).
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ConfounderExamples } from "../components/confounderExamples";
import { Choices, PasswordInput, Pills, Progress, Segmented, TopBar } from "../components/ui";
import { CheckupConfirm, CheckupFields, CheckupGuide, CheckupLead, DirectMethodCard, NoSheetLink, DraftChecks, toDraft, useCheckupUpload, validateDraft, type CheckupDraft } from "./Checkup";
import { SheetHint } from "../components/guideSlides";
import { ageOn, isValidBirth } from "../logic/dates";
import { DateDigitsInput } from "../components/dateDigitsInput";
import { checkBody, checkRange, parseNum, summarize, withHistory } from "../logic/judgeInput";
import { useApp } from "../state/AppState";
import type { Assessment, Sex } from "../types";
import { ApiError } from "../api/client";
import { ApiNotice, useAsync } from "../components/apiNotice";

const yn = [
  { value: "YES" as const, label: "예" },
  { value: "NO" as const, label: "아니오" },
  { value: "UNKNOWN" as const, label: "모름" },
];
// 초기 문진 간소화(TBD-012, #104, 챌린지 설계서 v0.3 4.2): 홍조·야간발한·불편도, 운동 습관, 금연 의향은 여기서 묻지 않는다.
const STEPS = 8;

export default function Onboarding() {
  const nav = useNavigate();
  const { profile, setProfile, assessment: a, update, setAssessment, finishOnboarding, onboarded, auth, login, live, sv } = useApp();
  const req = useAsync();
  // CONFIRM_REQUIRED(오타 재확인 구간)이면 사용자가 확인한 뒤 confirm 플래그를 켜고 같은 요청을 다시 보낸다
  const [retry, setRetry] = useState<(() => void) | null>(null);
  const [step, setStep] = useState(0);
  // 처음 가입이면 성별·생년월일을 미리 채우지 않는다 (직접 선택)
  const [sex, setSex] = useState<Sex | "">(onboarded ? profile.sex : "");
  const [birth, setBirth] = useState(onboarded ? profile.birth_date : "");
  // 이메일 가입(IN-001·002). 로그인·소셜 가입으로 들어왔으면 묻지 않는다. 백엔드 연결 전 가짜 가입.
  const needAccount = !auth.email;
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  // 와이어프레임 02: 동의 2개를 따로 받는다 (IN-003 일반 개인정보 필수, IN-004 건강정보 선택).
  // REQ-AUTH-003: 건강정보 동의 없이도 가입할 수 있고, 나중에 설정에서 동의할 수 있다.
  const [agreePrivacy, setAgreePrivacy] = useState(false);
  const [agreeHealth, setAgreeHealth] = useState(false); // 미리 체크해 두지 않는다
  const [height, setHeight] = useState(a.height_cm != null ? String(a.height_cm) : "");
  const [weight, setWeight] = useState(a.weight_kg != null ? String(a.weight_kg) : "");
  const [bodyAck, setBodyAck] = useState(false);
  const [bodyTried, setBodyTried] = useState(false);
  const [hasCheckup, setHasCheckup] = useState(a.checkup != null);
  const [draft, setDraftRaw] = useState<CheckupDraft>(toDraft(a.checkup));
  const [ckAck, setCkAck] = useState(false);
  const [ckTried, setCkTried] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [guideOpen, setGuideOpen] = useState(false); // 2026-12-17: 결과지가 없거나 모르는 경우 → 조회 방법을 따로 보는 화면
  const setDraft = (d: CheckupDraft) => { setDraftRaw(d); setCkAck(false); };
  // 2026-12-17: 검진 결과 넣기 화면과 같은 방법 카드(PDF·사진·직접 적기). 이미 넣은 값이 있으면 입력 칸부터
  const [ckMode, setCkMode] = useState<"pick" | "form">(a.checkup ? "form" : "pick");
  const [ckNote, setCkNote] = useState<string | null>(null);
  const [ckSource, setCkSource] = useState<"DIRECT" | "OCR_CONFIRMED">("DIRECT");
  const up = useCheckupUpload(
    (r) => { setDraft(r.draft); setCkNote(r.note); setCkSource(r.source); setCkTried(false); setCkMode("form"); window.scrollTo(0, 0); },
    () => { setCkSource("DIRECT"); setCkMode("form"); },
  );

  // 연도 5자리·미래 날짜 등 잘못된 값이면 "확인해 주세요" 하나만 보여 주고, 나이 판정은 올바른 값일 때만
  // 8자리를 다 넣었는데 달력에 없는 날짜·미래·1900년 전이면 확인 안내 (쓰는 중에는 안 띄움)
  const invalidBirth = birth.length === 10 && !isValidBirth(birth);
  const age = isValidBirth(birth) ? ageOn(birth) : null;
  const tooYoung = age != null && age < 19; // 만 19세 미만 가입 불가 (REQ-AUTH-001)
  const accountOk = !needAccount || (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) && pw.length >= 8);
  const step0Ok = accountOk && sex !== "" && isValidBirth(birth) && !tooYoung;

  const h = parseNum(height), w = parseNum(weight);
  const body = summarize([checkRange("height", h), checkRange("weight", w), checkBody(h, w)]);
  const ck = validateDraft(draft, a.checkup?.exam_date ?? null, h);
  const skipQ = a.menstrual_confounder !== "NONE"; // Q0 해당·모름 → Q1·Q2 생략
  // 문진 답은 미리 골라 두지 않는다: 읽지 않고 '다음'만 눌러 기본값(특히 운동 제한 "없어요")이 그대로 저장되지 않게 (2026-12-14 시연 흐름 점검).
  // 고른 문항만 화면에 선택으로 보이고, 이번 단계 문항을 다 골라야 '다음'이 켜진다. 저장 값·서버 전송 형식은 그대로다.
  type QKey = "menstrual_confounder" | "last_period" | "cycle_change" | "high_ldl_dx" | "lipid_med" | "smoking" | "exercise_restriction";
  const [answered, setAnswered] = useState<ReadonlySet<QKey>>(() => new Set());
  const pick = <K extends QKey>(k: K, v: Assessment[K]) => { setAnswered((s) => new Set(s).add(k)); update(k, v); };
  const shown = <T extends string>(k: QKey, v: T): T => (answered.has(k) ? v : ("" as T));
  // 남성은 Q0~Q2를 묻지 않고 '해당 없음·월경 경험 없음'으로 채운다 (예측은 서버가 MALE로 제외)
  const isMale = sex === "MALE";
  const afterConsent = () => {
    if (isMale) { update("menstrual_confounder", "NONE"); update("last_period", "NONE_OR_UNKNOWN"); update("cycle_change", "UNKNOWN"); }
    setStep(isMale ? 4 : 2);
  };

  const finish = (to = "/today") => { finishOnboarding(); nav(to); };
  /**
   * 서버 모드: 초기 평가(POST /questionnaires)를 보내고, 검사 결과가 있으면 이어서 저장(POST/PATCH /checkups)한 뒤 이동한다.
   * 키·체중·검사값의 '맞아요' 확인은 confirm_extreme_value로 보낸다.
   */
  const submitLive = (to: string, checkup: typeof ck.value | null, confirmBody: boolean, confirmCk: boolean) => {
    setRetry(null);
    req.run(async () => {
      try {
        await sv.submitAssessment({ ...a, height_cm: h, weight_kg: w }, confirmBody);
      } catch (e) {
        if (e instanceof ApiError && e.needsConfirm) setRetry(() => () => submitLive(to, checkup, true, confirmCk));
        throw e;
      }
      if (checkup) {
        try {
          await sv.saveCheckup(checkup, confirmCk, ckSource);
        } catch (e) {
          if (e instanceof ApiError && e.needsConfirm) setRetry(() => () => req.run(async () => { await sv.saveCheckup(checkup, true, ckSource); finish(to); }));
          throw e;
        }
      }
      finish(to);
    });
  };
  const next = () => {
    switch (step) {
      case 0:
        if (!step0Ok) return;
        if (live) {
          if (needAccount) req.run(async () => { await sv.signUp(email, pw, { sex: sex as Sex, birth_date: birth }); setStep(1); }); // POST /auth/signup → /auth/login
          // 이미 계정이 있으면(초기 평가 다시 하기) 바꾼 성별·생년월일을 서버에 저장한다. 안 하면 hydrate가 예전 값으로 되돌린다
          else if (sex !== profile.sex || birth !== profile.birth_date) req.run(async () => { await sv.updateProfile({ sex: sex as Sex, birth_date: birth }); setStep(1); });
          else setStep(1);
          return;
        }
        if (needAccount) login(email, "EMAIL");
        setProfile({ sex: sex as Sex, birth_date: birth });
        return setStep(1);
      case 1:
        // 건강정보에 동의하지 않으면 초기 평가(건강정보 수집)를 건너뛰고 바로 시작한다
        if (live) { req.run(async () => { await sv.saveConsents(agreePrivacy, agreeHealth); if (agreeHealth) afterConsent(); else finish(); }); return; } // POST /consents
        update("consent_health_data", agreeHealth);
        return agreeHealth ? afterConsent() : finish();
      case 2:
        return setStep(skipQ ? 4 : 3);
      case 5:
        setBodyTried(true);
        if (h == null || w == null || body.reject.length || (body.confirm.length && !bodyAck)) return;
        setAssessment({ ...a, height_cm: h, weight_kg: w });
        return setStep(6);
      case 7:
        if (!hasCheckup) {
          if (live) return submitLive("/today", null, bodyAck, false);
          update("checkup", null); return finish();
        }
        setCkTried(true);
        if (ck.reject.length || (ck.confirm.length && !ckAck)) return;
        return setReviewing(true);
      default:
        return setStep(step + 1);
    }
  };
  const prev = () => {
    if (reviewing) return setReviewing(false);
    if (guideOpen) return setGuideOpen(false); // 조회 안내를 연 채 "이전"이면 안내만 닫는다 (#229 리뷰)
    if (up.stage !== "idle") return up.reset(); // 동의·PDF 비밀번호 화면이면 방법 고르기로
    setStep(step === 4 && isMale ? 1 : step === 4 && skipQ ? 2 : Math.max(0, step - 1));
  };
  const saveCheckup = () => {
    if (live) return submitLive("/today", ck.value, bodyAck, ckAck);
    setAssessment({ ...a, checkup: ck.value, checkup_history: withHistory(a.checkup, a.checkup_history, ck.value) });
    finish();
  };

  let body0: JSX.Element;
  let primary = "다음";
  let disabled = false;
  switch (step) {
    case 0:
      primary = "시작하기";
      disabled = !step0Ok;
      body0 = (
        <>
          <div className="board"><h1>폐경 전후 건강,<br />작은 습관부터 함께해요</h1></div>
          <div className="notice">
            <span>ⓘ</span>
            <span>WELLOOP은 치료가 아닌 생활습관 관리를 돕는 서비스예요. 의료적 진단이나 치료를 대신하지 않아요. 질환이 있으시면 의사와 상담 후 이용해 주세요.</span>
          </div>
          {needAccount && (
            <div className="card">
              <h2>계정 만들기</h2>
              <label className="field">이메일<input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              <label className="field" style={{ marginTop: 10 }}>비밀번호 (8자 이상)
                <PasswordInput autoComplete="new-password" value={pw} onChange={setPw} />
              </label>
              <p className="sub" style={{ margin: "8px 0 0" }}>{live ? "대문자·소문자·숫자·특수문자를 하나씩 넣어 주세요." : "지금은 프로토타입이라 실제 계정은 만들어지지 않아요."}</p>
            </div>
          )}
          <div className="card">
            <h2>성별 (필수)</h2>
            <Segmented<Sex | "">
              options={[{ value: "FEMALE", label: "여성" }, { value: "MALE", label: "남성" }]}
              value={sex}
              onChange={setSex}
            />
            <label className="field" style={{ marginTop: 12 }}>
              생년월일 (필수)
              <DateDigitsInput value={birth} onChange={setBirth} />
              <span className="sub" style={{ display: "block", fontSize: "var(--fs-xs)", marginTop: 4 }}>숫자 8자리만 넣으면 돼요 (예: 19750315)</span>
            </label>
            {tooYoung && <div className="notice warn" style={{ marginTop: 10 }}>만 19세 이상만 가입할 수 있어요.</div>}
            {invalidBirth && <div className="notice warn" style={{ marginTop: 10 }}>생년월일을 확인해 주세요. 달력에 있는 날짜를 연도 4자리·월 2자리·일 2자리로 넣어요 (예: 1975-03-15).</div>}
            {!step0Ok && !tooYoung && !invalidBirth && <p className="sub" style={{ margin: "10px 0 0" }}>{needAccount ? "이메일·비밀번호, " : ""}성별, 생년월일을 넣어야 시작할 수 있어요.</p>}
          </div>
        </>
      );
      break;
    case 1:
      primary = agreeHealth ? "동의하고 계속" : "건강정보 없이 시작하기";
      disabled = !agreePrivacy;
      body0 = (
        <>
          <h1>개인정보·건강정보 동의</h1>
          <div className="card">
            {/* 전체 동의: 두 항목을 한 번에 켜고 끈다. 항목별 동의는 그대로 따로 보이고 따로 고를 수 있다(미리 체크하지 않음). */}
            <label className="toggle-row consent-all">
              <span><b>전체 동의하기</b><br /><span className="sub">아래 동의 2개에 한 번에 동의해요.</span></span>
              <input type="checkbox" checked={agreePrivacy && agreeHealth} onChange={(e) => { setAgreePrivacy(e.target.checked); setAgreeHealth(e.target.checked); }} />
            </label>
            <label className="toggle-row">
              <span><b>[필수]</b> 개인정보 수집·이용 동의<br /><span className="sub">이메일·생년월일·성별. 계정을 만들고 로그인하는 데 써요.</span></span>
              <input type="checkbox" checked={agreePrivacy} onChange={(e) => setAgreePrivacy(e.target.checked)} />
            </label>
            <label className="toggle-row">
              <span><b>[선택]</b> 건강정보(민감정보) 수집·이용 동의<br /><span className="sub">폐경 단계·키·체중·검사 결과·혈압·실천 기록. 챌린지 추천과 기록 관리에만 써요.</span></span>
              <input type="checkbox" checked={agreeHealth} onChange={(e) => setAgreeHealth(e.target.checked)} />
            </label>
          </div>
          {agreePrivacy && !agreeHealth && (
            <p className="sub" style={{ margin: "0 0 8px" }}>건강정보에 동의하지 않아도 가입할 수 있어요. 이 경우 초기 평가를 건너뛰고, 나중에 설정에서 동의하면 그때 초기 평가를 해요.</p>
          )}
          <div className="notice">
            <span>🛡</span>
            <span>건강정보는 보험 가입 심사나 보험료 산정에 쓰지 않아요. 건강정보에 동의하지 않으면 초기 평가·건강 기록·맞춤 챌린지 추천·내 건강을 쓸 수 없고, 설정에서 언제든 동의하거나 철회할 수 있어요.</span>
          </div>
        </>
      );
      break;
    case 2:
      disabled = !answered.has("menstrual_confounder");
      body0 = (
        <div className="card">
          <h2>월경 주기에 영향을 줄 수 있는 다음 상황 중 하나라도 해당하나요?</h2>
          {/* 예시를 접지 않고 그림 타일로 바로 보여 준다 (2026-12-10 인터페이스 개선). 자세한 사유는 묻지 않는다. */}
          <ConfounderExamples />
          <div style={{ height: 8 }} />
          <Choices
            options={[{ value: "NONE", label: "해당 없음" }, { value: "YES", label: "해당 있음" }, { value: "UNKNOWN", label: "잘 모르겠어요" }]}
            value={shown("menstrual_confounder", a.menstrual_confounder)}
            onChange={(v) => pick("menstrual_confounder", v)}
          />
          {skipQ && answered.has("menstrual_confounder") && <p className="sub" style={{ margin: "10px 0 0" }}>이 경우 월경으로 폐경 단계를 알 수 없어 다음 두 질문은 건너뛰어요.</p>}
        </div>
      );
      break;
    case 3:
      disabled = !answered.has("last_period") || (a.last_period === "LT_3M" && !answered.has("cycle_change"));
      body0 = (
        <>
          <div className="card">
            <h2>마지막 월경 시작일로부터 얼마나 지났나요?</h2>
            <Choices
              options={[
                { value: "LT_3M", label: "3개월 미만" },
                { value: "3_12M", label: "3개월 이상~12개월 미만" },
                { value: "GE_12M", label: "12개월 이상" },
                { value: "NONE_OR_UNKNOWN", label: "월경 경험 없음 · 기억나지 않음" },
              ]}
              value={shown("last_period", a.last_period)}
              onChange={(v) => pick("last_period", v)}
            />
          </div>
          {answered.has("last_period") && a.last_period === "LT_3M" && (
            <div className="card">
              <h2>최근 12개월 동안 평소와 비교해 월경 주기의 규칙성이나 간격이 달라졌나요?</h2>
              <Choices
                options={[
                  { value: "NO_CHANGE", label: "변화 없음" },
                  { value: "CHANGED", label: "변화 있음 (길어짐 · 짧아짐 · 불규칙 · 더 규칙적)" },
                  { value: "UNKNOWN", label: "잘 모르겠어요" },
                ]}
                value={shown("cycle_change", a.cycle_change)}
                onChange={(v) => pick("cycle_change", v)}
              />
            </div>
          )}
        </>
      );
      break;
    case 4:
      disabled = !answered.has("high_ldl_dx") || !answered.has("lipid_med");
      body0 = (
        <>
          <div className="card">
            <h2>고LDL콜레스테롤혈증 진단을 받았나요?</h2>
            <Segmented options={yn} value={shown("high_ldl_dx", a.high_ldl_dx)} onChange={(v) => pick("high_ldl_dx", v)} />
          </div>
          <div className="card">
            <h2>콜레스테롤 약을 지금 먹고 있나요?</h2>
            <Segmented options={yn} value={shown("lipid_med", a.lipid_med)} onChange={(v) => pick("lipid_med", v)} />
          </div>
        </>
      );
      break;
    case 5:
      disabled = !height.trim() || !weight.trim();
      body0 = (
        <div className="card">
          <h2>키와 체중을 알려 주세요 (필수)</h2>
          <div className="grid2">
            <label className="field">키 (cm)<input inputMode="decimal" value={height} onChange={(e) => { setHeight(e.target.value); setBodyAck(false); }} /></label>
            <label className="field">체중 (kg)<input inputMode="decimal" value={weight} onChange={(e) => { setWeight(e.target.value); setBodyAck(false); }} /></label>
          </div>
          <p className="sub" style={{ margin: "8px 0 0" }}>소수 첫째 자리까지 넣을 수 있어요. 운동·식단 안내의 안전 기준을 정하는 데 써요.</p>
          {bodyTried && <DraftChecks reject={body.reject} confirm={body.confirm} ack={bodyAck} onAck={setBodyAck} />}
        </div>
      );
      break;
    case 6:
      disabled = a.diet_restriction == null || !answered.has("smoking") || !answered.has("exercise_restriction");
      body0 = (
        <>
          <div className="card">
            <h2>담배를 피우시나요?</h2>
            <Segmented
              options={[{ value: "Y", label: "피워요" }, { value: "N", label: "안 피워요" }]}
              value={shown("smoking", a.smoking ? "Y" : "N")}
              onChange={(v) => { pick("smoking", v === "Y"); update("quit_intent", null); }}
            />
            {answered.has("smoking") && a.smoking && <p className="sub" style={{ margin: "10px 0 0" }}>금연 챌린지를 시작할 때 금연 생각을 한 번 여쭤볼게요.</p>}
          </div>
          <div className="card">
            <h2>의료진이 운동을 제한했나요?</h2>
            <Pills
              options={[{ value: "NONE", label: "없어요" }, { value: "WALK_ONLY", label: "가벼운 걷기만" }, { value: "SEATED_ONLY", label: "앉아서만" }, { value: "PROHIBITED", label: "운동 금지" }, { value: "UNKNOWN", label: "모르겠어요" }]}
              value={shown("exercise_restriction", a.exercise_restriction)}
              onChange={(v) => pick("exercise_restriction", v)}
            />
          </div>
          <div className="card">
            <h2>의료진이 식사를 제한했나요?</h2>
            <Segmented<"YES" | "NO" | "UNKNOWN" | "">
              options={[{ value: "YES", label: "있어요" }, { value: "NO", label: "없어요" }, { value: "UNKNOWN", label: "모르겠어요" }]}
              value={a.diet_restriction ?? ""}
              onChange={(v) => update("diet_restriction", v === "" ? null : v)}
            />
          </div>
        </>
      );
      break;
    default:
      // 방법을 고르는 중(동의·비밀번호 화면 포함)에는 주 버튼을 숨긴다. 직접 적기·인식 뒤 입력 칸에서만 "입력한 값 확인하기"
      primary = reviewing || guideOpen || up.stage !== "idle" || (hasCheckup && ckMode === "pick") ? "" : hasCheckup ? "입력한 값 확인하기" : "완료";
      body0 = reviewing ? (
        <CheckupConfirm value={ck.value} onSave={saveCheckup} onEdit={() => setReviewing(false)} />
      ) : up.panel ? (
        <div className="ck-big">{up.panel}</div>
      ) : guideOpen ? (
        <div className="ck-big">
          <button type="button" className="ck-back" onClick={() => setGuideOpen(false)}>‹ 검진 결과 넣기로 돌아가기</button>
          <CheckupGuide />
        </div>
      ) : (
        <>
          <div className="card">
            <h2>콜레스테롤 검사 결과가 있나요?</h2>
            <Segmented
              options={[{ value: "Y", label: "있어요" }, { value: "N", label: "없어요" }]}
              value={hasCheckup ? "Y" : "N"}
              onChange={(v) => setHasCheckup(v === "Y")}
            />
            <p className="sub" style={{ margin: "8px 0 0" }}>없어도 평가를 마칠 수 있어요.</p>
          </div>
          {/* 2026-12-17: 검진 결과 넣기 화면과 같은 큰 글씨(ck-big)로 */}
          <div className="ck-big">
          {!(hasCheckup && ckMode === "form") && <NoSheetLink onClick={() => { setGuideOpen(true); window.scrollTo(0, 0); }} />}
          {hasCheckup && ckMode === "pick" && (
            <div className="ck-methods">
              {up.cards}
              <DirectMethodCard onClick={() => { setCkSource("DIRECT"); setCkMode("form"); }} />
            </div>
          )}
          {hasCheckup && ckMode === "form" && (
            <>
            <button type="button" className="ck-back" onClick={() => { setCkNote(null); setCkTried(false); setCkSource("DIRECT"); setCkMode("pick"); }}>‹ 다른 방법 고르기</button>
            <div className="card">
              {ckNote && <div className="notice" style={{ marginBottom: 10 }}><span>ⓘ</span><span>{ckNote}</span></div>}
              <CheckupLead />
              <SheetHint />
              <CheckupFields draft={draft} setDraft={setDraft} />
              {ckTried && <DraftChecks reject={ck.reject} confirm={ck.confirm} ack={ckAck} onAck={setCkAck} />}
            </div>
            </>
          )}
          </div>
        </>
      );
  }

  return (
    <div className="phone">
      <TopBar right={<button className="icon-btn" onClick={() => nav("/demo")} aria-label="교육용 시연">▷</button>} />
      <Progress total={STEPS} current={step} />
      <div className="content">
        {body0}
        <ApiNotice error={req.error} onConfirm={retry ?? undefined} />
      </div>
      <div className="footer">
        {primary && (
          <button className="primary" disabled={disabled || req.busy} onClick={next}>
            {primary}
          </button>
        )}
        {step === 0 ? (
          <div className="links">
            <button className="link" onClick={() => nav("/")}>이미 계정이 있어요 · 로그인 ›</button>
          </div>
        ) : step === 1 ? null : ( // 건강정보 미동의 시작은 위 주 버튼("건강정보 없이 시작하기")으로 합쳤다
          <>
            {!reviewing && <button className="link" onClick={() => finish()}>평가 건너뛰기 ›</button>}
            <button className="link" onClick={prev}>이전</button>
          </>
        )}
      </div>
    </div>
  );
}
