import { Navigate, Route, Routes } from "react-router-dom";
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

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Login />} />
      <Route path="/signup" element={<Onboarding />} />
      <Route element={<MainLayout />}>
        <Route path="/today" element={<Today />} />
        <Route path="/challenges" element={<Challenges />} />
        <Route path="/challenges/pick" element={<ChallengePicker />} />
        <Route path="/challenges/play/:code" element={<ExerciseGame />} />
        <Route path="/challenges/diet" element={<DietCheck />} />
        <Route path="/challenges/smoking" element={<Smoking />} />
        <Route path="/challenges/smoking-help" element={<SmokingHelp />} />
        <Route path="/challenges/report-card" element={<ReportCard />} />
        <Route path="/challenges/guide" element={<ChallengeGuide />} />
        <Route path="/records" element={<Records />} />
        <Route path="/checkup" element={<CheckupInput />} />
        <Route path="/community" element={<Community />} />
        <Route path="/my-health" element={<MyHealth />} />
        <Route path="/report" element={<Report />} />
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
