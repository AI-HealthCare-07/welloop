import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 백엔드(FastAPI)는 /api 로 프록시한다. VITE_USE_MOCK=false 일 때만 실제 호출.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // localhost는 Node 17+에서 ::1로 풀리는데 Windows Docker는 IPv6 전달이 불안정해 ECONNRESET이 난다
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
