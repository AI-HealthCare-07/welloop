import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { TopBar } from "../components/ui";
import { notifications } from "../mocks/data";
import { useApp, type NotificationSettings } from "../state/AppState";

// 로그인 (REQ-AUTH). 백엔드 연결 전에는 가짜로 로그인한다.
// TODO(승환): POST /api/v1/auth/login, /auth/signup, /auth/oauth/{provider}, 토큰 갱신(/auth/refresh) 연결.
export function Login() {
  const nav = useNavigate();
  const { login, onboarded } = useApp();
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const done = (e: string, provider: Parameters<typeof login>[1]) => { login(e, provider); nav(onboarded ? "/today" : "/signup"); };

  return (
    <div className="phone">
      <TopBar />
      <div className="content">
        <div className="hero">
          <div className="logo big">W</div>
          <h1>갱년기 건강, 오늘부터 조금씩</h1>
          <p className="sub" style={{ margin: 0 }}>LDL 콜레스테롤 관리를 위한 생활습관 챌린지</p>
        </div>
        <form className="card" onSubmit={(e) => { e.preventDefault(); if (email && pw) done(email, "EMAIL"); }}>
          <label className="field">이메일<input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label className="field" style={{ marginTop: 10 }}>비밀번호<input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} /></label>
          <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={!email || !pw}>로그인</button>
          <div className="links" style={{ marginTop: 8 }}>
            <button type="button" className="link" onClick={() => setMsg("비밀번호 재설정 메일 보내기는 백엔드 연결 후 동작해요 (POST /auth/password-reset/request).")}>비밀번호 찾기</button>
            <button type="button" className="link" onClick={() => nav("/signup")}>이메일로 가입하기</button>
          </div>
          {msg && <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>{msg}</p>}
        </form>
        <div className="choices">
          <button className="social kakao" onClick={() => done("kakao-user@example.com", "KAKAO")}>카카오로 계속하기</button>
          <button className="social naver" onClick={() => done("naver-user@example.com", "NAVER")}>네이버로 계속하기</button>
          <button className="social google" onClick={() => done("google-user@example.com", "GOOGLE")}>Google로 계속하기</button>
        </div>
        <p className="sub" style={{ marginTop: 12, textAlign: "center" }}>만 19세 이상만 가입할 수 있어요. 지금은 프로토타입이라 어떤 값을 넣어도 가짜로 로그인돼요.</p>
        <button className="link" style={{ width: "100%" }} onClick={() => nav("/demo")}>교육용 AI 예측 시연 보기 ›</button>
      </div>
    </div>
  );
}

const labels: Record<keyof NotificationSettings, string> = {
  challenge: "챌린지 실천 알림",
  record: "건강 기록 알림 (혈압·허리둘레)",
  checkup: "검진 안내",
  weekly: "생활통지표(주간 결과)",
};

// 설정: 알림, 동의 관리, 계정 (REQ-NOTI, REQ-AUTH, 동의 철회)
export function Settings() {
  const nav = useNavigate();
  const { auth, logout, assessment, update, notificationSettings: ns, setNotificationSettings, resetAll } = useApp();
  const [confirm, setConfirm] = useState<"withdraw" | "reset" | null>(null);

  return (
    <>
      <h1>설정</h1>
      <div className="card">
        <h2>계정</h2>
        <p className="sub" style={{ margin: 0 }}>{auth.email ?? "로그인하지 않음"}{auth.provider && auth.provider !== "EMAIL" ? ` · ${auth.provider}` : ""}</p>
      </div>
      <div className="card">
        <h2>알림</h2>
        {(Object.keys(labels) as (keyof NotificationSettings)[]).map((k) => (
          <label key={k} className="toggle-row">
            <span>{labels[k]}</span>
            <input type="checkbox" checked={ns[k]} onChange={(e) => setNotificationSettings({ ...ns, [k]: e.target.checked })} />
          </label>
        ))}
        <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>알림에는 건강 수치를 담지 않아요. 보내는 시간대는 알림 정책이 정해지면 반영해요.</p>
      </div>
      <div className="card">
        <h2>동의 관리</h2>
        <label className="toggle-row">
          <span>건강정보(민감정보) 수집·이용<br /><span className="sub">건강 기능 이용 시 필수</span></span>
          <input type="checkbox" checked={assessment.consent_health_data} onChange={(e) => update("consent_health_data", e.target.checked)} />
        </label>
        <label className="toggle-row">
          <span>검진 결과지·음식 사진 처리<br /><span className="sub">사진·PDF 인식을 쓸 때 필수</span></span>
          <input type="checkbox" checked={!!assessment.consent_image_processing} onChange={(e) => update("consent_image_processing", e.target.checked)} />
        </label>
        <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>
          건강정보 동의를 철회하면 초기 평가·건강 기록·맞춤 추천을 쓸 수 없어요. 사진 처리 동의를 철회해도 직접 입력은 계속 쓸 수 있어요.
        </p>
      </div>
      <div className="choices">
        <button className="ghost" onClick={() => nav("/demo")}>교육용 AI 예측 시연 모드</button>
        <button className="ghost" onClick={() => { logout(); nav("/"); }}>로그아웃</button>
        {confirm ? (
          <div className="notice warn" style={{ alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ flex: 1 }}>{confirm === "withdraw" ? "탈퇴하면 기록이 모두 지워지고 되돌릴 수 없어요." : "이 브라우저에 저장된 프로토타입 데이터를 처음 상태로 돌릴까요?"}</span>
            <button className="pill on" onClick={() => { resetAll(); nav("/"); }}>{confirm === "withdraw" ? "탈퇴하기 (데모)" : "초기화"}</button>
            <button className="pill" onClick={() => setConfirm(null)}>취소</button>
          </div>
        ) : (
          <div className="links">
            <button className="link" onClick={() => setConfirm("reset")}>프로토타입 데이터 초기화</button>
            <button className="link" onClick={() => setConfirm("withdraw")}>회원 탈퇴</button>
          </div>
        )}
      </div>
    </>
  );
}

export function Notifications() {
  const { readNotifications, markRead, notificationSettings } = useApp();
  const kindOn = { CHALLENGE: notificationSettings.challenge, RECORD: notificationSettings.record, CHECKUP: notificationSettings.checkup, WEEKLY: notificationSettings.weekly } as const;
  const list = notifications.filter((n) => kindOn[n.kind as keyof typeof kindOn]);
  return (
    <>
      <h1>알림</h1>
      {list.length === 0 && <p className="sub">받는 알림이 없어요. 설정에서 켤 수 있어요.</p>}
      {list.map((n) => {
        const read = readNotifications.includes(n.id);
        return (
          <button key={n.id} className="card list-row" style={{ width: "100%", textAlign: "left", opacity: read ? 0.6 : 1 }} onClick={() => markRead(n.id)}>
            <div className="ico">{n.kind === "CHALLENGE" ? "⚑" : n.kind === "RECORD" ? "♥" : n.kind === "CHECKUP" ? "🩺" : "📒"}</div>
            <div style={{ minWidth: 0 }}><div className="t" style={{ fontWeight: read ? 400 : 700 }}>{n.text}</div><div className="d">{n.at}</div></div>
          </button>
        );
      })}
    </>
  );
}
