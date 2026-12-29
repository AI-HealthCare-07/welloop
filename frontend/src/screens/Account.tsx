import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { PasswordInput, Segmented, TopBar } from "../components/ui";
import { LoginIntro } from "../components/LoginIntro";
import { LogoMark, Wordmark } from "../components/Logo";
import { currentFontScale, FONT_SCALES, saveLocalFontScale, scaleFromCode, type FontScale } from "../logic/fontScale";
import { NicknameSetting } from "./communityBoard";
import { notiIcon } from "../logic/notiRules";
import { useNotifications } from "./notiBanner";
import { useApp, type NotificationSettings } from "../state/AppState";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { ApiError } from "../api/client";
import { LossKeep } from "../components/viz3";
import { isValidBirth } from "../logic/dates";
import { DateDigitsInput } from "../components/dateDigitsInput";
import { startSocialLogin, takeOAuthState, type SocialProvider } from "../api/auth";
import { WHY_NOTICE } from "../components/resultHero";
import { PREDICT_VERSION, pctCitation } from "../logic/demoPredict";
import { GUIDE_SRC } from "../components/ldlResultCard";
import { FORECAST_VERSION } from "../logic/ldlForecast";
import { NoticeLinks } from "../components/noticeLinks";
import { FoodPhotoNoticeMore } from "./foodPhoto";
import { boardName } from "./challengeHeader";
import { challenges } from "../mocks/data";

// 탈퇴 완료처럼 로그인 화면으로 돌아가며 한 번만 보여 줄 안내 (세션이 비워진 뒤라 상태 대신 sessionStorage에 둔다)
const FLASH_KEY = "welloop-flash";
function setFlash(text: string) { try { sessionStorage.setItem(FLASH_KEY, text); } catch { /* 무시 */ } }
function peekFlash(): string | null { try { return sessionStorage.getItem(FLASH_KEY); } catch { return null; } }
function clearFlash() { try { sessionStorage.removeItem(FLASH_KEY); } catch { /* 무시 */ } }

// 첫 화면 (/): 소개 그림 + 가입 버튼. 로그인 칸과 교육용 시연 링크는 /login으로 나눴다 (PR #269 리뷰: 휴대폰에서 로그인 칸이 첫 화면 밖으로 밀림)
export function Welcome() {
  const nav = useNavigate();
  const [flash] = useState(peekFlash);
  useEffect(() => { clearFlash(); }, []); // 한 번 보여 주고 지운다 (새로고침하면 사라짐)
  return (
    <div className="phone">
      <TopBar />
      <div className="content">
        <div className="hero">
          {/* 서비스를 한 줄로 설명하는 문구라 첫 화면에서 가장 크게 (2026-12-22) */}
          <h1 className="welcome-title"><span>갱년기 건강</span>,<br />오늘부터 조금씩</h1>
          <p className="welcome-sub"><b>LDL 콜레스테롤</b> 관리를 위한 <b>생활습관 챌린지</b></p>
        </div>
        {flash && <div className="notice" role="status"><span>✓</span><span>{flash}</span></div>}
        <LoginIntro onSignup={() => nav("/signup")} onLogin={() => nav("/login")} />
      </div>
    </div>
  );
}

// 로그인 (REQ-AUTH, /login). 프로토타입 모드는 가짜로 로그인한다. 소셜 로그인은 카카오·네이버만 (REQ-AUTH-007).
// 서버 모드: 이메일은 /auth/login, 소셜은 /auth/oauth/{provider}/start → 카카오·네이버 → /oauth/callback.
export function Login() {
  const nav = useNavigate();
  const { login, onboarded, live, sv } = useApp();
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const req = useAsync();

  const done = (e: string, provider: Parameters<typeof login>[1]) => {
    if (live) {
      // 소셜: 서버가 준 주소로 카카오·네이버 로그인 화면에 다녀온다. 서버에 키가 없으면 501 → "준비 중"
      if (provider === "KAKAO" || provider === "NAVER") {
        setMsg(null);
        req.run(async () => {
          try { await startSocialLogin(provider); } catch (err) {
            if (err instanceof ApiError && err.notReady) { setMsg("이 로그인 방식은 아직 준비 중이에요. 이메일로 로그인해 주세요."); return; }
            throw err;
          }
        });
        return;
      }
      req.run(async () => { const r = await sv.signIn(e, pw); nav(r.onboarded ? "/today" : "/signup"); });
      return;
    }
    login(e, provider); nav(onboarded ? "/today" : "/signup");
  };

  return (
    <div className="phone">
      <TopBar onBack={() => nav("/")} />
      <div className="content">
        {/* 가로형 로고 (브랜드 시안): 왼쪽 마크 + 오른쪽 WELLOOP·한 줄 소개. 화면 제목은 읽어 주기용 이름으로만 둔다 */}
        <div className="login-logo">
          <LogoMark size={60} />
          <div>
            <h1 aria-label="WELLOOP 로그인"><Wordmark /></h1>
            <p>순환하는 건강, 이어지는 케어</p>
          </div>
        </div>
        <form className="card" onSubmit={(e) => { e.preventDefault(); if (email && pw) done(email, "EMAIL"); }}>
          <label className="field">이메일<input type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label className="field" style={{ marginTop: 10 }}>비밀번호<PasswordInput autoComplete="current-password" value={pw} onChange={setPw} /></label>
          <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={!email || !pw || req.busy}>로그인</button>
          <ApiNotice error={req.error} />
          {/* 탈퇴한 계정은 서버가 401 ACCOUNT_NOT_FOUND("탈퇴했거나 찾을 수 없는 계정이에요.")를 준다 */}
          {req.error instanceof ApiError && req.error.code === "ACCOUNT_NOT_FOUND" && (
            <p className="sub" style={{ marginTop: 6, marginBottom: 0 }}>이메일을 다시 확인해 주세요. 탈퇴한 계정이라면 같은 이메일로 새로 가입할 수 있어요.</p>
          )}
          <div className="links" style={{ marginTop: 8 }}>
            <button type="button" className="link" onClick={() => setMsg("비밀번호 재설정 메일 보내기는 아직 준비 중이에요.")}>비밀번호 찾기</button>
            <button type="button" className="link" onClick={() => nav("/signup")}>이메일로 가입하기</button>
          </div>
          {msg && <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>{msg}</p>}
        </form>
        <div className="choices">
          <button className="social kakao" disabled={req.busy} onClick={() => done("kakao-user@example.com", "KAKAO")}>카카오로 계속하기</button>
          <button className="social naver" disabled={req.busy} onClick={() => done("naver-user@example.com", "NAVER")}>네이버로 계속하기</button>
        </div>
        <p className="sub" style={{ marginTop: 12, textAlign: "center" }}>만 19세 이상만 가입할 수 있어요.</p>
        {/* 로그인 전에 시연을 보는 길. 첫 화면(/)에서 옮겼다 (2026-12-22) */}
        <button className="link" style={{ width: "100%" }} onClick={() => nav("/demo")}>교육용 AI 예측 시연 보기 ›</button>
      </div>
    </div>
  );
}

// 카카오·네이버에서 돌아오는 화면 (/oauth/callback). 가입한 계정이면 바로 로그인, 처음이면 가입 화면에서 성별·생년월일을 받는다
export function OAuthCallback() {
  const nav = useNavigate();
  const { search } = useLocation();
  const { sv } = useApp();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const q = new URLSearchParams(search);
    const code = q.get("code"), state = q.get("state");
    const provider: SocialProvider | null = takeOAuthState(state);
    if (q.get("error")) { setError("로그인을 취소했거나 동의하지 않았어요."); return; }
    if (!code || !state || !provider) { setError("로그인 정보가 맞지 않아요. 처음부터 다시 해 주세요."); return; }
    let alive = true;
    sv.socialSignIn(provider, code, state)
      .then((r) => {
        if (!alive) return;
        if (r.pending) nav("/signup", { replace: true, state: { oauth: { provider, token: r.pending } } });
        else nav(r.onboarded ? "/today" : "/signup", { replace: true });
      })
      .catch((e) => { if (alive) setError(e instanceof ApiError ? e.message : "로그인하지 못했어요. 다시 시도해 주세요."); });
    return () => { alive = false; };
    // 인가 코드는 한 번만 쓸 수 있어 처음 한 번만 보낸다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div className="phone">
      <TopBar />
      <div className="content">
        {error ? (
          <div className="card">
            <h2>로그인하지 못했어요</h2>
            <p className="sub">{error}</p>
            <button className="primary" style={{ width: "100%" }} onClick={() => nav("/login", { replace: true })}>로그인 화면으로</button>
          </div>
        ) : (
          <div className="card" role="status"><p className="sub" style={{ margin: 0 }}>로그인하는 중이에요…</p></div>
        )}
      </div>
    </div>
  );
}

const labels: Record<keyof NotificationSettings, string> = {
  challenge: "챌린지 실천 알림",
  record: "건강 기록 알림 (혈압)", // 허리둘레 측정 독려 알림은 제외 (12/10 정책, 자율 기록만)
  checkup: "검진 안내",
  weekly: "생활통지표(주간 결과)",
};

// 설정: 알림, 동의 관리, 계정 (REQ-NOTI, REQ-AUTH, 동의 철회)
export function Settings() {
  const nav = useNavigate();
  const { auth, logout, assessment, update, setAssessment, setLogs, setSelected, setJar, profile, setProfile, notificationSettings: ns, setNotificationSettings, resetAll, live, sv, restricted, server } = useApp();
  const [confirm, setConfirm] = useState<"withdraw" | "reset" | "blank" | null>(null);
  // 서버 모드는 계정 값(users.font_size)을 그대로 보여 준다. 가짜 데이터 모드는 지금 화면에 적용된 값
  const [localFontScale, setLocalFontScale] = useState(currentFontScale);
  const [pendingFontScale, setPendingFontScale] = useState<FontScale | null>(null);
  const fontScale = pendingFontScale ?? (live && server.user ? scaleFromCode(server.user.font_size) : localFontScale);
  const freq = useAsync();
  const changeFontScale = (v: FontScale) => {
    if (!live) { setLocalFontScale(v); saveLocalFontScale(v); return; }
    if (freq.busy) return; // 저장 중에는 다시 누르지 못하게: 요청이 겹치면 실패한 앞 요청이 뒤 값을 되돌릴 수 있다 (#309 태은님 리뷰)
    setPendingFontScale(v);
    freq.run(() => sv.updateFontSize(v)).finally(() => setPendingFontScale(null));
  };
  const req = useAsync();
  // 건강정보 동의 철회 (REQ-AUTH-005, SR-037): 사전 파기 안내 → 확인 → 건강정보·파생정보 파기, 계정은 유지. 재동의 시 새로 입력.
  const [consentStep, setConsentStep] = useState<"confirm-withdraw" | "withdrawn" | "reconsented" | null>(null);
  // 회원정보 수정 (REQ-AUTH-004): 생년월일 수정 시 성인 재확인, 연구용 계산 대상 여부 재판정
  const [birth, setBirth] = useState(profile.birth_date);
  const [profileMsg, setProfileMsg] = useState<{ warn: boolean; text: string } | null>(null);
  const ageOn = (b: string) => {
    const d = new Date(b), t = new Date();
    return t.getFullYear() - d.getFullYear() - (t.getMonth() < d.getMonth() || (t.getMonth() === d.getMonth() && t.getDate() < d.getDate()) ? 1 : 0);
  };

  const withdrawHealthConsent = () => {
    if (live) {
      // POST /consents HEALTH_DATA agreed=false → 서버가 건강정보·파생정보를 파기, 상태는 다시 불러와 비운다
      req.run(async () => { await sv.setConsent("HEALTH_DATA", false); setConsentStep("withdrawn"); });
      return;
    }
    setAssessment({
      ...assessment,
      consent_health_data: false,
      menstrual_confounder: "UNKNOWN",
      last_period: "NONE_OR_UNKNOWN",
      cycle_change: "UNKNOWN",
      high_ldl_dx: "UNKNOWN",
      lipid_med: "UNKNOWN",
      smoking: false,
      quit_intent: null,
      exercise_restriction: "UNKNOWN",
      checkup: null,
      height_cm: null,
      weight_kg: null,
      diet_restriction: null,
      checkup_history: [],
    });
    setLogs(() => ({ rounds: {}, manualExercise: {}, diet: {}, fish: {}, smoking: {} }));
    setSelected([]);
    setJar({ moved: 0, balance: 0 });
    setConsentStep("withdrawn");
  };
  // 만 19세 미만 생년월일은 한 번 더 확인받고 저장한다. 저장하면 서버가 계정을 RESTRICTED로 바꾸고(REQ-AUTH-004)
  // 화면은 개인 기능을 막는다. 동의 철회·탈퇴·로그아웃·기록 열람/삭제는 계속 된다.
  const [underageAsk, setUnderageAsk] = useState(false);
  const breq = useAsync();
  const saveBirth = (underageConfirmed = false) => {
    if (!birth) return setProfileMsg({ warn: true, text: "생년월일을 넣어 주세요." });
    if (!isValidBirth(birth)) return setProfileMsg({ warn: true, text: "생년월일을 확인해 주세요. 달력에 있는 날짜를 연도 4자리·월 2자리·일 2자리로 넣어요 (예: 1975-03-15)." });
    const minor = ageOn(birth) < 19;
    if (minor && !underageConfirmed) {
      setUnderageAsk(true);
      return setProfileMsg({ warn: true, text: "WELLOOP은 만 19세 이상만 이용할 수 있어요. 생년월일이 맞다면 저장한 뒤 개인 기능을 쓸 수 없고 회원 탈퇴를 안내해요. 내 기록 보기·삭제, 동의 철회, 탈퇴, 로그아웃은 계속 할 수 있어요." });
    }
    setUnderageAsk(false);
    const ok = minor
      ? { warn: true, text: "생년월일을 바꿨어요. 만 19세 미만이라 개인 기능은 멈추고, 내 기록 보기·삭제, 동의 철회, 탈퇴, 로그아웃만 할 수 있어요." }
      : { warn: false, text: "생년월일을 바꿨어요. 나이가 바뀌어 연구용 계산 대상 여부를 오늘 화면에서 다시 판정해요." };
    if (live) { setProfileMsg(null); breq.run(async () => { await sv.updateProfile({ birth_date: birth }); setProfileMsg(ok); }); return; } // PATCH /users/me
    setProfile({ ...profile, birth_date: birth }); // 가짜 데이터: 만 19세 미만이면 restricted로 계산된다
    setProfileMsg(ok);
  };

  // 회원 탈퇴 (API 7, REQ-AUTH-005). 서버 모드는 비밀번호 확인 뒤 DELETE /users/me → 세션 비우고 로그인 화면으로.
  const [withdrawPw, setWithdrawPw] = useState("");
  const wreq = useAsync();
  const social = auth.provider === "KAKAO" || auth.provider === "NAVER"; // 소셜 계정은 비밀번호가 없어 로그인 상태로 확인
  const withdrawAccount = () => {
    if (!withdrawPw && !social) return;
    wreq.run(async () => {
      // 세션을 비우는 순간 로그인 화면이 먼저 뜰 수 있어 완료 문구는 미리 넣어 두고, 실패하면 지운다
      setFlash("회원 탈퇴가 끝났어요. 계정과 건강정보를 모두 지웠어요. 그동안 WELLOOP을 써 주셔서 고마워요.");
      try {
        await sv.withdrawAccount(social ? null : withdrawPw);
      } catch (e) {
        clearFlash();
        throw e;
      }
      nav("/", { replace: true });
    });
  };

  return (
    <>
      <h1>설정</h1>
      {restricted && (
        <div className="notice warn" role="alert">
          <span>!</span>
          <span>
            만 19세 미만으로 확인되어 개인 기능을 쓸 수 없어요. 여기서는 동의 철회, 회원 탈퇴, 로그아웃을 할 수 있고, 내 기록은 기록 탭에서 보고, 고치고, 지울 수 있어요.
            {server.restrictedMsg && <><br />{server.restrictedMsg}</>}
          </span>
        </div>
      )}
      <div className="card">
        <h2>계정</h2>
        <p className="sub" style={{ margin: 0 }}>{auth.provider === "KAKAO" ? "카카오로 로그인" : auth.provider === "NAVER" ? "네이버로 로그인" : auth.email ?? "로그인하지 않음"}</p>
      </div>
      <div className="card">
        <h2>글자 크기</h2>
        <p className="sub" style={{ margin: "0 0 8px" }}>{live ? "글자가 커져요. 내 계정에 저장돼서 다른 기기에서도 같아요." : "글자가 커져요. 이 기기에만 저장돼요."}</p>
        <fieldset disabled={freq.busy} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
          <Segmented options={[...FONT_SCALES]} value={fontScale} onChange={changeFontScale} />
        </fieldset>
        <ApiNotice error={freq.error} />
      </div>
      {live && !restricted && <NicknameSetting />}
      <div className="card">
        <h2>회원정보 수정</h2>
        <p className="sub" style={{ margin: "0 0 8px" }}>성별: {profile.sex === "FEMALE" ? "여성" : "남성"}</p>
        <label className="field">생년월일<DateDigitsInput value={birth} onChange={(v) => { setBirth(v); setProfileMsg(null); }} />
          <span className="sub" style={{ display: "block", fontSize: "var(--fs-xs)", marginTop: 4 }}>숫자 8자리만 넣으면 돼요 (예: 19750315)</span></label>
        <button className="ghost" style={{ width: "100%", marginTop: 10 }} disabled={birth === profile.birth_date || breq.busy} onClick={() => saveBirth()}>저장</button>
        {profileMsg && (
          <div className={`notice ${profileMsg.warn ? "warn" : ""}`} style={{ marginTop: 8, marginBottom: 0 }}><span>{profileMsg.warn ? "!" : "✓"}</span><span>{profileMsg.text}</span></div>
        )}
        {underageAsk && (
          <div className="grid2" style={{ marginTop: 6 }}>
            <button className="pill on" disabled={breq.busy} onClick={() => saveBirth(true)}>생년월일이 맞아요, 저장</button>
            <button className="pill" onClick={() => { setUnderageAsk(false); setProfileMsg(null); setBirth(profile.birth_date); }}>취소</button>
          </div>
        )}
        <ApiNotice error={breq.error} />
        {(restricted || (profileMsg?.warn && birth && ageOn(birth) < 19)) && (
          <button className="link" style={{ marginTop: 6 }} onClick={() => setConfirm("withdraw")}>회원 탈퇴로 가기</button>
        )}
      </div>
      {!restricted && <div className="card">
        <h2>알림</h2>
        {(Object.keys(labels) as (keyof NotificationSettings)[]).map((k) => (
          <label key={k} className="toggle-row">
            <span>{labels[k]}</span>
            <input type="checkbox" checked={ns[k]} onChange={(e) => {
              const next = { ...ns, [k]: e.target.checked };
              if (live) req.run(() => sv.saveNotificationSettings(next)); // PUT /users/me/notification-settings
              else setNotificationSettings(next);
            }} />
          </label>
        ))}
        <label className="toggle-row">
          <span>서비스 공지 (끌 수 없어요)</span>
          <input type="checkbox" checked disabled />
        </label>
        <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>알림에는 건강 수치를 담지 않아요. 실천 알림 시각·요일 설정과 성취·커뮤니티 알림은 준비 중이에요. 혈압 안전 제한 중에는 운동 독려를 보내지 않아요.</p>
      </div>}
      <div className="card">
        <h2>동의 관리</h2>
        <label className="toggle-row">
          <span>건강정보(민감정보) 수집·이용<br /><span className="sub">건강 기능 이용 시 필수</span></span>
          <input
            type="checkbox"
            checked={assessment.consent_health_data}
            disabled={restricted && !assessment.consent_health_data} // 제한 계정은 철회만 (새 동의는 서버가 USER_RESTRICTED)
            onChange={(e) => {
              if (e.target.checked) {
                if (live) req.run(async () => { await sv.setConsent("HEALTH_DATA", true); setConsentStep("reconsented"); });
                else { update("consent_health_data", true); setConsentStep("reconsented"); }
              }
              else setConsentStep("confirm-withdraw"); // 바로 끄지 않고 파기 안내부터
            }}
          />
        </label>
        {consentStep === "confirm-withdraw" && (
          <div className="notice warn" style={{ flexDirection: "column", alignItems: "stretch" }}>
            <b>건강정보 동의를 철회할까요?</b>
            <span>철회하면 바로 지워지고 되돌릴 수 없어요.</span>
            <LossKeep
              lost={["초기 평가 답변(폐경 단계 문항, 진단·복약, 키·체중, 흡연, 운동·식이 제한)", "검진 결과와 이전 검사 기록, 연구용 계산 결과", "챌린지·식단·운동·혈압 등 실천 기록과 구슬", "수면·증상(MRS) 기록", "리포트와 알림 기록"]}
              kept={["계정(이메일·로그인)", "동의·철회 이력", "알림 설정"]}
            />
            <span>건강정보를 쓰는 알림(챌린지 독려·건강 기록·생활통지표)은 멈춰요.</span>
            <span>철회 뒤에는 초기 평가·맞춤 챌린지 추천·챌린지·건강 기록·내 건강·리포트를 쓸 수 없어요. 앱 안의 리포트도 지워지니 필요하면 철회 전에 리포트를 내려받아 보관해 두세요. 다시 동의하면 처음부터 새로 입력해요.</span>
            <div className="grid2" style={{ marginTop: 6 }}>
              <button className="pill on" onClick={withdrawHealthConsent}>철회하고 지우기</button>
              <button className="pill" onClick={() => setConsentStep(null)}>취소</button>
            </div>
          </div>
        )}
        {consentStep === "withdrawn" && (
          <div className="notice"><span>✓</span><span>건강정보 동의를 철회하고 건강정보를 지웠어요. 계정은 그대로예요.</span></div>
        )}
        {consentStep === "reconsented" && (
          <div className="notice" style={{ alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ flex: 1 }}>건강정보에 동의했어요. 이전 정보는 남아 있지 않아 초기 평가를 새로 해 주세요.</span>
            <button className="pill on" onClick={() => nav("/signup")}>초기 평가 하기</button>
          </div>
        )}
        <label className="toggle-row">
          <span>검진 결과지 처리<br /><span className="sub">결과지 사진·PDF를 읽을 때 필수</span></span>
          <input type="checkbox" checked={!!assessment.consent_image_processing} disabled={restricted && !assessment.consent_image_processing} onChange={(e) => {
            if (live) req.run(() => sv.setConsent("IMAGE_PROCESSING", e.target.checked));
            else update("consent_image_processing", e.target.checked);
          }} />
        </label>
        <label className="toggle-row">
          <span>음식 사진을 외부 AI로 보내기<br /><span className="sub">사진으로 음식을 찾을 때 필수</span></span>
          <input type="checkbox" checked={!!assessment.consent_food_photo} disabled={restricted && !assessment.consent_food_photo} onChange={(e) => {
            if (live) req.run(() => sv.setConsent("FOOD_PHOTO", e.target.checked));
            else update("consent_food_photo", e.target.checked);
          }} />
        </label>
        <FoodPhotoNoticeMore label="음식 사진은 어디로 가나요?" />
        <ApiNotice error={req.error} />
        <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>
          건강정보 동의를 철회하면 초기 평가·건강 기록·맞춤 추천을 쓸 수 없어요. 결과지·음식 사진 동의를 철회해도 직접 입력은 계속 쓸 수 있어요.
        </p>
      </div>
      {/* 2026-12-18 멘토링: 오늘 화면에서 옮긴 설명. 누르면 각 화면으로 들어가 본다 (오늘 화면 맨 밑에도 같은 바로가기, #246) */}
      <NoticeLinks />
      <div className="choices">
        <button className="ghost" onClick={() => nav("/demo")}>교육용 AI 예측 시연 모드</button>
        <button className="ghost" onClick={() => { logout(); nav("/"); }}>로그아웃</button>
        {confirm === "withdraw" && live ? (
          <form
            className="notice warn" style={{ flexDirection: "column", alignItems: "stretch" }}
            onSubmit={(e) => { e.preventDefault(); withdrawAccount(); }}
          >
            <b>회원 탈퇴할까요?</b>
            <span>탈퇴하면 계정과 검진·혈압·허리둘레·실천 기록 등 건강정보가 바로 지워지고 되돌릴 수 없어요. 필요하면 탈퇴 전에 리포트로 기록을 따로 보관해 두세요.</span>
            {!social && (
              <label className="field" style={{ marginTop: 6 }}>비밀번호 확인
                <PasswordInput autoComplete="current-password" value={withdrawPw} onChange={setWithdrawPw} />
              </label>
            )}
            <ApiNotice error={wreq.error} />
            <div className="grid2" style={{ marginTop: 6 }}>
              <button type="submit" className="pill on" disabled={(!withdrawPw && !social) || wreq.busy}>탈퇴하고 지우기</button>
              <button type="button" className="pill" onClick={() => { setConfirm(null); setWithdrawPw(""); wreq.setError(null); }}>취소</button>
            </div>
          </form>
        ) : confirm ? (
          <div className="notice warn" style={{ alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ flex: 1 }}>{confirm === "withdraw" ? "탈퇴하면 기록이 모두 지워지고 되돌릴 수 없어요."
              : confirm === "blank" ? "가짜 기록·검진 값 없이 빈 새 사용자로 시작할까요? 로그인 화면부터 다시 해요."
              : "이 브라우저에 저장된 프로토타입 데이터를 처음 상태(예시 기록이 들어 있는 가짜 사용자)로 돌릴까요?"}</span>
            <button className="pill on" onClick={() => { resetAll({ blank: confirm === "blank" }); nav("/"); }}>{confirm === "withdraw" ? "탈퇴하기 (데모)" : confirm === "blank" ? "새로 시작" : "초기화"}</button>
            <button className="pill" onClick={() => setConfirm(null)}>취소</button>
          </div>
        ) : (
          <div className="links">
            {!live && <button className="link" onClick={() => setConfirm("blank")}>새 사용자로 시작 (시연용)</button>}
            {/* 서버 모드에서는 로그아웃과 같아 목업에서만 (2026-12-22 UX 점검) */}
            {!live && <button className="link" onClick={() => setConfirm("reset")}>프로토타입 데이터 초기화</button>}
            <button className="link" onClick={() => setConfirm("withdraw")}>회원 탈퇴</button>
          </div>
        )}
      </div>
    </>
  );
}

export function Notifications() {
  // REQ-NOTI-001: 누르면 읽음 + 관련 화면으로 이동. 해소된 알림(오늘 기록한 뒤의 실천 독려 등)은 목록에서 빠진다.
  const nav = useNavigate();
  const { list, read: readNotifications, open } = useNotifications();
  return (
    <>
      <h1>알림</h1>
      <p className="sub">알림에는 검사 수치를 담지 않아요. 누르면 해당 화면으로 가요.</p>
      {list.length === 0 && <p className="sub">받는 알림이 없어요. 설정에서 켤 수 있어요.</p>}
      {list.map((n) => {
        const read = readNotifications.includes(n.id);
        return (
          <button key={n.id} className="card list-row" style={{ width: "100%", textAlign: "left", opacity: read ? 0.6 : 1 }} onClick={() => open(n, nav)}>
            <div className="ico">{notiIcon(n.kind)}</div>
            <div style={{ minWidth: 0 }}><div className="t" style={{ fontWeight: read ? 400 : 700 }}>{n.text}</div><div className="d">{n.at}</div></div>
          </button>
        );
      })}
    </>
  );
}

/** 설정 > AI 예측 안내 (2026-12-18 멘토링: 오늘 화면의 고정 안내 MSG-018·DR-031 ③을 옮겨 온 화면) */
// 안내 화면의 "‹ 뒤로": 설정이나 오늘 화면 등 들어온 곳으로 돌아간다. 주소로 바로 열었으면 설정으로 (#246)
function goBack(nav: ReturnType<typeof useNavigate>) {
  const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0;
  if (idx > 0) nav(-1);
  else nav("/settings");
}

export function AiNoticePage() {
  const nav = useNavigate();
  return (
    <>
      <button type="button" className="ck-back" onClick={() => goBack(nav)}>‹ 뒤로</button>
      <h1>AI 예측 안내</h1>
      <div className="card">
        <p className="sub" style={{ margin: "0 0 6px" }}>오늘 화면의 AI 예측 (교육용)과 LDL 흐름 그래프에 대한 안내예요.</p>
        {/* MSG-018 항목 전부 (REQ-PRED-006, 2026-12-18 개정: 결과 카드 대신 여기에 모아 보여 준다) */}
        <section className="set-sec">
          <h3>AI 예측 (교육용) · 3년 가능성 숫자</h3>
          {/* 오늘 화면 "계산에 사용된 정보"를 옮겨 왔다 (2026-12-18 멘토링). 내 값은 오늘 화면 "자세히 보기"의 "무엇이 계산값을 움직였나요?"에서 */}
          <p className="sub" style={{ margin: "6px 0 0", lineHeight: 1.6 }}>
            LDL 콜레스테롤 검사일부터 3년 안에 LDL이 160&nbsp;mg/dL 이상이 되거나 콜레스테롤 약을 시작할 가능성을, 아래 세 가지 정보로 계산해요.
          </p>
          <ul className="plain ai-notice-list">
            <li><b>LDL-C 백분위</b>: 검사 당시 같은 나이 한국 여성 중 내 LDL이 어디쯤인지</li>
            <li><b>검사 당시 나이</b>: 검사를 받은 날의 만 나이</li>
            <li><b>현재 폐경 단계</b>: 문진 답으로 본 지금의 단계 (진단 아님)</li>
          </ul>
          <p className="sub" style={{ margin: "10px 0 0" }}><b>이 숫자를 볼 때 알아 둘 점</b></p>
          <ul className="plain ai-notice-list">
            <li>연구용 참고값이에요. 진단이 아니고, 예방 효과를 뜻하지도 않아요.</li>
            <li>검증되지 않은 연구용 모델이 계산한 값이라 실제보다 높게 나올 수 있어요.</li>
            <li>외부 자료(중국 CHARLS) 점검에서 기준에 못 미쳤고, 한국인 자료로는 검증하지 않았어요.</li>
            <li>3년은 앱을 쓴 날이 아니라 LDL 콜레스테롤 검사일부터 세요. 검사일은 오늘 화면 '내 검사 결과'에 있어요.</li>
            <li>모델 {PREDICT_VERSION}</li>
          </ul>
          <p className="sub" style={{ margin: "8px 0 0", lineHeight: 1.6 }}><b>왜 이런 안내가 붙나요?</b> {WHY_NOTICE}</p>
        </section>
        {/* DR-031 ③ 항목 전부 */}
        <section className="set-sec">
          <h3>LDL 흐름 그래프</h3>
          <ul className="plain ai-notice-list">
            <li>검사 값과 나이·폐경 단계로 그려 본 평균적인 흐름이라, 개인별로 크게 다를 수 있어요.</li>
            <li>띠는 연구 자료로 만든 참고 범위라 실제 값은 벗어날 수 있어요.</li>
            <li>미국 여성 추적 자료(SWAN)로 만든 탐색 모델이고, 한국인 자료로는 검증하지 않았어요.</li>
            <li>모델 {FORECAST_VERSION}</li>
          </ul>
        </section>
      </div>
    </>
  );
}

/** 설정 > 검사 결과 비교 기준 (2026-12-18 멘토링: 오늘 화면 '내 검사 결과 > 자세히 보기'의 출처·기준 설명) */
export function CheckupBasisPage() {
  const nav = useNavigate();
  return (
    <>
      <button type="button" className="ck-back" onClick={() => goBack(nav)}>‹ 뒤로</button>
      <h1>검사 결과 비교 기준</h1>
      <div className="card">
        <section className="set-sec">
          <h3>같은 나이 비교</h3>
          <p className="sub" style={{ margin: "6px 0 0", lineHeight: 1.6 }}>
            내 LDL을 검사 당시 같은 나이 한국 여성 100명과 견줘 본 그림이에요. AI 모델이 아니라 공개 통계로 만든 표를 썼어요.
            정상·비정상을 판단하는 기준은 아니에요.
          </p>
          <p className="sub" style={{ margin: "6px 0 0" }}>출처: {pctCitation}</p>
        </section>
        <section className="set-sec">
          <h3>LDL 160·190 상담 안내 기준</h3>
          <p className="sub" style={{ margin: "6px 0 0", lineHeight: 1.6 }}>
            LDL이 160&nbsp;mg/dL 이상이면 상담을, 190&nbsp;mg/dL 이상이면 진료를 권하는 기준이에요. 진단이 아니고, 관리 목표는 의료진과 정해요.
          </p>
          <p className="sub" style={{ margin: "6px 0 0" }}>출처: {GUIDE_SRC}</p>
        </section>
      </div>
    </>
  );
}

/** 식단 영양 안내에 쓰는 자료 (챌린지 설계서 5.1·11장) */
const NUTRITION_SOURCES = [
  "보건복지부·한국영양학회, 2025 한국인 영양소 섭취기준",
  "식품의약품안전처, 전국통합식품영양성분정보 표준데이터(음식·가공식품)",
  "농촌진흥청·국립수산과학원, 전국통합식품영양성분정보 표준데이터(원재료성식품)",
  "식품의약품안전처, 노인 영양지수 교육자료(과일·견과류·채소의 1회 분량)",
];

/** 설정 > 챌린지 근거와 출처 (REQ-CHAL-010, #320). ⓘ 근거 보기로 오면 해당 챌린지로 스크롤하고 잠깐 강조한다. 자료 번호는 쓰지 않는다 */
export function ChallengeBasisPage() {
  const nav = useNavigate();
  const focus = (useLocation().state as { focus?: string } | null)?.focus ?? null;
  const [hi, setHi] = useState<string | null>(focus);
  useEffect(() => {
    if (!focus) return;
    document.getElementById(`basis-${focus}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    const t = setTimeout(() => setHi(null), 2500);
    return () => clearTimeout(t);
  }, [focus]);
  const items = [
    ...challenges.map((c) => ({ id: c.code as string, title: boardName[c.code][0], sub: c.title, text: c.evidence, sources: c.sources })),
    { id: "nutrition", title: "식단 영양 자료", sub: "하루 영양소 어림값", text: "음식별 영양 성분을 찾아 어림하고, 성별·나이에 맞는 섭취기준과 비교해요.", sources: NUTRITION_SOURCES },
  ];
  return (
    <>
      <button type="button" className="ck-back" onClick={() => goBack(nav)}>‹ 뒤로</button>
      <h1>챌린지 근거와 출처</h1>
      <p className="sub">챌린지는 생활습관 실천을 돕는 도구예요. 질병을 예방하거나 치료한다는 뜻은 아니에요. 집 운동의 1분 한 판은 따라 하기 쉽게 웰루프가 정한 서비스 기준이에요.</p>
      {items.map((x) => (
        <section key={x.id} id={`basis-${x.id}`} className="card" style={{ scrollMarginTop: 12, ...(hi === x.id ? { outline: "2px solid var(--accent)" } : {}) }}>
          <h2 style={{ marginBottom: 2 }}>{x.title}</h2>
          <p className="sub" style={{ margin: 0 }}>{x.sub}</p>
          <p style={{ margin: "8px 0 0", lineHeight: 1.6 }}>{x.text}</p>
          <p className="sub" style={{ margin: "10px 0 0", fontWeight: 700 }}>출처</p>
          <ul className="plain ai-notice-list">{x.sources.map((s) => <li key={s}>{s}</li>)}</ul>
        </section>
      ))}
    </>
  );
}
