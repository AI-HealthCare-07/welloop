import { useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { BottomNav, TopBar } from "../components/ui";
import { scenarios } from "../mocks/scenarios";
import { useApp } from "../state/AppState";

// 하단 5탭 공통 틀. ▷ 버튼은 개발용 "데모 상황 고르기"와 교육용 시연 모드 진입점이다.
export default function MainLayout() {
  const nav = useNavigate();
  const { assessment, setAssessment } = useApp();
  const [sheet, setSheet] = useState(false);

  return (
    <div className="phone">
      <TopBar
        right={
          <>
            <button className="icon-btn" aria-label="알림">🔔</button>
            <button className="icon-btn" aria-label="설정">⚙</button>
            <button className="icon-btn" aria-label="데모 상황" onClick={() => setSheet(true)}>▷</button>
          </>
        }
      />
      <div className="content with-nav">
        <Outlet />
      </div>
      <BottomNav />

      {sheet && (
        <div className="sheet-bg" onClick={() => setSheet(false)}>
          <div className="sheet" onClick={(e) => e.stopPropagation()}>
            <h2>데모 상황 고르기 (개발용)</h2>
            <div className="choices">
              {scenarios.map((s) => (
                <button key={s.label} className="choice" onClick={() => { setAssessment(s.patch(assessment)); setSheet(false); nav("/today"); }}>
                  {s.label}
                </button>
              ))}
              <button className="choice on" onClick={() => nav("/demo")}>교육용 AI 예측 시연 모드로 →</button>
              <button className="ghost" onClick={() => nav("/")}>처음부터</button>
              <button className="link" onClick={() => setSheet(false)}>닫기</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
