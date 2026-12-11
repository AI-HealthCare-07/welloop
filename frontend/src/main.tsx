import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, MemoryRouter } from "react-router-dom";
import App from "./App";
import { AppStateProvider } from "./state/AppState";
import "./styles.css";
import "./retro.css";
import { applyFontScale, loadFontScale } from "./logic/fontScale";

applyFontScale(loadFontScale());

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
