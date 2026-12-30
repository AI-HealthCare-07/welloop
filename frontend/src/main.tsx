import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, MemoryRouter } from "react-router-dom";
import App from "./App";
import { AppStateProvider } from "./state/AppState";
import "./styles.css";
import "./retro.css";
import { applyFontScale, initialFontScale } from "./logic/fontScale";

// 서버 모드는 로그인 전이라 기본 '크게'. 로그인하면 hydrate가 계정 값(users.font_size)으로 바꾼다
applyFontScale(initialFontScale());

// 나중에 받는 화면(App.tsx lazy)은 배포마다 파일 이름이 바뀌고 옛 파일은 지워진다. 배포 전부터 열려 있던 탭에서
// 그 화면에 들어가면 옛 파일을 못 받아 앱 전체가 빈 화면이 되므로, 새로고침해 새 파일을 받는다.
// 새로고침한 뒤에도 못 받으면 10초 안에는 다시 하지 않아 새로고침이 반복되지 않게 한다 (#290 명석·은지님 리뷰)
window.addEventListener("vite:preloadError", (e) => {
  try {
    const last = Number(sessionStorage.getItem("welloop-reloaded-at") ?? 0);
    if (Date.now() - last < 10_000) return;
    sessionStorage.setItem("welloop-reloaded-at", String(Date.now()));
  } catch {
    return; // 저장소를 못 쓰면 반복을 막을 수 없어 새로고침하지 않는다
  }
  e.preventDefault();
  window.location.reload();
});

// 공유용 정적 빌드(VITE_ROUTER=memory)는 주소 경로를 쓸 수 없는 곳에서 열리므로 메모리 라우터를 쓴다.
const Router = import.meta.env.VITE_ROUTER === "memory" ? MemoryRouter : BrowserRouter;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Router>
      <AppStateProvider>
        <App />
      </AppStateProvider>
    </Router>
  </StrictMode>,
);
