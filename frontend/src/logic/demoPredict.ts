// 교육용 시연 추론 (REQ-PRED-014, #92 제안) — 브라우저에서 계산한다. 서버·실제 계정 데이터를 쓰지 않는다.
// 원본: ai_worker/demo/predict.py (통합 후보 unified-pct-v0.1-candidate, PR #94 커밋 7f34ad8).
// 계수와 백분위 표는 src/data/*.json으로 옮겼다. #94가 바뀌면 두 JSON을 다시 옮긴다.
// 파이썬 모듈과 같은 입력이면 같은 결과가 나와야 한다 (scripts/check_demo_predict.mjs로 확인).
import model from "../data/unified_pct_candidate_v0.1.json";
import pctTables from "../data/ldl_pct_by_age_v1.json";

export type Stage = "pre" | "early" | "late" | "post" | "unknown";
export type Method = "direct" | "friedewald" | "unknown";
export type TgStatus = "lt400" | "ge400" | "unknown";
export type Branch = "A" | "B" | "C";

export interface DemoInput {
  age: number; // LDL-C 검사 당시 만 나이
  stage: Stage;
  ldl: number | null; // mg/dL
  ldlMethod?: Method;
  tgStatus?: TgStatus;
  diagnosed?: boolean; // 고LDL콜레스테롤혈증 진단
  onLipidDrug?: boolean; // 지질강하제 현재 복용
  menstrualConfounder?: boolean; // Q0 월경 기반 분류 제한 조건 해당
}

export interface Percentile {
  rank: number | "<5" | ">95";
  label: string;
  table: "direct" | "friedewald";
}

export interface DemoResult {
  modelVersion: string;
  labels: string[];
  branch: Branch;
  reasons: { code: string; message: string }[];
  horizonYears: number;
  outcome: string;
  probability: number | null;
  contributions: { baselineProbability: number; items: { feature: string; value: number }[] } | null;
  ldlPercentile: Percentile | null;
  notes: string[];
}

// REQ-PRED-014 (#92 머지본, e76a25d)의 고정 표시
export const FIXED_LABELS = [
  "가상 데이터 · 교육용 · 예방 효과 아님",
  "검증되지 않은 연구용 모델",
  "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
];
export const STAGE_KO: Record<Stage, string> = {
  pre: "폐경 전",
  early: "이행기 초기",
  late: "이행기 후기",
  post: "폐경 후",
  unknown: "판정 불가",
};
/** 국건영 이용지침 제8조 7호: 결과물 공표 시 출처 표기 */
export const pctCitation: string = pctTables.citation;
const PCT_FLOOR = 1.0;
const PCT_CEIL = 99.0; // 표는 2~98 백분위만 저장, 밖은 1·99로 묶는다
const LDL_MIN = 25;
const LDL_MAX_EXCL = 160;
const [AGE_LO, AGE_HI] = model.train.age_range;

const REASONS: Record<string, string> = {
  diagnosed_or_medicated: "고LDL콜레스테롤혈증 진단 또는 지질강하제 복용 중이라 신규 발생 예측을 하지 않아요",
  ldl_ge_160: "LDL-C가 160 mg/dL 이상이라 신규 발생 예측 대상이 아니에요",
  tg_ge_400: "중성지방이 400 mg/dL 이상이라 LDL-C 값을 그대로 쓰기 어려워요",
  menstrual_confounder: "월경 기반 분류에 영향을 주는 조건이 있어 폐경 단계를 판정할 수 없어요",
  stage_unknown: "폐경 단계를 판정할 수 없어요",
  age_out_of_range: `검사 당시 나이가 모델 학습 범위(만 ${AGE_LO}~${AGE_HI}세) 밖이에요`,
  ldl_out_of_range: "LDL-C가 모델 학습 범위(25 mg/dL 이상) 밖이에요",
  ldl_missing: "LDL-C 검사 결과가 없어 예측하지 않아요",
};

/** 표준정규 분위수 (Acklam 근사, 상대오차 약 1e-9). 파이썬 statistics.NormalDist().inv_cdf와 같은 값을 낸다. */
export function normInv(p: number): number {
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239];
  const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
  const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
  const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
  const lo = 0.02425;
  if (p < lo) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (p > 1 - lo) {
    const q = Math.sqrt(-2 * Math.log(1 - p));
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  const q = p - 0.5;
  const r = q * q;
  return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}

/** 같은 나이 한국 여성 분포에서의 백분위(1~99)와 쓴 표. 나이가 40~59 밖이면 null. 모르는 측정 방법은 직접값 표. */
export function ldlPercentile(ldl: number, age: number, method: Method = "unknown"): { pct: number; table: "direct" | "friedewald" } | null {
  if (age < 40 || age > 59) return null;
  const table = method === "friedewald" ? "friedewald" : "direct";
  const cuts: number[] = (pctTables[table] as Record<string, number[]>)[String(age)];
  const qs: number[] = pctTables.percentiles;
  if (ldl < cuts[0]) return { pct: PCT_FLOOR, table };
  if (ldl > cuts[cuts.length - 1]) return { pct: PCT_CEIL, table };
  for (let i = 1; i < cuts.length; i++) {
    if (ldl <= cuts[i]) {
      const lo = cuts[i - 1], hi = cuts[i];
      const frac = hi === lo ? 0 : (ldl - lo) / (hi - lo);
      return { pct: qs[i - 1] + frac * (qs[i] - qs[i - 1]), table };
    }
  }
  return { pct: PCT_CEIL, table };
}

/** 화면 표시용: 5 단위, 5 미만·95 초과는 묶는다. "상위 ○%"·"위험군" 같은 표현은 쓰지 않는다. */
export function percentileDisplay(pct: number, table: "direct" | "friedewald"): Percentile {
  if (pct < 5) return { rank: "<5", label: "같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 앞쪽 5명 안", table };
  if (pct > 95) return { rank: ">95", label: "같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 뒤쪽 5명 안", table };
  const rank = Math.round(pct / 5) * 5;
  return { rank, label: `같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 ${rank}번째쯤`, table };
}

export function judge(inp: DemoInput): { branch: Branch; codes: string[] } {
  const codes: string[] = [];
  if (inp.diagnosed || inp.onLipidDrug) codes.push("diagnosed_or_medicated");
  if (inp.ldl != null && inp.ldl >= LDL_MAX_EXCL) codes.push("ldl_ge_160");
  if (inp.tgStatus === "ge400") codes.push("tg_ge_400");
  if (inp.menstrualConfounder) codes.push("menstrual_confounder");
  else if (inp.stage === "unknown") codes.push("stage_unknown");
  if (inp.age < AGE_LO || inp.age > AGE_HI) codes.push("age_out_of_range");
  if (inp.ldl != null && inp.ldl < LDL_MIN) codes.push("ldl_out_of_range");
  if (codes.length) return { branch: "C", codes };
  if (inp.ldl == null) return { branch: "A", codes: ["ldl_missing"] };
  return { branch: "B", codes: [] };
}

const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));
const round4 = (x: number) => Math.round(x * 1e4) / 1e4;

export function predictDemo(inp: DemoInput): DemoResult {
  const method = inp.ldlMethod ?? "unknown";
  const { branch, codes } = judge(inp);
  const notes: string[] = [];
  if (inp.ldl != null && method === "unknown") {
    notes.push("측정 방법을 몰라 직접 측정값 기준표로 백분위를 구했어요. 계산값이면 위치가 조금 높게 나올 수 있어요.");
  }
  const result: DemoResult = {
    modelVersion: model.version,
    labels: [...FIXED_LABELS],
    branch,
    reasons: codes.map((code) => ({ code, message: REASONS[code] })),
    horizonYears: 3,
    outcome: model.outcome,
    probability: null,
    contributions: null,
    ldlPercentile: null,
    notes,
  };
  const found = inp.ldl != null ? ldlPercentile(inp.ldl, inp.age, method) : null;
  if (found) result.ldlPercentile = percentileDisplay(found.pct, found.table);
  if (branch !== "B" || !found) return result;

  const z = normInv(found.pct / 100);
  const values: Record<string, number> = { z, age: inp.age, early: 0, late: 0, post: 0 };
  if (inp.stage === "early" || inp.stage === "late" || inp.stage === "post") values[inp.stage] = 1;
  // B 분기 입력에는 결측이 없어 학습 때의 중앙값 대치 단계는 값을 바꾸지 않는다.
  const phi = model.features.map((f, i) => model.coef[i] * ((values[f] - model.scaler_mean[i]) / model.scaler_scale[i]));
  const by = Object.fromEntries(model.features.map((f, i) => [f, phi[i]]));
  result.probability = round4(sigmoid(model.intercept + phi.reduce((s, v) => s + v, 0)));
  result.contributions = {
    baselineProbability: round4(sigmoid(model.intercept)),
    items: [
      { feature: "LDL-C 백분위", value: round4(by.z) },
      { feature: "나이", value: round4(by.age) },
      { feature: `폐경 단계 (${STAGE_KO[inp.stage]})`, value: round4(by.early + by.late + by.post) },
    ],
  };
  return result;
}

export interface Persona {
  key: string;
  title: string;
  story: string;
  data: DemoInput;
}

// ai_worker/demo/personas.py와 같은 가상 인물. 실제 기록을 복사하거나 바꾼 값이 아니다.
export const PERSONAS: Persona[] = [
  { key: "p44_pre_low", title: "가상 인물 1 · 44세 · 폐경 전", story: "LDL-C가 같은 나이 여성 가운데 중간보다 조금 낮은 가상 인물이에요.", data: { age: 44, stage: "pre", ldl: 105, ldlMethod: "direct", tgStatus: "lt400" } },
  { key: "p48_early_mid", title: "가상 인물 2 · 48세 · 이행기 초기", story: "LDL-C가 같은 나이 여성 가운데 위쪽에 있는 가상 인물이에요.", data: { age: 48, stage: "early", ldl: 138, ldlMethod: "direct", tgStatus: "lt400" } },
  { key: "p51_late_high", title: "가상 인물 3 · 51세 · 이행기 후기", story: "LDL-C가 160에 가까운 가상 인물이에요.", data: { age: 51, stage: "late", ldl: 152, ldlMethod: "direct", tgStatus: "lt400" } },
  { key: "p54_post_fried", title: "가상 인물 4 · 54세 · 폐경 후 (계산값)", story: "결과지의 LDL-C가 계산값인 가상 인물이에요. 계산값 기준표로 위치를 구해요.", data: { age: 54, stage: "post", ldl: 128, ldlMethod: "friedewald", tgStatus: "lt400" } },
  { key: "p47_early_noldl", title: "가상 인물 5 · 47세 · LDL-C 없음 (A)", story: "LDL-C 검사 결과가 없어 예측하지 않고 검진을 안내하는 예시예요.", data: { age: 47, stage: "early", ldl: null } },
  { key: "p50_late_ge160", title: "가상 인물 6 · 50세 · LDL-C 168 (C)", story: "LDL-C가 이미 160 이상이라 신규 발생 예측 대신 진료 상담을 안내하는 예시예요.", data: { age: 50, stage: "late", ldl: 168, ldlMethod: "direct", tgStatus: "lt400" } },
  { key: "p58_post_age", title: "가상 인물 7 · 58세 · 폐경 후 (C)", story: "나이가 모델 학습 범위 밖이라 예측하지 않는 예시예요. 같은 나이 여성 중 위치는 보여 줄 수 있어요.", data: { age: 58, stage: "post", ldl: 122, ldlMethod: "direct", tgStatus: "lt400" } },
];
