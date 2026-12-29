import { Suspense, lazy, type ReactNode } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useApp } from "./state/AppState";
import MainLayout from "./screens/MainLayout";
import Today from "./screens/Today";
import Challenges from "./screens/Challenges";
import ChallengePicker from "./screens/ChallengePicker";
import { ConfirmHost } from "./components/confirmDialog";
import { ChallengeGuide, Emergency, ReportCard } from "./screens/ChallengeExtras";
import Records, { RecordEntry } from "./screens/Records";
import MyHealth from "./screens/MyHealth";
import { AiNoticePage, ChallengeBasisPage, CheckupBasisPage, Login, Notifications, OAuthCallback, Settings, Welcome } from "./screens/Account";
import { RequireActive, RestrictedRecords } from "./screens/Restricted";
import { ScreenLoading } from "./components/ui";

// 첫 화면에 필요 없는 화면은 들어갈 때 받는다 (12/22 성능 점검: 한 파일 538 kB → 첫 화면 받는 양 줄이기).
// 가입(검진 넣기 포함)·게임·식단·금연·커뮤니티·구슬치기·기록 내역·리포트·데모
const Onboarding = lazy(() => import("./screens/Onboarding"));
const ExerciseGame = lazy(() => import("./screens/ExerciseGame"));
const DietCheck = lazy(() => import("./screens/DietCheck"));
const Smoking = lazy(() => import("./screens/Smoking"));
const SmokingHelp = lazy(() => import("./screens/Smoking").then((m) => ({ default: m.SmokingHelp })));
const RecordHistory = lazy(() => import("./screens/RecordHistory"));
const Community = lazy(() => import("./screens/Community"));
const Marbles = lazy(() => import("./screens/Marbles"));
const DemoMode = lazy(() => import("./screens/DemoMode"));
const CheckupInput = lazy(() => import("./screens/Checkup").then((m) => ({ default: m.CheckupInput })));
const Report = lazy(() => import("./screens/Checkup").then((m) => ({ default: m.Report })));

// 로그인한 사용자만 개인 기능에 들어간다 (REQ-AUTH-002). 백엔드 연결 전에는 가짜 로그인 상태로 확인한다.
function RequireAuth({ children }: { children: ReactNode }) {
  const { auth, server } = useApp();
  // 서버 모드: 저장된 토큰으로 내 정보를 불러오는 동안은 로그인 화면으로 보내지 않는다
  if (server.booting) return <div className="phone"><div className="content"><p className="sub">불러오는 중…</p></div></div>;
  return auth.email ? <>{children}</> : <Navigate to="/" replace />;
}

// 가입을 마치고 로그인된 기기에서는 첫 화면·로그인 화면 대신 오늘 화면으로 보낸다.
// 여기서 가입 버튼을 누르면 이메일 칸 없는 가입 화면이 열려 로그인된 계정의 성별·생년월일·동의가 바뀌었다 (12/22 은지님 제보)
function RedirectIfSignedIn({ children }: { children: ReactNode }) {
  const { auth, onboarded, server } = useApp();
  if (server.booting) return <div className="phone"><div className="content"><p className="sub">불러오는 중…</p></div></div>;
  return auth.email && onboarded ? <Navigate to="/today" replace /> : <>{children}</>;
}

// 가입 화면은 내 정보를 다 불러온 뒤에 연다. 새로고침 직후에는 onboarded가 아직 false라
// 가입을 마친 계정을 새 가입으로 보고 건강정보 미동의(=기록 파기)를 보낼 수 있다 (#280 태은님 리뷰)
function AfterBoot({ children }: { children: ReactNode }) {
  const { server } = useApp();
  if (server.booting) return <div className="phone"><div className="content"><p className="sub">불러오는 중…</p></div></div>;
  return <>{children}</>;
}

// 건강정보 미동의 시 제한하는 화면 (REQ-AUTH-003, SR-036): 맞춤 챌린지 추천·챌린지(교실)·내 건강·리포트.
// 제한되는 기능을 알리고 동의를 강제하지 않는다. 기록·검진 입력·식단은 각 화면이 자체 안내를 보여 준다.
function RequireHealthConsent({ children, name }: { children: ReactNode; name: string }) {
  const { assessment, server } = useApp();
  const nav = useNavigate();
  if (assessment.consent_health_data) return <>{children}</>;
  // 동의 조회 실패(이전 상태 없음)는 미동의가 아니다: 동의를 권하지 않고 확인하지 못했다고 알린다 (위 공통 안내에 다시 불러오기)
  if (server.consentStatus === "unknown") {
    return (
      <>
        <h1>{name}</h1>
        <div className="notice"><span>ⓘ</span><span>건강정보 동의 상태를 확인하지 못해 {name} 화면을 열지 않았어요. 위 안내에서 다시 불러와 주세요.</span></div>
      </>
    );
  }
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

// 기록 탭: 제한 계정은 입력 폼 없이 본인 기록 열람·삭제만 (SR-037)
function RecordsRoute() {
  const { restricted } = useApp();
  return restricted ? <RestrictedRecords /> : <Records />;
}

// 기록 내역: 지난 기록 보기·고치기·지우기 (REQ-LOG-005): 제한 계정은 기록 탭에서 같은 목록을 쓰므로 그쪽으로 보낸다
function RecordHistoryRoute() {
  const { restricted } = useApp();
  if (restricted) return <Navigate to="/records" replace />;
  return <RequireHealthConsent name="기록 내역"><RecordHistory /></RequireHealthConsent>;
}

// 기록 입력 화면 (혈압·허리둘레·체중·콜레스테롤 약·수면): 제한 계정은 새 기록을 넣지 않으므로 기록 탭으로 보낸다 (SR-037)
function RecordEntryRoute({ kind }: { kind: "bp" | "waist" | "weight" | "med" | "sleep" }) {
  const { restricted } = useApp();
  if (restricted) return <Navigate to="/records" replace />;
  return <RequireHealthConsent name="기록"><RecordEntry kind={kind} /></RequireHealthConsent>;
}

export default function App() {
  // 확인창은 Suspense 밖에 둬서 나중에 받는 화면을 받는 동안에도 사라지지 않게 한다 (#290 은지님 리뷰)
  return (<>
    <ConfirmHost />
    <Suspense fallback={<ScreenLoading phone />}>
    <Routes>
      <Route path="/" element={<RedirectIfSignedIn><Welcome /></RedirectIfSignedIn>} />
      <Route path="/login" element={<RedirectIfSignedIn><Login /></RedirectIfSignedIn>} />
      <Route path="/signup" element={<AfterBoot><Onboarding /></AfterBoot>} />
      <Route path="/oauth/callback" element={<OAuthCallback />} />
      <Route element={<RequireAuth><MainLayout /></RequireAuth>}>
        {/* 제한 계정(REQ-AUTH-004)은 개인 기능 대신 안내를 본다. 기록 탭은 열람·삭제 전용, 설정·응급 안내는 그대로 */}
        <Route path="/today" element={<RequireActive name="오늘"><Today /></RequireActive>} />
        <Route path="/challenges" element={<RequireActive name="챌린지"><RequireHealthConsent name="챌린지"><Challenges /></RequireHealthConsent></RequireActive>} />
        <Route path="/challenges/pick" element={<RequireActive name="맞춤 챌린지"><RequireHealthConsent name="맞춤 챌린지"><ChallengePicker /></RequireHealthConsent></RequireActive>} />
        <Route path="/challenges/play/:code" element={<RequireActive name="챌린지"><RequireHealthConsent name="챌린지"><ExerciseGame /></RequireHealthConsent></RequireActive>} />
        <Route path="/challenges/diet" element={<RequireActive name="식단 챌린지"><DietCheck /></RequireActive>} />
        <Route path="/challenges/smoking" element={<RequireActive name="챌린지"><RequireHealthConsent name="챌린지"><Smoking /></RequireHealthConsent></RequireActive>} />
        <Route path="/challenges/smoking-help" element={<SmokingHelp />} />
        <Route path="/challenges/report-card" element={<RequireActive name="생활통지표"><ReportCard /></RequireActive>} />
        <Route path="/challenges/guide" element={<ChallengeGuide />} />
        <Route path="/challenges/marbles" element={<RequireActive name="구슬치기"><Marbles /></RequireActive>} />
        <Route path="/records" element={<RecordsRoute />} />
        <Route path="/records/history" element={<RecordHistoryRoute />} />
        <Route path="/records/bp" element={<RecordEntryRoute kind="bp" />} />
        <Route path="/records/waist" element={<RecordEntryRoute kind="waist" />} />
        <Route path="/records/weight" element={<RecordEntryRoute kind="weight" />} />
        <Route path="/records/med" element={<RecordEntryRoute kind="med" />} />
        <Route path="/records/sleep" element={<RecordEntryRoute kind="sleep" />} />
        <Route path="/checkup" element={<RequireActive name="검진 결과 넣기"><CheckupInput /></RequireActive>} />
        <Route path="/community" element={<Community />} />
        <Route path="/my-health" element={<RequireActive name="내 건강"><RequireHealthConsent name="내 건강"><MyHealth /></RequireHealthConsent></RequireActive>} />
        <Route path="/report" element={<RequireActive name="건강관리 리포트"><RequireHealthConsent name="건강관리 리포트"><Report /></RequireHealthConsent></RequireActive>} />
        <Route path="/notifications" element={<RequireActive name="알림"><Notifications /></RequireActive>} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/settings/ai-notice" element={<AiNoticePage />} />
        <Route path="/settings/checkup-basis" element={<CheckupBasisPage />} />
        <Route path="/settings/challenge-basis" element={<ChallengeBasisPage />} />
        <Route path="/emergency" element={<Emergency />} />
      </Route>
      {/* 교육용 시연 모드: 실제 서비스 화면과 분리 (REQ-PRED-014) */}
      <Route path="/demo" element={<DemoMode />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
  </>);
}
