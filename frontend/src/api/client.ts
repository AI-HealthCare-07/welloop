// API 명세서 v0.2(#50) 엔드포인트와 1:1로 맞춘다. 지금은 가짜 데이터를 돌려주고,
// 백엔드가 준비된 엔드포인트부터 USE_MOCK=false 로 바꿔 연결한다.
import { records, weeklyRates, bpSeries } from "../mocks/data";

const USE_MOCK = import.meta.env.VITE_USE_MOCK !== "false";

async function get<T>(path: string, mock: T): Promise<T> {
  if (USE_MOCK) return structuredClone(mock);
  const res = await fetch(`/api/v1${path}`, { credentials: "include" });
  if (!res.ok) throw new Error(`${path} ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  recordsSummary: () => get("/health-logs/summary", records),
  weeklyChallengeRates: () => get("/challenges/weekly-results", weeklyRates),
  bloodPressure: () => get("/blood-pressure-logs?days=14", bpSeries),
};
