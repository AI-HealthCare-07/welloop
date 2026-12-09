import type { ReactNode } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useApp } from "./state/AppState";
import Onboarding from "./screens/Onboarding";
import MainLayout from "./screens/MainLayout";
import Today from "./screens/Today";
import Challenges from "./screens/Challenges";
import ChallengePicker from "./screens/ChallengePicker";
import ExerciseGame from "./screens/ExerciseGame";
import DietCheck from "./screens/DietCheck";
import Smoking, { SmokingHelp } from "./screens/Smoking";
import { ChallengeGuide, Emergency, ReportCard } from "./screens/ChallengeExtras";
import Records from "./screens/Records";
import Community from "./screens/Community";
import MyHealth from "./screens/MyHealth";
import DemoMode from "./screens/DemoMode";
import { Login, Notifications, Settings } from "./screens/Account";
import { CheckupInput, Report } from "./screens/Checkup";

// 로그인한 사용자만 개인 기능에 들어간다 (REQ-AUTH-002). 백엔드 연결 전에는 가짜 로그인 상태로 확인한다.
function RequireAuth({ children }: { children: ReactNode }) {
  const { auth, server } = useApp();
  // 서버 모드: 저장된 토큰으로 내 정보를 불러오는 동안은 로그인 화면으로 보내지 않는다
  if (server.booting) return <div className="phone"><div className="content"><p className="sub">불러오는 중…</p></div></div>;
  return auth.email ? <>{children}</> : <Navigate to="/" replace />;
}

// 건강정보 미동의 시 제한하는 화면 (REQ-AUTH-003, SR-036): 맞춤 챌린지 추천·챌린지(교실)·내 건강·리포트.
// 제한되는 기능을 알리고 동의를 강제하지 않는다. 기록·검진 입력·식단은 각 화면이 자체 안내를 보여 준다.
function RequireHealthConsent({ children, name }: { children: ReactNode; name: string }) {
  const { assessment } = useApp();
  const nav = useNavigate();
  if (assessment.consent_health_data) return <>{children}</>;
  return (
    <>
      <h1>{name}</h1>
      <div className="notice">
        <span>ⓘ</span>
        <span>
          {name}은(는) 건강정보 수집·이용 동의가 있어야 쓸 수 있어요. 동의하지 않으면 초기 평가·맞춤 챌린지 추천·챌린지 기록·건강 기록·내 건강을 쓸 수 없어요.
          동의는 언제든 설정 › 동의 관리에서 할 수 있고, 동의하지 않아도 교육용 AI 예측 시연은 볼 수 있어요.
        </span>
      </div>
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정에서 동의하기</button>
    </>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Login />} />
      <Route path="/signup" element={<Onboarding />} />
      <Route element={<RequireAuth><MainLayout /></RequireAuth>}>
        <Route path="/today" element={<Today />} />
        <Route path="/challenges" element={<RequireHealthConsent name="챌린지"><Challenges /></RequireHealthConsent>} />
        <Route path="/challenges/pick" element={<RequireHealthConsent name="맞춤 챌린지"><ChallengePicker /></RequireHealthConsent>} />
        <Route path="/challenges/play/:code" element={<RequireHealthConsent name="챌린지"><ExerciseGame /></RequireHealthConsent>} />
        <Route path="/challenges/diet" element={<DietCheck />} />
        <Route path="/challenges/smoking" element={<RequireHealthConsent name="챌린지"><Smoking /></RequireHealthConsent>} />
        <Route path="/challenges/smoking-help" element={<SmokingHelp />} />
        <Route path="/challenges/report-card" element={<ReportCard />} />
        <Route path="/challenges/guide" element={<ChallengeGuide />} />
        <Route path="/records" element={<Records />} />
        <Route path="/checkup" element={<CheckupInput />} />
        <Route path="/community" element={<Community />} />
        <Route path="/my-health" element={<RequireHealthConsent name="내 건강"><MyHealth /></RequireHealthConsent>} />
        <Route path="/report" element={<RequireHealthConsent name="건강관리 리포트"><Report /></RequireHealthConsent>} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/emergency" element={<Emergency />} />
      </Route>
      {/* 교육용 시연 모드: 실제 서비스 화면과 분리 (REQ-PRED-014) */}
      <Route path="/demo" element={<DemoMode />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
