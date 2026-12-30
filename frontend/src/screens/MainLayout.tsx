import { Suspense, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { BottomNav, ScreenLoading, TopBar } from "../components/ui";
import { scenarios } from "../mocks/scenarios";
import { NotiBanner, useNotifications } from "./notiBanner";
import { useApp } from "../state/AppState";
import { SyncStatusNotice } from "../components/syncStatusNotice";

// 접속 배너는 하단 5탭 첫 화면에서만 보여준다 (게임·응급 안내 화면은 가리지 않게).
// 접속 배너는 오늘·내 건강 탭에만 (다섯 탭 모두에 뜨면 반복돼 보임, 2026-12-22 UX 점검)
const bannerTabs = ["/today", "/my-health"];

// 하단 5탭 공통 틀. ▷ 버튼은 개발용 "데모 상황 고르기"와 교육용 시연 모드 진입점이다.
export default function MainLayout() {
  const nav = useNavigate();
  const { pathname } = useLocation();
  const { assessment, setAssessment, live, restricted } = useApp();
  const { list, read } = useNotifications();
  const unread = list.filter((n) => !read.includes(n.id)).length;
  const [sheet, setSheet] = useState(false);

  return (
    <div className="phone">
      <TopBar
        right={
          <>
            <button className="icon-btn badge-wrap" aria-label={`알림 ${unread}개 안 읽음`} onClick={() => nav("/notifications")}>
              🔔{unread > 0 && <span className="badge">{unread}</span>}
            </button>
            <button className="icon-btn" aria-label="설정" onClick={() => nav("/settings")}>⚙</button>
            <button className="icon-btn" aria-label="데모 상황" onClick={() => setSheet(true)}>▷</button>
          </>
        }
      />
      {/* 뉴트로 테마는 챌린지 탭 화면에만 (설계서 v0.3 5.8, retro.css) */}
      <div className={`content with-nav${pathname.startsWith("/challenges") ? " retro" : ""}`}>
        {/* 동의·혈압 안전 제한을 확인하지 못했을 때: 화면 가드에 가려지지 않게 모든 화면 위에 (SR-035) */}
        <SyncStatusNotice />
        {bannerTabs.includes(pathname) && !restricted && <NotiBanner />}
        {/* 나중에 받는 화면(App.tsx lazy)을 받는 동안 위 막대·아래 탭은 그대로 둔다 */}
        <Suspense fallback={<ScreenLoading />}><Outlet /></Suspense>
      </div>
      <BottomNav />

      {sheet && (
        <div className="sheet-bg" onClick={() => setSheet(false)}>
          <div className="sheet" onClick={(e) => e.stopPropagation()}>
            <h2>데모 상황 고르기 (개발용)</h2>
            <div className="choices">
              {/* 서버 모드에서는 판정을 서버가 하므로 화면만 바꾸는 데모 상황은 숨긴다 */}
              {!live && scenarios.map((s) => (
                <button key={s.label} className="choice" onClick={() => { setAssessment(s.patch(assessment)); setSheet(false); nav("/today"); }}>
                  {s.label}
                </button>
              ))}
              <button className="choice on" onClick={() => { setSheet(false); nav("/demo"); }}>교육용 AI 예측 시연 모드로 →</button>
              <button className="ghost" onClick={() => { setSheet(false); nav("/signup"); }}>초기 평가 다시 하기</button>
              <button className="link" onClick={() => setSheet(false)}>닫기</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
