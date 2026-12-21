// LDL-C 값 예측 (탐색 후보 ldl-forecast-v0.1.1-candidate, #172 · 범위는 v0.1.1) — 브라우저에서 계산한다. demoPredict.ts와 같은 방식.
// 원본: ai_worker/risk_model/ldl_forecast.py의 forecast(). 계수·범위는 src/data/ldl_forecast_candidate_v0.1.json
// (ai_worker/risk_model/artifacts/ 같은 이름 파일 사본). 파이썬과 같은 값인지는 scripts/check_ldl_forecast.mjs로 확인한다.
//
// 예측 LDL-C(h년 뒤) = 절편 + Σ 계수 × [출발 LDL, 나이, h, 단계 원-핫, 각 입력 × h]
// 범위 = 예측 + 교차검증 오차 10~90번째 (나와 같은 조건 10명 중 8명이 들어오는 범위, 검증된 개인 예측구간 아님).
//   v0.1.1: 오차 분위를 경과 연수와 출발 LDL-C의 1차식(band_plane)으로 둔다. 경과 연수만 쓰면 출발 LDL-C 130 이상에서
//   10명 중 7명만 들어와 좁았다(2026-12-11 점검). 출발 LDL-C가 높을수록 범위가 넓다.
// "160 넘을 가능성"은 같은 오차 범위를 정규분포로 보고 계산한 추정이다(학습 오차가 대체로 좌우 대칭).
//
// 이전 검사가 있을 때 (2026-12-21, ldl-forecast-v0.3.1-candidate): 지난 검사 LDL-C 평균(최근 3개까지)을 입력에 더한 판을 쓴다.
//   원본: ai_worker/risk_model/ldl_forecast_usual.py의 forecast(band="band_single"). 계수는 src/data/ldl_forecast_prior_candidate_v0.3.1.json.
//   한 번 잰 값의 흔들림을 지난 값으로 걸러 3년 변화량 설명력이 오른다(교차검증 R² 0.03 → 0.15). 교차검증만 했고 홀드아웃 평가는 없다.
//   입력은 검사 값뿐이다. 체중·생활 기록은 넣지 않는다(DR-031). 이전 검사가 없거나 조건 밖이면 v0.1.1 그대로.
import model from "../data/ldl_forecast_candidate_v0.1.json";
import priorModel from "../data/ldl_forecast_prior_candidate_v0.3.1.json";
import type { Stage } from "./demoPredict";

export type ForecastRow = { age: number; ldl: number; lo: number; hi: number };

const STAGES = ["early", "late", "post"] as const;
const Z90 = 2 * 1.2815515655446004; // 표준정규 10~90번째 폭
export const FORECAST_VERSION: string = model.version;
export const FORECAST_YEARS = 3; // 화면에 보이는 기간: LDL-C 검사일부터 3년 (채택 권고안 #178, 3년 확률 모델과 같은 기간·기준점)
export const CUT = 160; // 기존 상담 안내 기준

/** 예측을 낼 수 있는 입력인지 (학습 범위: 검사 당시 만 42~56세, LDL-C 25 이상 160 미만, 폐경 단계 판정됨) */
export function canForecast(age: number | null, stage: Stage | null, ldl: number | null): boolean {
  const [a0, a1] = model.applicability.start_age;
  return age != null && ldl != null && stage != null && stage !== "unknown" && age >= a0 && age <= a1 && ldl >= 25 && ldl < 160;
}

/** 1~years년 뒤 예측(반올림 전 값). 끝 나이는 학습 범위(만 59세)까지만. */
function raw(age: number, stage: Stage, ldl: number, years: number) {
  const st = STAGES.map((s) => (stage === s ? 1 : 0));
  const [y0, y1] = model.applicability.years;
  const out: { age: number; mid: number; lo: number; hi: number }[] = [];
  for (let h = y0; h <= Math.min(y1, years); h++) {
    if (age + h > model.applicability.end_age_max) break;
    const x = [ldl, age, h, ...st, ldl * h, age * h, ...st.map((s) => s * h)];
    const mid = model.intercept + model.coef.reduce((acc, c, i) => acc + c * x[i], 0);
    const { lo, hi } = model.band_plane;
    out.push({ age: age + h, mid, lo: mid + lo.intercept + lo.slope_h * h + lo.slope_ldl * ldl, hi: mid + hi.intercept + hi.slope_h * h + hi.slope_ldl * ldl });
  }
  return out;
}

export const FORECAST_PRIOR_VERSION: string = priorModel.version;
/** 이전 검사로 치는 범위: 이번 검사 0.5~6년 전, 가장 최근 3개까지 (학습과 같은 규칙) */
export const PRIOR_GAP_YEARS: [number, number] = [0.5, 6];
export const PRIOR_MAX = 3;
export type PriorLdl = { mean: number; n: number };

/** 지난 검사 LDL-C 평균과 개수. 이번 검사 0.5~6년 전 기록 중 최근 3개까지. 없으면 null.
 *  중성지방이 400 미만으로 확인된 검사만 쓴다(모름·400 이상 제외): 그런 검사의 LDL-C는 계산식 값이라 믿기 어렵고,
 *  B 분기와 같은 정책이다 (#262 태은님 리뷰) */
export function priorLdl(history: { ldl: number | null; exam_date: string | null; tg_status?: string }[], examDate: string | null): PriorLdl | null {
  if (!examDate) return null;
  const t = Date.parse(examDate);
  const v = history
    .filter((c): c is { ldl: number; exam_date: string; tg_status: string } => c.ldl != null && !!c.exam_date && c.tg_status === "LT_400")
    .map((c) => ({ ldl: c.ldl, gap: (t - Date.parse(c.exam_date)) / (365.25 * 86400000) }))
    .filter((c) => c.gap >= PRIOR_GAP_YEARS[0] && c.gap <= PRIOR_GAP_YEARS[1])
    .sort((a, b) => a.gap - b.gap)
    .slice(0, PRIOR_MAX);
  return v.length ? { mean: v.reduce((a, c) => a + c.ldl, 0) / v.length, n: v.length } : null;
}

/** 이전 평균이 이번 값과 너무 다르면(학습 자료의 1~99번째 밖) 이전 검사 판을 쓰지 않는다 */
export function canUsePrior(ldl: number, prior: PriorLdl | null): prior is PriorLdl {
  if (!prior) return false;
  const [d0, d1] = priorModel.applicability.prior_minus_ldl_p1_p99;
  return prior.mean - ldl >= d0 && prior.mean - ldl <= d1;
}

/** 이전 검사 평균을 더한 화면용 예측 곡선. 파이썬 ldl_forecast_usual.forecast(band="band_single")와 같은 반올림 값.
 *  범위는 한 번 측정값 기준(band_single): 화면에 찍는 점이 한 번 잰 검사 값이라서다 */
export function forecastLdlPrior(age: number, stage: Stage, ldl: number, prior: number, years = FORECAST_YEARS): ForecastRow[] {
  const m = priorModel;
  const st = STAGES.map((s) => (stage === s ? 1 : 0));
  const out: ForecastRow[] = [];
  for (let h = m.applicability.years[0]; h <= Math.min(m.applicability.years[1], years); h++) {
    if (age + h > m.applicability.end_age_max) break;
    const x = [ldl, age, h, ...st, ldl * h, age * h, ...st.map((s) => s * h), prior, prior * h];
    const mid = m.intercept + m.coef.reduce((acc, c, i) => acc + c * x[i], 0);
    const { lo, hi } = m.band_single;
    out.push({ age: age + h, ldl: Math.round(mid), lo: Math.round(mid + lo.intercept + lo.slope_h * h + lo.slope_ldl * ldl), hi: Math.round(mid + hi.intercept + hi.slope_h * h + hi.slope_ldl * ldl) });
  }
  return out;
}

/** 화면용 예측 곡선. 파이썬 forecast()와 같은 반올림 값 */
export function forecastLdl(age: number, stage: Stage, ldl: number, years = FORECAST_YEARS): ForecastRow[] {
  return raw(age, stage, ldl, years).map((r) => ({ age: r.age, ldl: Math.round(r.mid), lo: Math.round(r.lo), hi: Math.round(r.hi) }));
}

/** 표준정규 누적분포 (Abramowitz–Stegun 7.1.26, 오차 1.5e-7) */
export function normCdf(z: number): number {
  const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
  const e = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-(z * z) / 2);
  return z >= 0 ? (1 + e) / 2 : (1 - e) / 2;
}

/** (화면 미사용, #178 병행 규칙 1 — 값 예측 확률은 쓰지 않는다. 파이썬 일치 검사용으로만 남김) 해마다 160 이상일 가능성(추정, 0~1). 오차 10~90번째 범위를 정규분포로 본다 */
export function over160ByYear(age: number, stage: Stage, ldl: number, years = FORECAST_YEARS): number[] {
  return raw(age, stage, ldl, years).map((r) => 1 - normCdf((CUT - (r.lo + r.hi) / 2) / ((r.hi - r.lo) / Z90)));
}
