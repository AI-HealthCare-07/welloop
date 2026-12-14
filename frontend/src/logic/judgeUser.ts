// 본 흐름(내 결과 화면)의 통합 모델 적용 조건 판정 (REQ-PRED-001·002·005·007, DR-030, §2 분기표).
// 판정 규칙과 계산은 교육용 시연과 같은 logic/demoPredict.ts를 그대로 쓴다(모델 수식은 여기서 바꾸지 않는다).
// 여기서는 본인 평가값을 모델 입력으로 옮기는 일만 한다:
//   검사 당시 나이 = 생년월일 vs 검사일, 현재 폐경 단계 = Q0~Q2, TG 상태, 유효기간 2년, 진단·복약(모름 포함), 성별.
// 백엔드 판정(API) 연결 전 화면 확인용이다.
import type { Assessment, Profile } from "../types";
import { ageOn, fromKey, todayKey } from "./dates";
import { judge, predictDemo, type DemoResult, type Stage, type TgStatus as ModelTg } from "./demoPredict";

/**
 * 출시 스위치 (SR-040, REQ-PRED-006·009·013).
 * 현재 교육 프로젝트에서는 B 분기 사용자에게 예측 확률과 SHAP을 본 흐름에서 보여 준다(true).
 * 실제 출시 때는 false로 바꾼다. false면 내부 추론을 하지 않고 B 사용자도 일반 건강관리 안내만 본다.
 */
export const PREDICTION_ENABLED = true;

/** LDL-C 검사 유효기간 (검사일로부터 2년, 2026-12-08 팀 결정, TBD-005·DR-030). 재검사 권고 주기가 아니다. */
export const LDL_VALID_YEARS = 2;

export type UserReasonCode =
  | "SEX_NOT_FEMALE"
  | "DIAGNOSED"
  | "MEDICATED"
  | "DX_OR_MED_UNKNOWN"
  | "LDL_GE_160"
  | "LDL_TG_OVER_400"
  | "TG_UNKNOWN"
  | "MENSTRUAL_CONFOUNDER"
  | "STAGE_UNKNOWN"
  | "AGE_OUT_OF_RANGE"
  | "LDL_OUT_OF_RANGE"
  | "LDL_MISSING"
  | "LDL_EXPIRED";

export interface UserJudgment {
  branch: "A" | "B" | "C";
  reasons: UserReasonCode[];
  stage: Stage;
  /** 판정에 쓴 나이: 유효 LDL-C가 있으면 검사 당시 만 나이, 없으면 현재 만 나이(잠정) */
  age: number | null;
  ageBasis: "exam" | "current";
  examDate: string | null;
  expired: boolean;
  /** B이고 PREDICTION_ENABLED일 때만 채운다 */
  result: DemoResult | null;
  /** 추론 처리 오류 (REQ-PRED-012). 분기는 바꾸지 않는다 */
  failed: boolean;
  /** 서버 판정(VITE_USE_MOCK=false)일 때: reasons와 같은 순서의 서버 사유 문구 */
  reasonTexts?: string[];
  /** 서버 판정: B인데 서버가 예측을 제공하지 않음 (출시 모드, SR-040) */
  predictionDisabled?: boolean;
  /** 서버 판정: 처리 실패·예측 미제공 안내 문구 */
  serverNotices?: string[];
}

/** Q0~Q2 → 현재 폐경 단계 (§3.2 폐경 단계 확인 문항, REQ-ASMT-002·005). Q2는 Q1=3개월 미만일 때만 쓴다. */
export function stageFromAnswers(a: Pick<Assessment, "menstrual_confounder" | "last_period" | "cycle_change">): Stage {
  if (a.menstrual_confounder !== "NONE") return "unknown";
  switch (a.last_period) {
    case "3_12M": return "late";
    case "GE_12M": return "post";
    case "NONE_OR_UNKNOWN": return "unknown";
    default:
      return a.cycle_change === "NO_CHANGE" ? "pre" : a.cycle_change === "CHANGED" ? "early" : "unknown";
  }
}

const TG_MAP: Record<NonNullable<Assessment["checkup"]>["tg_status"], ModelTg> = { LT_400: "lt400", GE_400: "ge400", UNKNOWN: "unknown" };

/** 검사일로부터 2년이 지났는지 (오늘 기준) */
export function isExpired(examDate: string, today = todayKey()): boolean {
  const d = fromKey(examDate);
  d.setFullYear(d.getFullYear() + LDL_VALID_YEARS);
  return fromKey(today) > d;
}

/** 화면에서 쓰는 검사 만료 판단 (DR-030). 서버는 C 사유가 있으면 LDL_EXPIRED를 보내지 않아
 *  expired가 false로 올 수 있어 검사일로도 직접 본다 (#166 리뷰). 오늘 화면의 머리 알약·검사 결과 카드·계산 조건 목록이 모두 이 값을 쓴다 (#177) */
export function ldlExpired(serverExpired: boolean | undefined, examDate: string | null | undefined): boolean {
  return !!serverExpired || (!!examDate && isExpired(examDate));
}

const CODE_MAP: Record<string, UserReasonCode> = {
  ldl_ge_160: "LDL_GE_160",
  tg_ge_400: "LDL_TG_OVER_400",
  tg_unknown: "TG_UNKNOWN",
  menstrual_confounder: "MENSTRUAL_CONFOUNDER",
  stage_unknown: "STAGE_UNKNOWN",
  age_out_of_range: "AGE_OUT_OF_RANGE",
  ldl_out_of_range: "LDL_OUT_OF_RANGE",
  ldl_missing: "LDL_MISSING",
};

export function judgeUser(profile: Profile, a: Assessment, today = todayKey()): UserJudgment {
  const stage = stageFromAnswers(a);
  const c = a.checkup;
  const hasLdl = c?.ldl != null && !!c.exam_date && c.exam_date <= today;
  const expired = hasLdl && isExpired(c!.exam_date!, today);
  const validLdl = hasLdl && !expired;
  const birthOk = !!profile.birth_date;
  const ageBasis: UserJudgment["ageBasis"] = validLdl ? "exam" : "current";
  const age = !birthOk ? null : validLdl ? ageOn(profile.birth_date, fromKey(c!.exam_date!)) : ageOn(profile.birth_date, fromKey(today));

  // 진단·복약의 '예'는 demoPredict 규칙으로, '모름'은 미해당으로 보지 않으므로(REQ-ASMT-006) 여기서 C 사유로 더한다.
  const j = judge({
    age: age ?? -1,
    stage,
    ldl: validLdl ? c!.ldl : null, // 유효기간 경과는 LDL-C 미보유와 같게 본다 → TG 미확인만으로 C가 되지 않는다
    // TG 상태는 유효한 LDL-C가 있는 검사에서만 본다. 만료 검사는 TG와 관계없이 미보유와 같게(다른 C 사유 없으면 A)
    // — 2026-12-10 기획 결정(#137 리뷰). ldl이 null이면 "unknown"은 C 사유가 되지 않는다.
    tgStatus: validLdl ? TG_MAP[c!.tg_status] : "unknown",
    diagnosed: a.high_ldl_dx === "YES",
    onLipidDrug: a.lipid_med === "YES",
    menstrualConfounder: a.menstrual_confounder !== "NONE",
  });

  const reasons: UserReasonCode[] = [];
  if (profile.sex !== "FEMALE") reasons.push("SEX_NOT_FEMALE");
  if (a.high_ldl_dx === "YES") reasons.push("DIAGNOSED");
  if (a.lipid_med === "YES") reasons.push("MEDICATED");
  if (a.high_ldl_dx === "UNKNOWN" || a.lipid_med === "UNKNOWN") reasons.push("DX_OR_MED_UNKNOWN");
  for (const code of j.codes) if (CODE_MAP[code]) reasons.push(CODE_MAP[code]);

  const cReasons = reasons.filter((r) => r !== "LDL_MISSING");
  let branch: UserJudgment["branch"];
  if (cReasons.length) branch = "C"; // C 사유 우선
  else if (!validLdl) branch = "A";
  else branch = "B";
  const finalReasons: UserReasonCode[] = branch === "C" ? cReasons : branch === "A" ? [expired ? "LDL_EXPIRED" : "LDL_MISSING"] : [];

  let result: DemoResult | null = null;
  let failed = false;
  if (branch === "B" && PREDICTION_ENABLED) {
    try {
      result = predictDemo({ age: age!, stage, ldl: c!.ldl, tgStatus: "lt400" });
      if (result.branch !== "B" || result.probability == null) { result = null; failed = true; }
    } catch {
      failed = true; // REQ-PRED-012: 오류 사실만 안내하고 분기·저장값은 그대로 둔다
    }
  }

  return { branch, reasons: finalReasons, stage, age, ageBasis, examDate: hasLdl ? c!.exam_date : null, expired, result, failed };
}

/** 사유별 안내 (REQ-PRED-004). TG 400 이상과 TG 미확인을 구분하고, 적용 조건 미충족만으로 재검사를 권고하지 않는다. */
export const REASON_TEXT: Record<UserReasonCode, string> = {
  SEX_NOT_FEMALE: "이 연구용 모델은 여성 자료로만 만들어져 계산하지 않아요. 생활습관 챌린지와 기록은 그대로 쓸 수 있어요.",
  DIAGNOSED: "고LDL콜레스테롤혈증 진단을 받으셨다면 새로 생길 가능성을 계산하는 대상이 아니에요. 관리 방법은 의료진 안내를 따라 주세요.",
  MEDICATED: "콜레스테롤 약을 드시고 있어 계산하지 않아요. 약 복용은 의료진 안내를 따라 주세요.",
  DX_OR_MED_UNKNOWN: "진단이나 약 복용 여부를 '모름'으로 답하셔서 계산하지 않아요. 확인되면 설정에서 답을 바꿀 수 있어요.",
  LDL_GE_160: "LDL 콜레스테롤이 160 mg/dL 이상이라 계산 대상이 아니에요. 검사 결과는 의료진과 상의해 보세요.",
  LDL_TG_OVER_400: "같은 검사의 중성지방이 400 이상이라 LDL 콜레스테롤 값을 그대로 쓰기 어려워 계산하지 않아요. 의료진 상담을 먼저 권해요.",
  TG_UNKNOWN: "계산하려면 같은 검사의 중성지방 400 미만 확인이 필요해요. 결과지에서 중성지방을 확인하면 검진 결과 고치기에서 바꿀 수 있어요.",
  MENSTRUAL_CONFOUNDER: "월경 주기에 영향을 주는 상황이 있거나 잘 모르셔서 폐경 단계를 알 수 없어 계산하지 않아요.",
  STAGE_UNKNOWN: "답변으로는 폐경 단계를 알 수 없어 계산하지 않아요.",
  AGE_OUT_OF_RANGE: "검사 당시 나이가 연구용 모델이 다루는 범위(만 42~56세) 밖이라 계산하지 않아요.",
  LDL_OUT_OF_RANGE: "LDL 콜레스테롤이 연구용 모델이 다루는 범위(25 mg/dL 이상) 밖이라 계산하지 않아요.",
  LDL_MISSING: "콜레스테롤 검사 결과를 등록하면 연구용 계산을 볼 수 있는지 확인해 드려요.",
  LDL_EXPIRED: "등록한 검사가 검사일로부터 2년이 지나 계산에 쓰지 않아요. 새 검사 결과가 있으면 등록해 주세요. 재검사를 받으라는 뜻은 아니에요.",
};

/** 결과 화면 고정 표시 (REQ-PRED-006, DR-010·013·030, #98). 항상 함께 보여 준다. */
export const FIXED_NOTICES = [
  "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
  "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
  "확률이 높게 잡혀 있을 수 있어요",
  "검사일부터 3년 기준(이용일부터 아님)",
];
