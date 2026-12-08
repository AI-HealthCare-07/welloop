// 데모 시안의 가입·초기 평가 8단계. 문항은 요구사항 3장 입력 사전(IN-0xx)과 맞춘다.
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Choices, Pills, Progress, Segmented, TopBar } from "../components/ui";
import { useApp } from "../state/AppState";
import type { Freq, TgStatus } from "../types";

const yn = [
  { value: "YES" as const, label: "예" },
  { value: "NO" as const, label: "아니오" },
  { value: "UNKNOWN" as const, label: "모름" },
];
const freq: { value: Freq; label: string }[] = [
  { value: "NONE", label: "없음" },
  { value: "1_5", label: "1~5일" },
  { value: "6_8", label: "6~8일" },
  { value: "9_13", label: "9~13일" },
  { value: "DAILY", label: "매일" },
];
const STEPS = 8;

function ageOn(birth: string, today = new Date()): number {
  const b = new Date(birth);
  let age = today.getFullYear() - b.getFullYear();
  const m = today.getMonth() - b.getMonth();
  if (m < 0 || (m === 0 && today.getDate() < b.getDate())) age--;
  return age;
}

export default function Onboarding() {
  const nav = useNavigate();
  const { profile, setProfile, assessment: a, update, finishOnboarding } = useApp();
  const [step, setStep] = useState(0);
  const [showExample, setShowExample] = useState(false);
  // 와이어프레임 02: 필수 동의 2개를 따로 받는다 (IN-003 일반 개인정보, IN-004 건강정보)
  const [agreePrivacy, setAgreePrivacy] = useState(false);
  const [agreeHealth, setAgreeHealth] = useState(false); // 미리 체크해 두지 않는다

  const finish = (to = "/today") => { finishOnboarding(); nav(to); };
  const next = () => (step < STEPS - 1 ? setStep(step + 1) : finish());
  const prev = () => setStep(Math.max(0, step - 1));
  const tooYoung = profile.birth_date !== "" && ageOn(profile.birth_date) < 19; // 만 19세 미만 가입 불가 (REQ-AUTH-001)
  const checkup = a.checkup;

  let body: JSX.Element;
  let primary = "다음";
  switch (step) {
    case 0:
      primary = "시작하기";
      body = (
        <>
          <div className="board"><h1>폐경 전후 건강,<br />작은 습관부터 함께해요</h1></div>
          <div className="notice">
            <span>ⓘ</span>
            <span>WELLOOP은 치료가 아닌 생활습관 관리를 돕는 서비스예요. 의료적 진단이나 치료를 대신하지 않아요. 질환이 있으시면 의사와 상담 후 이용해 주세요.</span>
          </div>
          <div className="card">
            <h2>성별</h2>
            <Segmented
              options={[{ value: "FEMALE", label: "여성" }, { value: "MALE", label: "남성" }]}
              value={profile.sex}
              onChange={(sex) => setProfile({ ...profile, sex })}
            />
            <label className="field" style={{ marginTop: 12 }}>
              생년월일
              <input type="date" value={profile.birth_date} onChange={(e) => setProfile({ ...profile, birth_date: e.target.value })} />
            </label>
            {tooYoung && <div className="notice warn" style={{ marginTop: 10 }}>만 19세 이상만 가입할 수 있어요.</div>}
          </div>
        </>
      );
      break;
    case 1:
      primary = "동의하고 계속";
      body = (
        <>
          <h1>개인정보·건강정보 동의</h1>
          <div className="card">
            <label className="toggle-row">
              <span><b>[필수]</b> 개인정보 수집·이용 동의<br /><span className="sub">이메일·생년월일·성별. 계정을 만들고 로그인하는 데 써요.</span></span>
              <input type="checkbox" checked={agreePrivacy} onChange={(e) => setAgreePrivacy(e.target.checked)} />
            </label>
            <label className="toggle-row">
              <span><b>[필수]</b> 건강정보(민감정보) 수집·이용 동의<br /><span className="sub">폐경 단계·검사 결과·혈압·실천 기록. 챌린지 추천과 기록 관리에만 써요.</span></span>
              <input type="checkbox" checked={agreeHealth} onChange={(e) => setAgreeHealth(e.target.checked)} />
            </label>
          </div>
          <div className="notice">
            <span>🛡</span>
            <span>건강정보는 보험 가입 심사나 보험료 산정에 쓰지 않아요. 건강정보에 동의하지 않으면 초기 평가·건강 기록·맞춤 추천을 쓸 수 없고, 설정에서 언제든 동의하거나 철회할 수 있어요.</span>
          </div>
        </>
      );
      break;
    case 2:
      body = (
        <div className="card">
          <h2>월경 주기에 영향을 줄 수 있는 상황이 있나요?</h2>
          <button className="link" onClick={() => setShowExample(!showExample)}>{showExample ? "▼" : "▶"} 예시 보기</button>
          {showExample && <p className="sub" style={{ marginTop: 6 }}>자궁·난소 수술, 호르몬제 사용(최근 3개월, 주사는 6개월) 등. 자세한 사유는 묻지 않아요.</p>}
          <div style={{ height: 8 }} />
          <Choices
            options={[{ value: "NONE", label: "해당 없음" }, { value: "YES", label: "해당 있음" }, { value: "UNKNOWN", label: "잘 모르겠어요" }]}
            value={a.menstrual_confounder}
            onChange={(v) => update("menstrual_confounder", v)}
          />
        </div>
      );
      break;
    case 3:
      body = (
        <>
          <div className="card">
            <h2>마지막 월경은 언제 시작했나요?</h2>
            <Choices
              options={[
                { value: "LT_3M", label: "3개월 미만" },
                { value: "3_12M", label: "3~12개월 전" },
                { value: "GE_12M", label: "12개월 이상 전" },
                { value: "NONE_OR_UNKNOWN", label: "없음 · 기억나지 않음" },
              ]}
              value={a.last_period}
              onChange={(v) => update("last_period", v)}
            />
          </div>
          <div className="card">
            <h2>최근 1년, 월경 주기가 달라졌나요?</h2>
            <Choices
              options={[
                { value: "NO_CHANGE", label: "변화 없음" },
                { value: "CHANGED", label: "길어짐 · 짧아짐 · 불규칙 · 더 규칙적" },
                { value: "UNKNOWN", label: "잘 모르겠어요" },
              ]}
              value={a.cycle_change}
              onChange={(v) => update("cycle_change", v)}
            />
          </div>
        </>
      );
      break;
    case 4:
      body = (
        <>
          <div className="card">
            <h2>고LDL콜레스테롤혈증 진단을 받았나요?</h2>
            <Segmented options={yn} value={a.high_ldl_dx} onChange={(v) => update("high_ldl_dx", v)} />
          </div>
          <div className="card">
            <h2>콜레스테롤 약을 먹고 있나요?</h2>
            <Segmented options={yn} value={a.lipid_med} onChange={(v) => update("lipid_med", v)} />
          </div>
        </>
      );
      break;
    case 5:
      body = (
        <>
          {/* TODO(TBD-009): 아래 두 빈도 문항은 모델 전용 입력(IN-014·015). 실제 서비스에서 AI를 끄면 수집하지 않고 시연 모드로 옮길 후보 */}
          <p className="sub" style={{ marginTop: 0 }}>지난 2주 기준</p>
          <div className="card">
            <h2>얼굴이 화끈거린 날</h2>
            <Pills options={freq} value={a.hot_flash_days} onChange={(v) => update("hot_flash_days", v)} />
          </div>
          <div className="card">
            <h2>밤에 땀이 난 날</h2>
            <Pills options={freq} value={a.night_sweat_days} onChange={(v) => update("night_sweat_days", v)} />
          </div>
          <div className="card">
            <h2>열감·땀·잠 때문에 불편한가요?</h2>
            <Segmented
              options={[{ value: "Y", label: "불편해요" }, { value: "N", label: "괜찮아요" }]}
              value={a.vasomotor_discomfort ? "Y" : "N"}
              onChange={(v) => update("vasomotor_discomfort", v === "Y")}
            />
          </div>
        </>
      );
      break;
    case 6:
      body = (
        <>
          <div className="card">
            <h2>담배를 피우시나요?</h2>
            <Segmented
              options={[{ value: "Y", label: "피워요" }, { value: "N", label: "안 피워요" }]}
              value={a.smoking ? "Y" : "N"}
              onChange={(v) => { update("smoking", v === "Y"); if (v === "N") update("quit_intent", null); }}
            />
            {a.smoking && (
              <>
                <p className="sub" style={{ margin: "10px 0 6px" }}>금연할 생각이 있으세요?</p>
                <Segmented
                  options={[{ value: "Y", label: "있어요" }, { value: "N", label: "아직 없어요" }]}
                  value={a.quit_intent ? "Y" : "N"}
                  onChange={(v) => update("quit_intent", v === "Y")}
                />
              </>
            )}
          </div>
          <div className="card">
            <h2>숨이 찰 정도의 운동, 일주일에</h2>
            <Pills
              options={[{ value: "RARELY", label: "거의 안 해요" }, { value: "1H", label: "1시간" }, { value: "1_2H", label: "1~2시간" }, { value: "GE_2H", label: "2시간 반+" }]}
              value={a.exercise_hours}
              onChange={(v) => update("exercise_hours", v)}
            />
          </div>
          <div className="card">
            <h2>의료진이 운동을 제한했나요?</h2>
            <Pills
              options={[{ value: "NONE", label: "없어요" }, { value: "WALK_ONLY", label: "걷기만" }, { value: "SEATED_ONLY", label: "앉아서만" }, { value: "PROHIBITED", label: "운동 금지" }, { value: "UNKNOWN", label: "모르겠어요" }]}
              value={a.exercise_restriction}
              onChange={(v) => update("exercise_restriction", v)}
            />
          </div>
        </>
      );
      break;
    default:
      primary = "완료";
      body = (
        <>
          <div className="card">
            <h2>콜레스테롤 검사 결과가 있나요?</h2>
            <Segmented
              options={[{ value: "Y", label: "있어요" }, { value: "N", label: "없어요" }]}
              value={checkup ? "Y" : "N"}
              onChange={(v) => update("checkup", v === "Y" ? { ldl: null, exam_date: null, tg_status: "UNKNOWN", waist_cm: null, sbp: null } : null)}
            />
          </div>
          {checkup && (
            <div className="card">
              <button className="link" style={{ padding: 0, marginBottom: 10, color: "var(--accent)" }} onClick={() => finish("/checkup")}>결과지 사진·PDF로 넣기 (REQ-ASMT-008) ›</button>
              <div className="grid2">
                <label className="field">LDL (mg/dL)
                  <input inputMode="numeric" value={checkup.ldl ?? ""} onChange={(e) => update("checkup", { ...checkup, ldl: e.target.value ? Number(e.target.value) : null })} />
                </label>
                <label className="field">검사일
                  <input type="date" value={checkup.exam_date ?? ""} onChange={(e) => update("checkup", { ...checkup, exam_date: e.target.value || null })} />
                </label>
              </div>
              <p className="sub" style={{ margin: "12px 0 6px" }}>중성지방</p>
              <Segmented<TgStatus>
                options={[{ value: "LT_400", label: "400 미만" }, { value: "GE_400", label: "400 이상" }, { value: "UNKNOWN", label: "모름" }]}
                value={checkup.tg_status}
                onChange={(v) => update("checkup", { ...checkup, tg_status: v })}
              />
              <div className="grid2" style={{ marginTop: 12 }}>
                <label className="field">허리둘레 (cm)
                  <input inputMode="decimal" value={checkup.waist_cm ?? ""} onChange={(e) => update("checkup", { ...checkup, waist_cm: e.target.value ? Number(e.target.value) : null })} />
                </label>
                <label className="field">수축기 혈압
                  <input inputMode="numeric" value={checkup.sbp ?? ""} onChange={(e) => update("checkup", { ...checkup, sbp: e.target.value ? Number(e.target.value) : null })} />
                </label>
              </div>
            </div>
          )}
        </>
      );
  }

  return (
    <div className="phone">
      <TopBar right={<button className="icon-btn" onClick={() => nav("/demo")} aria-label="교육용 시연">▷</button>} />
      <Progress total={STEPS} current={step} />
      <div className="content">{body}</div>
      <div className="footer">
        <button
          className="primary"
          disabled={(step === 0 && tooYoung) || (step === 1 && !(agreePrivacy && agreeHealth))}
          onClick={() => { if (step === 1) update("consent_health_data", true); next(); }}
        >
          {primary}
        </button>
        {step === 0 ? (
          <div className="links">
            <button className="link" onClick={() => setStep(1)}>가입 건너뛰기 ›</button>
            <button className="link" onClick={() => finish()}>평가까지 건너뛰기 »</button>
          </div>
        ) : step === 1 ? (
          <button className="link" disabled={!agreePrivacy} onClick={() => { update("consent_health_data", false); finish(); }}>
            건강정보 동의 없이 시작하기 (건강 기능 제한)
          </button>
        ) : (
          <>
            <button className="link" onClick={() => finish()}>평가 건너뛰기 ›</button>
            <button className="link" onClick={prev}>이전</button>
          </>
        )}
      </div>
    </div>
  );
}
