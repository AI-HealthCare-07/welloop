// LDL-C 값 예측 (탐색 후보 ldl-forecast-v0.1.1-candidate, #172 · 범위는 v0.1.1) — 브라우저에서 계산한다. demoPredict.ts와 같은 방식.
// 원본: ai_worker/risk_model/ldl_forecast.py의 forecast(). 계수·범위는 src/data/ldl_forecast_candidate_v0.1.json
// (ai_worker/risk_model/artifacts/ 같은 이름 파일 사본). 파이썬과 같은 값인지는 scripts/check_ldl_forecast.mjs로 확인한다.
//
// 예측 LDL-C(h년 뒤) = 절편 + Σ 계수 × [출발 LDL, 나이, h, 단계 원-핫, 각 입력 × h]
// 범위 = 예측 + 교차검증 오차 10~90번째 (나와 같은 조건 10명 중 8명이 들어오는 범위, 검증된 개인 예측구간 아님).
//   v0.1.1: 오차 분위를 경과 연수와 출발 LDL-C의 1차식(band_plane)으로 둔다. 경과 연수만 쓰면 출발 LDL-C 130 이상에서
//   10명 중 7명만 들어와 좁았다(2026-12-11 점검). 출발 LDL-C가 높을수록 범위가 넓다.
// "160 넘을 가능성"은 같은 오차 범위를 정규분포로 보고 계산한 추정이다(학습 오차가 대체로 좌우 대칭).
import model from "../data/ldl_forecast_candidate_v0.1.json";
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
  const [y0, y1] = model.applicability.years;
  const out: { age: number; mid: number; lo: number; hi: number }[] = [];
  for (let h = y0; h <= Math.min(y1, years); h++) {
    if (age + h > model.applicability.end_age_max) break;
    out.push({ age: age + h, ...at(age, stage, ldl, h) });
  }
  return out;
}

/** h년 뒤 한 시점의 예측(반올림 전). h는 소수도 된다(모델이 경과 연수의 1차식이라 사이 값을 그대로 계산) */
function at(age: number, stage: Stage, ldl: number, h: number) {
  const st = STAGES.map((s) => (stage === s ? 1 : 0));
  const x = [ldl, age, h, ...st, ldl * h, age * h, ...st.map((s) => s * h)];
  const mid = model.intercept + model.coef.reduce((acc, c, i) => acc + c * x[i], 0);
  const { lo, hi } = model.band_plane;
  return { mid, lo: mid + lo.intercept + lo.slope_h * h + lo.slope_ldl * ldl, hi: mid + hi.intercept + hi.slope_h * h + hi.slope_ldl * ldl };
}

export type PastCheck = {
  /** 지난 검사일·값 */
  prevDate: string; prevLdl: number;
  /** 지난 검사부터 이번 검사까지 지난 해 (소수 1자리) */
  years: number;
  /** 지난 검사 값으로 그려 본 이번 시점의 평균 흐름·참고 범위 (반올림) */
  mid: number; lo: number; hi: number;
  /** 이번 검사 값과, 그 값이 참고 범위 안인지 */
  actual: number; inside: boolean;
};

/** 지난 검사 값으로 다시 계산할 수 있는 검사 간격(년). 화면 그래프와 같은 1~3년만 받는다(FORECAST_YEARS, DR-031).
 *  모델 학습 쌍은 0.5~8년 간격이지만, 화면이 보여 주는 기간 밖은 쓰지 않는다 (#261 시윤님 리뷰 3).
 *  해마다 받는 검진 날짜가 조금씩 어긋나므로 양 끝에 한 달 여유를 둔다(11~37개월). 여유가 없으면 정확히 1년 뒤 검사도 윤년 계산으로 빠진다 */
const PAST_CHECK_SLACK = 1 / 12;
export const PAST_CHECK_YEARS: [number, number] = [1 - PAST_CHECK_SLACK, FORECAST_YEARS + PAST_CHECK_SLACK];

/**
 * 지난 검사 값으로 다시 계산한 참고 범위와 이번 검사 값 (2026-12-21).
 * 새 검사를 넣었을 때, 지난 검사 시점의 값으로 같은 모델(ldl-forecast)을 지금 다시 계산해 이번 값과 나란히 보여 준다.
 * - 그때 사용자에게 보여 준 예측이 아니다(저장된 예측은 없다). 그래서 "예측이 맞았는지 확인"이나 모델 정확도의 근거로 쓰지 않는다 (#261 시윤님 리뷰 2).
 * - 지난 검사도 지금과 같은 적용 조건을 지켜야 한다: 중성지방 400 미만으로 확인된 검사만(모름·400 이상은 제외, 통합 모델 B 분기와 같은 정책).
 * - 모델을 다시 학습하거나 고치지 않는다(DR-024). 같은 계수로 지난 시점부터 다시 계산만 한다.
 * - 폐경 단계는 지난 검사 때 값을 모르므로 지금 단계를 쓴다. 단계에 따른 차이는 3 mg/dL 안이다(계수 기준).
 * - 학습 범위 밖(지난 검사 때 만 42~56세·LDL-C 25~159가 아님, 이번 검사 때 만 59세 초과, 간격이 범위 밖)이면 null.
 * @param prevAge 지난 검사 당시 만 나이, curAge 이번 검사 당시 만 나이
 */
export function pastForecastCheck(
  prev: { ldl: number | null; exam_date: string | null; tg_status?: string }, prevAge: number | null,
  cur: { ldl: number | null; exam_date: string | null }, curAge: number | null,
  stage: Stage | null,
): PastCheck | null {
  if (prev.ldl == null || cur.ldl == null || !prev.exam_date || !cur.exam_date || curAge == null) return null;
  if (prev.tg_status !== "LT_400") return null;
  if (!canForecast(prevAge, stage, prev.ldl) || curAge > model.applicability.end_age_max) return null;
  const h = (Date.parse(cur.exam_date) - Date.parse(prev.exam_date)) / (365.25 * 86400000);
  if (!(h >= PAST_CHECK_YEARS[0] && h <= PAST_CHECK_YEARS[1])) return null;
  const r = at(prevAge!, stage!, prev.ldl, h);
  const lo = Math.round(r.lo), hi = Math.round(r.hi);
  return { prevDate: prev.exam_date, prevLdl: prev.ldl, years: Math.round(h * 10) / 10, mid: Math.round(r.mid), lo, hi, actual: cur.ldl, inside: cur.ldl >= lo && cur.ldl <= hi };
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
