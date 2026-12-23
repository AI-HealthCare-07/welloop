// 체중·허리둘레(25~28), 가정혈압(28-1~28-4), 혈압 안전 제한(SR-035) + 화면 타입 매퍼.
import { http } from "./client";
import type { BpHoldDto, BpLog, BpLogRequest, BpLogSaved, BpTimingDto, HealthLog, Page, SleepLogDto, SleepLogRequest } from "./types";
import type { BpHold, BpTiming, PracticeLogs, SleepEntry } from "../types";
import { toKey } from "../logic/dates";

/** 목록 API는 한 번에 100건까지라(SizeQ le=100) 끝까지 이어 받는다. 너무 많으면 2,000건에서 멈춘다.
 *  내 건강 그래프가 1년까지 보여 주므로 100건만 받으면 오래된 기록이 "기록 없음"처럼 비어 보인다 (#271 시윤 리뷰) */
async function allPages<T>(path: string, fromDate?: string): Promise<Page<T>> {
  const size = 100;
  const items: T[] = [];
  let total = 0;
  for (let page = 1; page <= 20; page++) {
    const r = await http.get<Page<T>>(path, { page, size, from_date: fromDate });
    items.push(...r.items);
    total = r.total;
    if (r.items.length < size || items.length >= total) break;
  }
  return { items, total, page: 1, size: items.length };
}

/** fromDate(YYYY-MM-DD)를 주면 그날부터, 없으면 전체 */
export const listHealthLogs = (fromDate?: string) => allPages<HealthLog>("/health-logs", fromDate);
export const createHealthLog = (body: { log_date: string; weight?: number | null; waist_size?: number | null; confirm_extreme_value?: boolean }) =>
  http.post<HealthLog>("/health-logs", body);

// 수면·기상 시간 (28-5·28-6): 같은 날(일어난 날) 줄이 있으면 서버가 보낸 시각만 채운다
export const listSleepLogs = () => http.get<Page<SleepLogDto>>("/sleep-logs", { size: 31 });
export const saveSleepLog = (body: SleepLogRequest) => http.post<SleepLogDto>("/sleep-logs", body);
export const deleteSleepLog = (logDate: string) => http.del(`/sleep-logs/${logDate}`);
export const sleepEntryFromDto = (d: SleepLogDto): SleepEntry => ({ slept_at: d.slept_at, woke_at: d.woke_at });
export const sleepFromServer = (items: SleepLogDto[]): Record<string, SleepEntry> =>
  Object.fromEntries(items.map((d) => [d.log_date, sleepEntryFromDto(d)]));

export const listBpLogs = (fromDate?: string) => allPages<BpLog>("/blood-pressure-logs", fromDate);
export const createBpLog = (body: BpLogRequest) => http.post<BpLogSaved>("/blood-pressure-logs", body);

// 기록 관리 목록: 기간 제한 없이 열람·정정하도록 페이지 단위로 받는다 (25·28-2, 최근 측정순, size ≤ 100)
export const listHealthLogsPage = (page: number, size: number) => http.get<Page<HealthLog>>("/health-logs", { page, size });
export const listBpLogsPage = (page: number, size: number) => http.get<Page<BpLog>>("/blood-pressure-logs", { page, size });

// 본인 기록 정정·삭제: 제한 계정(REQ-AUTH-004)도 정보주체 권리로 열람·정정·삭제는 계속 할 수 있다 (SR-037)
// 혈압 정정은 새 측정이 아니다: 측정 시점 분류·재측정 여부·증상은 보내지 않고, 시점은 서버가 정정 일시로 정한다 (REQ-LOG-005, SR-035)
export const updateHealthLog = (id: number, body: { log_date?: string; weight?: number | null; waist_size?: number | null; confirm_extreme_value?: boolean }) =>
  http.patch<HealthLog>(`/health-logs/${id}`, body);
export const updateBpLog = (id: number, body: { measured_at?: string; pressure_systolic?: number; pressure_diastolic?: number; confirm_extreme_value?: boolean }) =>
  http.patch<BpLogSaved>(`/blood-pressure-logs/${id}`, body);
export const deleteHealthLog = (id: number) => http.del(`/health-logs/${id}`);
export const deleteBpLog = (id: number) => http.del(`/blood-pressure-logs/${id}`);

export const getHold =() => http.get<BpHoldDto>("/safety/hold");
/** 응급 의심 증상을 고른 즉시 응급 제한 (28-4-3). 기록 저장과 관계없다 */
export const reportEmergencySymptom = (source: "BP_LOG" | "EXERCISE_LOG") => http.post<BpHoldDto>("/safety/emergency-symptom", { source });
export const resumeConfirm = () => http.post<BpHoldDto & { cleared_count: number }>("/safety/hold/resume-confirm", { confirmed: true });

export const TIMING_TO_DTO: Record<BpTiming, BpTimingDto> = { NOW: "JUST_NOW", TODAY: "TODAY", DAYS_1_2: "ONE_TWO_DAYS_AGO", DAYS_3_PLUS: "THREE_PLUS_DAYS_AGO" };
const TIMING_FROM_DTO: Record<BpTimingDto, BpTiming> = { JUST_NOW: "NOW", TODAY: "TODAY", ONE_TWO_DAYS_AGO: "DAYS_1_2", THREE_PLUS_DAYS_AGO: "DAYS_3_PLUS" };

/** 측정일(YYYY-MM-DD) + 시점 → measured_at. 지난 날 기록은 그날 정오로 둔다(시각을 받지 않음). */
export function measuredAt(day: string, timing: BpTiming): string {
  if (timing === "NOW" || timing === "TODAY") return new Date().toISOString();
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d, 12, 0, 0).toISOString();
}

export const holdFromDto = (h: BpHoldDto | null): BpHold | null =>
  h?.held && h.reason ? { reason: h.reason, since: h.since ? toKey(new Date(h.since)) : toKey(new Date()) } : null;

/** 서버 기록 → 화면 logs 조각(homeBp·homeBpAll·bpTiming·waistLog·weightLog).
 *  homeBp는 같은 날 마지막 측정(안전·알림용), homeBpAll은 같은 날 측정 전부(그래프·주간 평균용, #275 후속). */
export function logsFromServer(bp: BpLog[], health: HealthLog[]): Pick<PracticeLogs, "homeBp" | "homeBpAll" | "bpTiming" | "waistLog" | "weightLog"> {
  const homeBp: NonNullable<PracticeLogs["homeBp"]> = {};
  const homeBpAll: NonNullable<PracticeLogs["homeBpAll"]> = {};
  const bpTiming: NonNullable<PracticeLogs["bpTiming"]> = {};
  for (const r of [...bp].sort((x, y) => x.measured_at.localeCompare(y.measured_at))) {
    const at = new Date(r.measured_at);
    const k = toKey(at);
    const reading = { sbp: r.pressure_systolic, dbp: r.pressure_diastolic, at: r.measure_timing === "JUST_NOW" ? at.toTimeString().slice(0, 5) : "", remeasure: r.is_remeasure };
    homeBp[k] = reading;
    (homeBpAll[k] ??= []).push(reading);
    bpTiming[k] = TIMING_FROM_DTO[r.measure_timing];
  }
  const waistLog: Record<string, number> = {};
  const weightLog: Record<string, number> = {};
  for (const h of [...health].sort((x, y) => x.log_date.localeCompare(y.log_date) || x.health_log_id - y.health_log_id)) {
    if (h.waist_size != null) waistLog[h.log_date] = h.waist_size;
    if (h.weight != null) weightLog[h.log_date] = h.weight;
  }
  return { homeBp, homeBpAll, bpTiming, waistLog, weightLog };
}
