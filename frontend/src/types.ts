// 입력 사전(요구사항 3장)과 API 명세서 v0.2(#50) 이름을 따른다.
export type Sex = "FEMALE" | "MALE";
export type YesNoUnknown = "YES" | "NO" | "UNKNOWN";
export type TgStatus = "LT_400" | "GE_400" | "UNKNOWN";

export interface Profile {
  sex: Sex;
  birth_date: string; // YYYY-MM-DD
}

export interface Assessment {
  consent_health_data: boolean;
  menstrual_confounder: "NONE" | "YES" | "UNKNOWN"; // Q0 통합 문항 (IN-024~025)
  last_period: "LT_3M" | "3_12M" | "GE_12M" | "NONE_OR_UNKNOWN";
  cycle_change: "NO_CHANGE" | "CHANGED" | "UNKNOWN";
  high_ldl_dx: YesNoUnknown;
  lipid_med: YesNoUnknown;
  // 모델 전용 입력(SWAN 빈도). 실제 서비스 수집 여부는 TBD-009 결정 대기 → 시연 모드 이관 후보
  hot_flash_days: Freq;
  night_sweat_days: Freq;
  vasomotor_discomfort: boolean;
  smoking: boolean;
  quit_intent: boolean | null;
  exercise_hours: "RARELY" | "1H" | "1_2H" | "GE_2H";
  exercise_restriction: "NONE" | "WALK_ONLY" | "SEATED_ONLY" | "PROHIBITED" | "UNKNOWN";
  checkup: Checkup | null;
}

export type Freq = "NONE" | "1_5" | "6_8" | "9_13" | "DAILY";

export interface Checkup {
  ldl: number | null;
  exam_date: string | null;
  tg_status: TgStatus;
  waist_cm: number | null;
  sbp: number | null;
}

export interface GuidanceItem {
  icon: "check" | "info" | "diet" | "warn";
  text: string;
}

export interface Challenge {
  code: string; // 챌린지 설계서 v0.2 코드
  title: string;
  category: "DIET" | "ACTIVITY" | "SMOKING" | "OUTDOOR" | "REST";
  goal: string;
  reason: string;
  suggested: boolean;
}
