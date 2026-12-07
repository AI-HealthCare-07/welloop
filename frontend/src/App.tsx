import { Navigate, Route, Routes } from "react-router-dom";
import Onboarding from "./screens/Onboarding";
import MainLayout from "./screens/MainLayout";
import Today from "./screens/Today";
import Challenges from "./screens/Challenges";
import ChallengePicker from "./screens/ChallengePicker";
import Records from "./screens/Records";
import Community from "./screens/Community";
import MyHealth from "./screens/MyHealth";
import DemoMode from "./screens/DemoMode";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Onboarding />} />
      <Route element={<MainLayout />}>
        <Route path="/today" element={<Today />} />
        <Route path="/challenges" element={<Challenges />} />
        <Route path="/challenges/pick" element={<ChallengePicker />} />
        <Route path="/records" element={<Records />} />
        <Route path="/community" element={<Community />} />
        <Route path="/my-health" element={<MyHealth />} />
      </Route>
      {/* 교육용 시연 모드: 실제 서비스 화면과 분리 */}
      <Route path="/demo" element={<DemoMode />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
