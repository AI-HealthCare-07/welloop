// 입력 사전(요구사항 3장)과 API 명세서 v0.2(#50) 이름을 따른다.
export type Sex = "FEMALE" | "MALE";
export type YesNoUnknown = "YES" | "NO" | "UNKNOWN";
export type TgStatus = "LT_400" | "GE_400" | "UNKNOWN";
export type ExerciseRestriction = "NONE" | "WALK_ONLY" | "SEATED_ONLY" | "PROHIBITED" | "UNKNOWN";

export interface Profile {
  sex: Sex;
  birth_date: string; // YYYY-MM-DD
}

export interface Assessment {
  consent_health_data: boolean; // IN-004 건강정보(민감정보) 별도 동의. 건강정보 기능 이용 시 필수
  consent_image_processing?: boolean; // IN-005 사진·PDF 처리 동의. 인식 최초 사용 전 따로 받는다 (ERD IMAGE_PROCESSING)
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
  exercise_restriction: ExerciseRestriction; // IN-048 운동 허용 범위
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

// 챌린지 설계서 v0.3 5장 (MVP 5개)
export type ChallengeType = "DAILY_CHECKLIST" | "WEEKLY_TOTAL" | "WEEKLY_DAYS" | "STREAK";

export interface Challenge {
  code: "DIT-10" | "SMK-10" | "ACT-11" | "ACT-12" | "ACT-13";
  title: string;
  category: "DIET" | "ACTIVITY" | "SMOKING";
  type: ChallengeType;
  levels: number[] | null; // 1→2→3단계 목표. STREAK은 단계 없음
  unit: string;
  game?: { name: string; prop: string; posture: "STANDING" | "SEATED" };
  how: string;
  evidence: string;
}

/** 날짜 키 YYYY-MM-DD 기준 실천 기록 (백엔드 challenge_logs 연결 전 화면 확인용) */
export interface PracticeLogs {
  rounds: Record<string, Partial<Record<Challenge["code"], number>>>; // 1분을 채운 판 수
  manualExercise: Record<string, { kind: "AEROBIC" | "STRENGTH" | "SEATED"; minutes: number }[]>; // 운동 기록 직접 입력
  diet: Record<string, { items: Record<string, boolean | null>; done: boolean }>;
  fish: Record<string, number>; // DIT-05 등푸른 생선 (주간 횟수)
  smoking: Record<string, "NO_SMOKE" | "SMOKED">;
  homeBp?: Record<string, { sbp: number; dbp: number; at: string }>; // 가정혈압 (그날 마지막 측정, SR-035)
}
