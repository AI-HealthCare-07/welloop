// 백엔드 DTO 모양 (welloop-be app/dtos/*.py, PR #137). 화면 타입(src/types.ts)과는 각 모듈의 매퍼로만 잇는다.
export type YN = "YES" | "NO" | "UNKNOWN";

// ── auth·users ──
export interface LoginResponse { access_token: string }
export interface UserInfo {
  id: number; email: string; birth_date: string; sex: "FEMALE" | "MALE";
  role: string; status: "ACTIVE" | "RESTRICTED" | "WITHDRAWN" | string; created_at: string;
  /** 설정 > 글자 크기 (계정에 저장, 기본 LARGE). logic/fontScale.ts가 화면 배율로 바꾼다 */
  font_size: "NORMAL" | "LARGE" | "XLARGE";
  /** PATCH /users/me 응답에만: 미성년 정정으로 RESTRICTED가 되면 탈퇴 안내 문구 (API 6) */
  restriction_notice?: string | null;
}

// ── 동의 ──
export type ConsentType = "PRIVACY_GENERAL" | "HEALTH_DATA" | "IMAGE_PROCESSING" | "FOOD_PHOTO" | "PUSH_NOTIFICATION" | "EXTERNAL_AI";
export interface ConsentItem { id: number; consent_type: ConsentType; document_version: string; agreed: boolean; agreed_at: string }
export interface ConsentList { items: ConsentItem[] }

// ── 초기 건강 평가 ──
export type MenopauseStatus = "PRE" | "EARLY_PERI" | "LATE_PERI" | "POST" | "UNDETERMINED";
export type SmokingStatus = "NEVER" | "FORMER" | "CURRENT";
export type ExerciseRestrictionDto = "NONE" | "LIGHT_WALK_OK" | "SEATED_ONLY" | "PROHIBITED" | "UNKNOWN";
export interface QuestionnaireRequest {
  questionnaire_id?: number | null; is_completed: boolean;
  height: number | null; weight: number | null;
  menstrual_confounder: YN | null; menopause_status: MenopauseStatus | null;
  high_ldl_diagnosed: YN | null; lipid_lowering_med: YN | null;
  smoking_status: SmokingStatus | null; exercise_restriction: ExerciseRestrictionDto | null;
  diet_restriction: YN | null; has_emergency_symptom?: boolean; confirm_extreme_value?: boolean;
}
export interface Questionnaire {
  questionnaire_id: number; is_completed: boolean; height: number | null; weight: number | null; bmi: number | null;
  menstrual_confounder: YN | null; menopause_status: MenopauseStatus | null; high_ldl_diagnosed: YN | null;
  lipid_lowering_med: YN | null; smoking_status: SmokingStatus | null; exercise_restriction: ExerciseRestrictionDto | null;
  diet_restriction: YN | null; completed_at: string | null; created_at: string; updated_at: string;
}
export interface DeterminationSummary { status: string; branch: "A" | "B" | "C" | null; applied_model: string | null; reason_codes: string[] }
export interface SimpleSafetyAlert { alert_type: string; reason_code: string; message: string | null }
export interface QuestionnaireSaveResponse extends Questionnaire {
  branch_recheck_triggered: boolean; determination: DeterminationSummary | null; safety_alert: SimpleSafetyAlert | null;
}

// ── 검사 결과 ──
export type TgStatusDto = "UNDER_400" | "OVER_400" | "UNKNOWN";
export interface CheckupItem {
  record_id: number; input_source: "DIRECT" | "OCR_CONFIRMED"; checkup_date: string; ldl_cholesterol: number | null;
  lipid_unit: string; tg_status: TgStatusDto; waist_size: number | null; pressure_systolic: number | null;
  /** ERD #155에서 재추가. 17~19번 응답에 들어 있다 */
  pressure_diastolic: number | null;
  confirmed_at: string; created_at: string;
}
export interface CheckupSaveResponse extends CheckupItem {
  tg_confirm_recommended: boolean; branch_recheck_triggered: boolean; determination: DeterminationSummary | null;
  safety_alert: SimpleSafetyAlert | null; disclaimer: string; updated_at: string;
}
export interface Page<T> { items: T[]; total: number; page: number; size: number }

// ── 검진 결과지 자동 인식 (16-1, #223). DB에 저장하지 않는다 ──
export type ExtractionStatus = "extracted" | "not_applicable" | "not_performed" | "not_found" | "invalid_value";
export type CheckupParseField = "checkup_date" | "ldl_cholesterol" | "tg_status" | "waist_size" | "pressure_systolic" | "pressure_diastolic";
export interface CheckupParseResponse {
  input_source: "OCR_CONFIRMED";
  extracted: {
    checkup_date: string | null; ldl_cholesterol: number | null; tg_status: TgStatusDto;
    waist_size: number | null; pressure_systolic: number | null; pressure_diastolic: number | null;
  };
  extraction_statuses: Record<CheckupParseField, ExtractionStatus>;
  tg_confirm_recommended: boolean;
  notice: string;
}

export interface MedicationStatus {
  lipid_lowering_med: YN | null; updated_at: string; disclaimer: string;
  branch_recheck_triggered?: boolean | null; determination?: DeterminationSummary | null;
}

// ── 판정·예측 ──
export interface ShapItemDto { feature: string; label: string; value: number; direction: "INCREASE" | "DECREASE" | string; is_modifiable: boolean; note: string }
export interface PredictionDto {
  outcome_definition: string; probability: number | null; input_snapshot: Record<string, unknown>;
  shap: { unit: string; items: ShapItemDto[] } | null; stage_uncertainty_notice: string | null;
}
export interface Determination {
  determination_id: number; prediction_id: number | null; questionnaire_id: number; checkup_record_id: number | null;
  trigger_type: string; status: "DONE" | "INPUT_ERROR" | "FAILED" | string; branch: "A" | "B" | "C" | null;
  care_track: string | null; applied_model: string | null; model_version: string | null; prediction_horizon_years: number | null;
  provision_status: string; policy_version: string; reason_codes: string[]; reason_messages: string[];
  prediction: PredictionDto | null; notices: string[]; disclaimers: string[]; safety_alert: SimpleSafetyAlert | null;
  determined_at: string; previous_branch?: string | null; branch_changed?: boolean | null;
}

// ── 건강 기록·혈압 ──
export interface HealthLog { health_log_id: number; log_date: string; weight: number | null; waist_size: number | null; created_at: string; updated_at: string; warnings: string[] }
/** 수면·기상 시간 (28-5·28-6). log_date = 일어난 날, "잘게요"만 누르면 woke_at·sleep_hours null */
export interface SleepLogRequest { log_date: string; slept_at?: string | null; woke_at?: string | null }
export interface SleepLogDto { log_date: string; slept_at: string | null; woke_at: string | null; sleep_hours: number | null; created_at: string; updated_at: string }
export type BpTimingDto = "JUST_NOW" | "TODAY" | "ONE_TWO_DAYS_AGO" | "THREE_PLUS_DAYS_AGO";
export interface BpLogRequest {
  measured_at: string; pressure_systolic: number; pressure_diastolic: number; measure_timing: BpTimingDto;
  is_remeasure?: boolean; confirm_extreme_value?: boolean;
  has_emergency_symptom?: boolean; high_bp_symptom?: boolean | null; high_bp_symptom_acute?: boolean | null;
  low_bp_symptom?: boolean | null; low_bp_symptom_acute?: boolean | null;
}
export interface BpLog { bp_log_id: number; measured_at: string; pressure_systolic: number; pressure_diastolic: number; measure_timing: BpTimingDto; is_remeasure: boolean; created_at: string }
export interface BpHoldDto { held: boolean; reason: "HIGH" | "LOW" | "EMERGENCY" | null; since: string | null; hold_physical_challenges: boolean; hold_all_challenges: boolean }
export interface BpSafetyAlert {
  safety_alert_id: number | null; alert_type: "EMERGENCY_119" | "REMEASURE" | "CONTACT_CLINICIAN" | "CLINIC_VISIT" | "CONSULT" | string;
  reason_code: string; restricts_challenge: boolean; template_code: string | null; title: string | null; message: string | null;
}
export interface BpLogSaved extends BpLog { safety_alert: BpSafetyAlert | null; notice: string | null; warnings: string[]; hold_released: boolean; safety_hold: BpHoldDto }

// ── 챌린지 ──
export type ChallengeCode = "DIT-10" | "SMK-10" | "ACT-11" | "ACT-12" | "ACT-13";
export interface RecommendedItem {
  challenge_id: number; code: ChallengeCode; category: "DIET" | "ACTIVITY" | "SMOKING"; title: string; description: string;
  challenge_cycle: string; goal_type: string; intensity: string | null; recommended_level: number;
  target_value: number | null; target_unit: string | null; is_recommended: boolean; is_preselected: boolean; is_physical: boolean;
  verify_method: string | null; guide_anchor_key: string; evidence_refs: string[]; priority_reason: string | null; notice?: string | null;
}
export interface ExcludedItem {
  challenge_id: number; code: ChallengeCode; category: "DIET" | "ACTIVITY" | "SMOKING"; title: string; is_physical: boolean;
  lock_kind: "RESTRICTION" | "BP" | string; excluded_reason_code: string; excluded_message: string; guide_anchor_key: string; evidence_refs: string[];
}
export interface Recommendations { max_selectable_count: number | null; recommended_items: RecommendedItem[]; excluded_items: ExcludedItem[] }
export interface AssignedItem {
  user_challenge_id: number; challenge_id: number; code: ChallengeCode; title: string; challenge_cycle: string; goal_type: string;
  started_on: string; status: string; current_level: number; adjusted_target_value: number | null; quit_intention: YN | null;
}
export type WeeklyResult = "ACHIEVED" | "ALMOST" | "STARTED" | "RESTED" | "NO_RECORD";
export interface ActiveItem {
  user_challenge_id: number; challenge_id: number; code: ChallengeCode; category: "DIET" | "ACTIVITY" | "SMOKING"; title: string;
  challenge_cycle: string; goal_type: string; status: "ACTIVE" | "MAINTENANCE" | "PAUSED" | "SAFETY_HOLD" | "ENDED" | string;
  current_level: number; week_level: number; target_value: number | null; actual_value: number | null; unit: string | null;
  achievement_rate: number | null; weekly_result: WeeklyResult; is_physical: boolean; verify_method: string | null;
  included_in_overall_avg: boolean; status_notice?: string | null; lock_reason_code?: string | null;
  weekly_recorded_days?: number | null; weekly_elapsed_days?: number | null; weekly_fish_count?: number | null; is_today_closed?: boolean | null;
  weekly_rounds?: number | null; quit_intention?: YN | null; streak_days?: number | null; total_days?: number | null;
  best_streak_days?: number | null; today_is_done?: boolean | null; started_on?: string | null; recent_days?: { log_date: string; is_done: boolean }[] | null; show_quit_support?: boolean | null;
}
export interface ActiveList {
  reference_date: string; week_start: string; overall_weekly_rate: number | null; overall_weekly_result: WeeklyResult;
  mrs_monthly_prompt_due?: boolean | null; items: ActiveItem[];
}
export interface ModifyResponse {
  previous_user_challenge_id: number; status: string; end_reason: string | null; current_level: number;
  effective_from?: string | null; notice?: string | null; new_assigned_item?: AssignedItem | null; updated_at: string;
}
export interface WeekResultItem { week_start: string; level: number; target_value: number | null; actual_value: number | null; achievement_rate: number | null; result: WeeklyResult; stamp_label: string | null; message: string }
export interface SuggestionItem {
  suggestion_id: number | null; user_challenge_id: number; code: ChallengeCode; title: string; current_level: number;
  suggestion_type: "LEVEL_UP" | "LEVEL_DOWN" | "SWITCH" | "MAINTAIN" | null; suggested_level: number | null; message: string | null; recent_weeks: WeekResultItem[];
}
export interface TransitionList { evaluated_week_start: string; effective_from_monday: string; items: SuggestionItem[] }

export interface MarbleEarned { marble_type: string; earned_count: number; today_glass_count?: number | null; today_glass_limit?: number | null }
export interface ActivityLogRequest {
  log_date: string; source?: "TIMER" | "MANUAL" | null; user_challenge_id?: number | null; exercise_type_id?: number | null;
  custom_name?: string | null; rounds?: number | null; minutes?: number | null; intensity?: "LIGHT" | "MODERATE" | "VIGOROUS" | null;
  is_done?: boolean | null; has_exercise_discomfort?: boolean; has_emergency_symptom?: boolean;
}
export interface ActivityLogResponse {
  log_id: number | null; log_type: "EXERCISE" | "CHALLENGE"; log_date: string; rounds?: number | null; minutes?: number | null; is_done?: boolean | null;
  marbles_earned?: MarbleEarned | null;
  updated_challenges: { user_challenge_id: number; code: string; actual_value: number | null; target_value: number | null; achievement_rate: number | null; is_completed: boolean; streak_days?: number | null; total_days?: number | null }[];
  coaching_notice?: string | null; show_quit_support?: boolean | null; safety_alert?: { alert_type: string; message: string; guidance: string[] } | null;
}
export interface Checklist {
  user_challenge_id: number; log_date: string; is_closed: boolean; checklist_closed_at: string | null; kept_count?: number | null;
  evaluated_item_total: number; daily_achievement_rate: number | null; weekly_fish_count: number; marble_earned?: MarbleEarned | null;
  items: { item_code: string; result: "KEPT" | "NOT_KEPT"; was_suggested: boolean }[];
  confirmed_meals?: { meal_type: string; food_names: string[] }[] | null;
}
export interface GamificationSummary {
  challenge_streak: { current_weeks: number; best_weeks: number; current_days: number; best_days: number };
  current_week_report_card: { week_start: string; overall_rate: number | null; result: WeeklyResult; stamp_label: string | null; message: string; continuous_week_threshold: number; is_threshold_met: boolean };
  total_collected_marbles: number;
}
export interface Marbles {
  total_collected_marbles: number; by_type: { glass: number; cider_green: number; amber: number; king_marbles_p2: number };
  today_glass_status: { date: string; earned_today: number; daily_limit: number };
  daily_history: { date: string; total_count: number; glass: number; cider_green: number; amber: number }[]; notice: string;
}
export type MealType = "BREAKFAST" | "LUNCH" | "DINNER" | "SNACK";
export type DietInputSource = "DIRECT" | "PHOTO_CONFIRMED";
/** 51-1 식단 사진 음식명 후보 (미저장 · 확인 화면 초안) */
export interface FoodCandidate { food_name: string; confidence: "high" | "medium" | "low"; alternatives: string[] }
export interface PhotoRecognizeResponse {
  input_source: "PHOTO_CONFIRMED"; detected_candidates: FoodCandidate[]; suggested_item_codes: string[];
  suggestion_basis: { item_code: string; food_names: string[] }[]; requires_user_confirmation: boolean; notice: string;
}
export interface Diet {
  diet_analysis_id: number; input_source: string; meal_date: string; meal_type: MealType; foods: { food_name: string }[];
  feedback_content: string | null; challenge_auto_completed: boolean; eaten_at: string; disclaimer: string; created_at: string; updated_at: string;
}
type NutrientKey = "fiber_g" | "protein_g" | "calcium_mg" | "sodium_mg" | "saturated_fat_energy_pct" | "cholesterol_mg";
/** 53-3 하루 영양소 합계. 포화지방 비율은 계산할 음식이 없으면 null */
export interface DietNutrition {
  meal_date: string; recorded_meals: MealType[]; food_count: number; found_food_count: number;
  nutrients: Record<Exclude<NutrientKey, "saturated_fat_energy_pct">, number> & { saturated_fat_energy_pct: number | null };
  missing_values: Record<NutrientKey, number>; unknown_foods: string[]; source: string; data_version: string;
}

// ── 알림·대시보드·리포트 ──
export type NtfType = "CHALLENGE_REMINDER" | "HEALTH_RECORD" | "WEEKLY_SUMMARY" | "CHECKUP" | "ACHIEVEMENT" | "SERVICE_NOTICE";
export interface NotificationSetting {
  ntf_type: NtfType; ntf_enabled: boolean; can_disable: boolean; ntf_time: string | null;
  ntf_flg_mon: boolean; ntf_flg_tue: boolean; ntf_flg_wed: boolean; ntf_flg_thu: boolean; ntf_flg_fri: boolean; ntf_flg_sat: boolean; ntf_flg_sun: boolean;
}
export interface NotificationItem {
  notification_id: number; ntf_type: NtfType; template_code: string; content: string; link_target: string | null;
  is_read: boolean; resolved_at: string | null; created_at: string; show_banner: boolean;
}
export interface NotificationList extends Page<NotificationItem> { unread_count: number }

export interface Dashboard {
  period: string;
  current_determination: Record<string, unknown> | null;
  latest_prediction: { probability: number; checkup_date: string | null } | null;
  lipid_checkup_trends: { has_records: boolean; latest: { checkup_date: string; ldl_cholesterol: number } | null; points: { checkup_date: string; ldl_cholesterol: number }[] };
  health_metric_trends: {
    home_bp_weekly_avg: { has_records: boolean; points: { week_start: string; avg_systolic?: number | null; avg_diastolic?: number | null; measured_days?: number }[] };
    waist_size_trends: { has_records: boolean; waist_change_cm: number | null; points: { date: string; waist_size: number | null; weight: number | null }[] };
    weekly_exercise_minutes: { has_records: boolean; points: unknown[] };
  };
  challenge_achievement_trends: { has_records: boolean; points: { week_start: string; overall_rate: number | null; result: WeeklyResult }[] };
  disclaimer: string;
}
export type ReportSection = "LIPID_CHECKUPS" | "HEALTH_METRICS" | "MENOPAUSE_SYMPTOMS" | "MEDICATIONS" | "LIFESTYLE_CHALLENGES";
export interface ReportDetail {
  report_id: number; period_start: string; period_end: string; include_sections: ReportSection[]; is_partial_report: boolean;
  recorded_sections: ReportSection[]; unrecorded_sections: ReportSection[]; unrecorded_label: string;
  summary: {
    lipid_summary: { ldl_cholesterol: number | null; latest_checkup_date: string; tg_status: TgStatusDto; checkup_count: number } | null;
    home_bp_summary: { measured_days: number; measurement_count: number; avg_systolic: number | null; avg_diastolic: number | null } | null;
    body_composition_summary: { latest_waist_cm: number | null; waist_change_cm: number | null; latest_weight_kg: number | null } | null;
    mrs_symptom_summary: unknown;
    medication_summary: { lipid_lowering_med: YN | null } | null;
    lifestyle_summary: { avg_weekly_challenge_rate: number | null; rated_weeks: number; recorded_days: number } | null;
    [k: string]: unknown;
  };
  computed_at: string; disclaimer: string; created_at: string;
}
