// API 명세서 v0.2(#50) 엔드포인트 경로에 맞춘다. 지금은 가짜 데이터를 돌려주고,
// 백엔드가 준비된 엔드포인트부터 VITE_USE_MOCK=false 로 바꿔 연결한다.
// 응답 모양은 명세서 확정본에 맞춰 화면 쪽 변환을 붙여야 한다 (TODO 승환·태은).
import { bpSeries, records, weeklyRates } from "../mocks/data";

const USE_MOCK = import.meta.env.VITE_USE_MOCK !== "false";

async function request<T>(method: "GET" | "POST" | "PATCH" | "DELETE", path: string, mock: T, body?: unknown): Promise<T> {
  if (USE_MOCK) return structuredClone(mock);
  const res = await fetch(`/api/v1${path}`, {
    method,
    credentials: "include",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined, // 비밀번호(로그인·PDF)는 본문으로만 보낸다
  });
  if (!res.ok) throw new Error(`${method} ${path} ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  // 4.7 대시보드
  recordsSummary: () => request("GET", "/dashboard", records),
  weeklyChallengeRates: () => request("GET", "/challenges/active", weeklyRates),
  bloodPressure: () => request("GET", "/blood-pressure-logs", bpSeries),
  // 인증 (REQ-AUTH)
  login: (email: string, password: string) => request("POST", "/auth/login", { ok: true }, { email, password }),
  oauth: (provider: string) => request("POST", `/auth/oauth/${provider}`, { ok: true }),
  // 검진 결과 (REQ-ASMT-008·009)
  checkupOcr: (file_id: string, pdf_password?: string) => request("POST", "/checkups/ocr-extract", null, { file_id, pdf_password }),
  saveCheckup: (body: unknown) => request("POST", "/checkups", { ok: true }, body),
  // 챌린지
  recommendations: () => request("GET", "/challenges/recommendations", []),
  startChallenge: (code: string) => request("POST", "/challenges/active", { ok: true }, { challenge_code: code }),
  gamification: () => request("GET", "/gamification/summary", {}),
  // 알림·리포트
  notifications: () => request("GET", "/notifications", []),
  notificationSettings: () => request("GET", "/users/me/notification-settings", {}),
  reports: () => request("GET", "/reports", []),
};
