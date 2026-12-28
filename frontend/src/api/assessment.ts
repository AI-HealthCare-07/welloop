// 동의(8·9), 초기 건강 평가(14~16), 검사 결과(17~19), 판정·예측(20~22), 복약(40·41) + 화면 타입 매퍼.
import { http } from "./client";
import type {
  CheckupItem, CheckupParseResponse, CheckupSaveResponse, ConsentList, ConsentType, Determination, MedicationStatus, MenopauseStatus,
  Page, Questionnaire, QuestionnaireRequest, QuestionnaireSaveResponse, TgStatusDto, YN,
} from "./types";
import type { Assessment, Checkup, ExerciseRestriction, Profile, TgStatus, YesNoUnknown } from "../types";
import type { DemoResult, Stage } from "../logic/demoPredict";
import { ageOn, fromKey } from "../logic/dates";
import { stageFromAnswers, type UserJudgment, type UserReasonCode } from "../logic/judgeUser";

/** 동의서 버전. 문서 확정 전이라 v1로 둔다 (TBD) */
export const CONSENT_DOC_VERSION = "v1";

// ── API ──
export const getConsents = () => http.get<ConsentList>("/consents");
export const postConsents = (items: { type: ConsentType; agreed: boolean }[]) =>
  http.post<ConsentList>("/consents", { consents: items.map((i) => ({ consent_type: i.type, document_version: CONSENT_DOC_VERSION, agreed: i.agreed })) });

export const getLatestQuestionnaire = () => http.get<Questionnaire>("/questionnaires/latest");
/** 작성 중인 초기 평가(임시 저장본, 15번). 없으면 null. 30일 지난 초안은 서버가 주지 않는다 (REQ-ASMT-007) */
export const getDraftQuestionnaire = () =>
  http.get<Questionnaire | { draft: null }>("/questionnaires/draft").then((r) => ("questionnaire_id" in r ? r : null));
export const postQuestionnaire = (body: QuestionnaireRequest) => http.post<QuestionnaireSaveResponse>("/questionnaires", body);

export const listCheckups = () => http.get<Page<CheckupItem>>("/checkups", { size: 100 });
/** 기록 관리 목록용 페이지 조회 (14번, 최근 검사일순, size ≤ 100) */
export const listCheckupsPage = (page: number, size: number) => http.get<Page<CheckupItem>>("/checkups", { page, size });
/** source: 결과지 인식 값을 사용자가 확인·수정해 저장하면 OCR_CONFIRMED (17번). 수정(PATCH)에는 출처 필드가 없다 */
export const createCheckup = (c: Checkup, confirm: boolean, source: CheckupItem["input_source"] = "DIRECT") =>
  http.post<CheckupSaveResponse>("/checkups", { input_source: source, is_user_confirmed: true, confirm_extreme_value: confirm, ...checkupToDto(c) });

/** 검진 결과지 PDF·사진 인식 (16-1). 미저장 · 비밀번호는 multipart 본문으로만 (쿼리스트링 금지, SR-039) */
export const parseCheckup = (file: File, password?: string) => {
  const form = new FormData();
  form.append("file", file);
  if (password) form.append("password", password);
  return http.postForm<CheckupParseResponse>("/checkups/parse", form);
};
export const updateCheckup = (id: number, c: Checkup, confirm: boolean) =>
  http.patch<CheckupSaveResponse>(`/checkups/${id}`, { is_user_confirmed: true, confirm_extreme_value: confirm, ...checkupToDto(c) });
export const deleteCheckup = (id: number) => http.del(`/checkups/${id}`);
/** 검진 LDL만 정정 (부분 PATCH). 제한 계정의 본인 기록 정정에 쓴다 (SR-037) */
export const patchCheckupLdl = (id: number, ldl: number, confirm: boolean) =>
  http.patch<CheckupSaveResponse>(`/checkups/${id}`, { ldl_cholesterol: ldl, is_user_confirmed: true, confirm_extreme_value: confirm });

export const getMedication = () => http.get<MedicationStatus>("/medication-status");
export const patchMedication = (v: YesNoUnknown) => http.patch<MedicationStatus>("/medication-status", { lipid_lowering_med: v });

export const getLatestDetermination = () => http.get<Determination>("/determinations/latest");

// ── 매퍼: 화면 → 서버 ──
const TG_TO_DTO: Record<TgStatus, TgStatusDto> = { LT_400: "UNDER_400", GE_400: "OVER_400", UNKNOWN: "UNKNOWN" };
const TG_FROM_DTO: Record<TgStatusDto, TgStatus> = { UNDER_400: "LT_400", OVER_400: "GE_400", UNKNOWN: "UNKNOWN" };
export const tgFromDto = (t: TgStatusDto): TgStatus => TG_FROM_DTO[t];
const STAGE_TO_DTO: Record<Stage, MenopauseStatus> = { pre: "PRE", early: "EARLY_PERI", late: "LATE_PERI", post: "POST", unknown: "UNDETERMINED" };
const STAGE_FROM_DTO: Record<MenopauseStatus, Stage> = { PRE: "pre", EARLY_PERI: "early", LATE_PERI: "late", POST: "post", UNDETERMINED: "unknown" };
const EX_TO_DTO: Record<ExerciseRestriction, QuestionnaireRequest["exercise_restriction"]> = {
  NONE: "NONE", WALK_ONLY: "LIGHT_WALK_OK", SEATED_ONLY: "SEATED_ONLY", PROHIBITED: "PROHIBITED", UNKNOWN: "UNKNOWN",
};

export function checkupToDto(c: Checkup) {
  return {
    checkup_date: c.exam_date,
    ldl_cholesterol: c.ldl,
    tg_status: TG_TO_DTO[c.tg_status],
    waist_size: c.waist_cm,
    pressure_systolic: c.sbp,
    pressure_diastolic: c.dbp,
  };
}

/** 초기 평가 답(Q0~Q2·진단·복약·키·체중·흡연·운동·식이 제한) → POST /questionnaires */
export function questionnaireFromAssessment(a: Assessment, confirm: boolean): QuestionnaireRequest {
  return {
    is_completed: true,
    height: a.height_cm ?? null,
    weight: a.weight_kg ?? null,
    menstrual_confounder: a.menstrual_confounder === "NONE" ? "NO" : a.menstrual_confounder,
    menopause_status: STAGE_TO_DTO[stageFromAnswers(a)],
    high_ldl_diagnosed: a.high_ldl_dx,
    lipid_lowering_med: a.lipid_med,
    smoking_status: a.smoking ? "CURRENT" : "NEVER",
    exercise_restriction: EX_TO_DTO[a.exercise_restriction],
    diet_restriction: a.diet_restriction ?? null,
    confirm_extreme_value: confirm,
  };
}

// ── 매퍼: 서버 → 화면 ──
export function checkupFromDto(r: CheckupItem): Checkup {
  return { ldl: r.ldl_cholesterol, exam_date: r.checkup_date, tg_status: TG_FROM_DTO[r.tg_status], waist_cm: r.waist_size, sbp: r.pressure_systolic, dbp: r.pressure_diastolic ?? null };
}

/** 최신 검사(검사일 → 등록 순) 하나와 나머지 이력 */
export function splitCheckups(items: CheckupItem[]): { latest: CheckupItem | null; history: CheckupItem[] } {
  const sorted = [...items].sort((x, y) => (y.checkup_date.localeCompare(x.checkup_date)) || y.record_id - x.record_id);
  return { latest: sorted[0] ?? null, history: sorted.slice(1) };
}

/** 폐경 단계 → Q1·Q2 답 (화면은 답으로 단계를 다시 계산한다) */
function answersFromStage(s: MenopauseStatus | null): Pick<Assessment, "last_period" | "cycle_change"> {
  switch (s) {
    case "PRE": return { last_period: "LT_3M", cycle_change: "NO_CHANGE" };
    case "EARLY_PERI": return { last_period: "LT_3M", cycle_change: "CHANGED" };
    case "LATE_PERI": return { last_period: "3_12M", cycle_change: "UNKNOWN" };
    case "POST": return { last_period: "GE_12M", cycle_change: "UNKNOWN" };
    default: return { last_period: "NONE_OR_UNKNOWN", cycle_change: "UNKNOWN" };
  }
}

const yn = (v: YN | null | undefined, fallback: YesNoUnknown = "UNKNOWN"): YesNoUnknown => v ?? fallback;
const EX_FROM_DTO: Record<NonNullable<QuestionnaireRequest["exercise_restriction"]>, ExerciseRestriction> = {
  NONE: "NONE", LIGHT_WALK_OK: "WALK_ONLY", SEATED_ONLY: "SEATED_ONLY", PROHIBITED: "PROHIBITED", UNKNOWN: "UNKNOWN",
};

export function assessmentFromServer(args: {
  base: Assessment;
  consents: ConsentList | null;
  questionnaire: Questionnaire | null;
  checkups: CheckupItem[];
  quitIntent: boolean | null;
}): Assessment {
  const { base, consents, questionnaire: q, checkups, quitIntent } = args;
  const agreed = (t: ConsentType) => !!consents?.items.find((c) => c.consent_type === t)?.agreed;
  const { latest, history } = splitCheckups(checkups);
  const a: Assessment = {
    ...base,
    consent_health_data: agreed("HEALTH_DATA"),
    consent_image_processing: agreed("IMAGE_PROCESSING"),
    consent_food_photo: agreed("FOOD_PHOTO"),
    checkup: latest ? checkupFromDto(latest) : null,
    checkup_history: history.map(checkupFromDto),
    quit_intent: quitIntent,
  };
  if (!q) return a;
  return {
    ...a,
    menstrual_confounder: q.menstrual_confounder === "NO" ? "NONE" : (q.menstrual_confounder ?? "UNKNOWN"),
    ...answersFromStage(q.menopause_status),
    high_ldl_dx: yn(q.high_ldl_diagnosed),
    lipid_med: yn(q.lipid_lowering_med),
    smoking: q.smoking_status === "CURRENT",
    exercise_restriction: q.exercise_restriction ? EX_FROM_DTO[q.exercise_restriction] : "UNKNOWN",
    height_cm: q.height,
    weight_kg: q.weight,
    diet_restriction: q.diet_restriction,
  };
}

// ── 중간 저장·이어쓰기 (REQ-ASMT-007) ──
/**
 * 사용자가 직접 답하고 넘어간 문항. 초안에는 이것만 보내고 나머지는 null(미응답)로 둔다.
 * body = 키·체중, stage = 서버 초안에 폐경 단계만 있고 Q1·Q2 원래 답은 알 수 없는 경우(서버는 산출 결과만 저장)
 */
export type DraftKey =
  | "menstrual_confounder" | "last_period" | "cycle_change" | "high_ldl_dx" | "lipid_med" | "smoking" | "exercise_restriction"
  | "body" | "diet_restriction" | "stage";

/** 답한 문항만 담은 초안. 남성은 Q0~Q2를 묻지 않으므로 '해당 없음 + 판정 불가'로 보낸다 (API 14번 비고) */
export function draftFromAssessment(a: Assessment, answered: ReadonlySet<DraftKey>, male: boolean): QuestionnaireRequest {
  const has = (k: DraftKey) => answered.has(k);
  const full = questionnaireFromAssessment(a, has("body")); // 키·체중은 화면에서 확인을 마친 값만 담는다
  const q0 = male || has("menstrual_confounder");
  const q12 = has("stage") || (has("last_period") && (a.last_period !== "LT_3M" || has("cycle_change")));
  return {
    ...full,
    is_completed: false,
    height: has("body") ? full.height : null,
    weight: has("body") ? full.weight : null,
    menstrual_confounder: q0 ? full.menstrual_confounder : null,
    menopause_status: q0 && (male || a.menstrual_confounder !== "NONE" || q12) ? full.menopause_status : null,
    high_ldl_diagnosed: has("high_ldl_dx") ? full.high_ldl_diagnosed : null,
    lipid_lowering_med: has("lipid_med") ? full.lipid_lowering_med : null,
    smoking_status: has("smoking") ? full.smoking_status : null,
    exercise_restriction: has("exercise_restriction") ? full.exercise_restriction : null,
    diet_restriction: has("diet_restriction") ? full.diet_restriction : null,
  };
}

/** 초안 → 화면 답과 이어서 시작할 단계(Onboarding의 step). 서버는 단계 번호를 저장하지 않아 아직 답하지 않은 첫 단계로 정한다 */
export function resumeFromDraft(q: Questionnaire, male: boolean): { answers: Partial<Assessment>; answered: Set<DraftKey>; step: number } {
  const answers: Partial<Assessment> = {};
  const answered = new Set<DraftKey>();
  if (male) {
    Object.assign(answers, { menstrual_confounder: "NONE", ...answersFromStage(null) });
  } else if (q.menstrual_confounder) {
    answers.menstrual_confounder = q.menstrual_confounder === "NO" ? "NONE" : q.menstrual_confounder;
    answered.add("menstrual_confounder");
    if (q.menstrual_confounder === "NO" && q.menopause_status) {
      Object.assign(answers, answersFromStage(q.menopause_status));
      // 판정 불가는 '기억나지 않음'인지 '변화 잘 모르겠어요'인지 알 수 없어 고른 답으로 보여 주지 않는다
      if (q.menopause_status === "UNDETERMINED") answered.add("stage");
      else answered.add("last_period");
      if (answers.last_period === "LT_3M") answered.add("cycle_change");
    }
  }
  if (q.high_ldl_diagnosed) { answers.high_ldl_dx = q.high_ldl_diagnosed; answered.add("high_ldl_dx"); }
  if (q.lipid_lowering_med) { answers.lipid_med = q.lipid_lowering_med; answered.add("lipid_med"); }
  if (q.height != null && q.weight != null) { answers.height_cm = q.height; answers.weight_kg = q.weight; answered.add("body"); }
  if (q.smoking_status) { answers.smoking = q.smoking_status === "CURRENT"; answered.add("smoking"); }
  if (q.exercise_restriction) { answers.exercise_restriction = EX_FROM_DTO[q.exercise_restriction]; answered.add("exercise_restriction"); }
  if (q.diet_restriction) { answers.diet_restriction = q.diet_restriction; answered.add("diet_restriction"); }
  const step =
    !male && !q.menstrual_confounder ? 2
    : !male && q.menstrual_confounder === "NO" && !q.menopause_status ? 3
    : !q.high_ldl_diagnosed || !q.lipid_lowering_med ? 4
    : !answered.has("body") ? 5
    : !q.smoking_status || !q.exercise_restriction || !q.diet_restriction ? 6
    : 7;
  return { answers, answered, step };
}

const REASON_FROM_DTO: Record<string, UserReasonCode> = {
  MALE: "SEX_NOT_FEMALE",
  OUT_OF_AGE_RANGE: "AGE_OUT_OF_RANGE",
  MENOPAUSE_UNKNOWN: "STAGE_UNKNOWN",
  MENSTRUAL_CONFOUNDER: "MENSTRUAL_CONFOUNDER",
  EXISTING_HIGH_LDL: "DIAGNOSED",
  LDL_OVER_160: "LDL_GE_160",
  LDL_OVER_190: "LDL_GE_160",
  LDL_TG_OVER_400: "LDL_TG_OVER_400",
  TG_UNKNOWN: "TG_UNKNOWN",
  INPUT_OUT_OF_RANGE: "LDL_OUT_OF_RANGE",
  LDL_MISSING: "LDL_MISSING",
  LDL_EXPIRED: "LDL_EXPIRED",
};

/**
 * GET /determinations/latest → 오늘 화면의 UserJudgment.
 * 사유 문구는 서버 reason_messages를 그대로 쓰고(reasonTexts), SHAP은 바꿀 수 있는 입력(LDL-C)을 맨 앞에 둔다.
 */
export function judgmentFromServer(d: Determination, profile: Profile, q: Questionnaire | null, checkup: Checkup | null): UserJudgment {
  const stage: Stage = q?.menopause_status ? STAGE_FROM_DTO[q.menopause_status] : "unknown";
  const snap = (d.prediction?.input_snapshot ?? {}) as Record<string, unknown>;
  const examDate = (typeof snap.checkup_date === "string" ? snap.checkup_date : null) ?? checkup?.exam_date ?? null;
  const ageSnap = typeof snap.age_at_checkup === "number" ? snap.age_at_checkup : null;
  const age = ageSnap ?? (profile.birth_date ? ageOn(profile.birth_date, examDate ? fromKey(examDate) : new Date()) : null);
  const reasons = d.reason_codes.map((c) => REASON_FROM_DTO[c] ?? (c as UserReasonCode));
  const failed = d.status === "FAILED" || (d.branch === "B" && !!d.prediction && d.prediction.probability == null);
  let result: DemoResult | null = null;
  if (d.branch === "B" && d.prediction && d.prediction.probability != null) {
    const shap = d.prediction.shap?.items ?? [];
    const ordered = [...shap].sort((x, y) => Number(y.is_modifiable) - Number(x.is_modifiable));
    result = {
      modelVersion: d.model_version ?? "",
      labels: [],
      branch: "B",
      reasons: [],
      horizonYears: d.prediction_horizon_years ?? 3,
      outcome: d.prediction.outcome_definition,
      probability: d.prediction.probability,
      contributions: ordered.length ? { items: ordered.map((s) => ({ feature: s.label, value: s.direction === "DECREASE" ? -Math.abs(s.value) : Math.abs(s.value) })) } : null,
      ldlPercentile: null,
      notes: [],
    };
  }
  return {
    branch: d.branch ?? "C",
    reasons,
    reasonTexts: d.reason_messages.length === reasons.length ? d.reason_messages : undefined,
    stage,
    age,
    ageBasis: examDate ? "exam" : "current",
    examDate,
    expired: d.reason_codes.includes("LDL_EXPIRED"),
    result,
    failed,
    // B인데 서버가 예측을 끈 경우(PREDICTION_DISABLED) — 안내만 남긴다
    predictionDisabled: d.branch === "B" && d.status === "DONE" && !d.prediction,
    serverNotices: d.notices,
  };
}
