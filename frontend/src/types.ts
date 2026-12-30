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
  consent_image_processing?: boolean; // IN-005 검진 결과지 사진·PDF 처리 동의. 인식 최초 사용 전 따로 받는다 (ERD IMAGE_PROCESSING)
  consent_food_photo?: boolean; // IN-008 음식 사진을 외부 AI로 보내는 동의. 결과지 동의와 별개 (ERD FOOD_PHOTO)
  menstrual_confounder: "NONE" | "YES" | "UNKNOWN"; // Q0 통합 문항 (IN-024~025)
  last_period: "LT_3M" | "3_12M" | "GE_12M" | "NONE_OR_UNKNOWN";
  cycle_change: "NO_CHANGE" | "CHANGED" | "UNKNOWN";
  high_ldl_dx: YesNoUnknown;
  lipid_med: YesNoUnknown;
  // 초기 문진 간소화(TBD-012, #104, 챌린지 설계서 v0.3 4.2): 홍조·야간발한 빈도(IN-014·015), 불편도(IN-052),
  // 운동 습관(IN-044~046)은 묻지 않는다. 금연 의향(IN-050)은 초기 문진이 아니라 SMK-10을 시작할 때 묻는다.
  smoking: boolean; // IN-016 현재 흡연
  quit_intent: boolean | null; // IN-050. null = 아직 묻지 않음 (SMK-10 시작 화면에서 받는다)
  exercise_restriction: ExerciseRestriction; // IN-048 운동 허용 범위
  checkup: Checkup | null;
  height_cm?: number | null; // IN-041 키 (초기 건강평가 필수, §3.6)
  weight_kg?: number | null; // IN-042 체중 (초기 건강평가 필수, §3.6)
  diet_restriction?: YesNoUnknown | null; // IN-049 의료진 식이 제한 있음/없음/모름
  checkup_history?: Checkup[]; // REQ-LOG-003 이전 검사 기록 (새 검사를 넣으면 덮어쓰지 않고 쌓는다)
}

export interface Checkup {
  ldl: number | null;
  exam_date: string | null;
  tg_status: TgStatus;
  waist_cm: number | null;
  sbp: number | null;
  /** 검진 혈압 이완기 (IN-064, 요구사항 #157·ERD #155). 수축기와 둘 다 있거나 둘 다 없음 */
  dbp: number | null;
}

export interface GuidanceItem {
  icon: "check" | "info" | "diet" | "warn";
  text: string;
  /** 오늘 화면 '내 검사 결과' 카드가 같은 내용을 보여 줄 때 공통 안내에서 거르기 위한 표시 */
  kind?: "ldl_result" | "no_checkup";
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
  game?: { name: string; prop: string; posture: "STANDING" | "SEATED" | "CHAIR" };
  how: string;
  /** 왜 하는지 한두 문장. 설정 > 챌린지 근거와 출처에만 보여 준다 (REQ-CHAL-010) */
  evidence: string;
  /** 기관과 자료 이름. 자료 번호(G1 등)는 화면에 쓰지 않는다 */
  sources: string[];
}

/** 가정혈압 한 번 잰 값. at은 '방금' 잰 값의 시각(HH:MM), 지난 값은 "" */
export interface BpReading { sbp: number; dbp: number; at: string; remeasure?: boolean }

/** 날짜 키 YYYY-MM-DD 기준 실천 기록 (백엔드 challenge_logs 연결 전 화면 확인용) */
export interface PracticeLogs {
  rounds: Record<string, Partial<Record<Challenge["code"], number>>>; // 1분을 채운 판 수
  manualExercise: Record<string, { kind: "AEROBIC" | "STRENGTH" | "SEATED"; minutes: number }[]>; // 운동 기록 직접 입력
  diet: Record<string, { items: Record<string, boolean | null>; done: boolean }>;
  fish: Record<string, number>; // DIT-05 등푸른 생선 (주간 횟수)
  smoking: Record<string, "NO_SMOKE" | "SMOKED">;
  homeBp?: Record<string, BpReading>; // 가정혈압 (그날 마지막 측정, SR-035). 챌린지 안전·알림은 이 값을 쓴다
  homeBpAll?: Record<string, BpReading[]>; // 같은 날 잰 가정혈압 전부 (시간순). 그래프·주간 평균용 (logic/bpStats.ts, #275 후속)
  smokingStartedOn?: string; // SMK-10 시작일 YYYY-MM-DD (시작 화면에서 고름, 설계서 v0.3 5.3)
  meals?: Record<string, MealEntry[]>; // REQ-FOOD-002 음식명 직접 입력 (섭취 날짜 키). 섭취량은 받지 않고 구슬·달성과 무관
  bpTiming?: Record<string, BpTiming>; // 가정혈압 측정 시점 (§3.5, IN-064). 키는 homeBp와 같은 실제 측정일
  bpHold?: BpHold | null; // 혈압 안전 제한 (REQ-CHAL-002, SR-035). 재측정·의료진 확인 전까지 유지
  bpResumeConfirmedOn?: string | null; // "의료진에게 재개 확인했어요"를 누른 날 (판정·면책 근거 아님)
  waistLog?: Record<string, number>; // 허리둘레 실측 일상 기록 cm (REQ-LOG-002, §3.6)
  weightLog?: Record<string, number>; // 체중 일상 기록 kg (REQ-LOG-002, §3.6)
  sleepLog?: Record<string, SleepEntry>; // 수면·기상 시간 건강 기록 (IN-067). 키는 일어난 날, logic/sleepLog.ts
}

/** 수면 한 줄. 시각은 ISO 문자열. "잘게요"만 누르면 woke_at이 null */
export interface SleepEntry { slept_at: string | null; woke_at: string | null }

/** 혈압 측정 시점 (§3.5): 방금 / 오늘 / 1~2일 전 / 3일 이상 전 */
export type BpTiming = "NOW" | "TODAY" | "DAYS_1_2" | "DAYS_3_PLUS";

/** 혈압 안전 제한. 다음 날 저절로 풀리지 않는다 (SR-035 "재측정 거부·미실시"). */
export interface BpHold {
  reason: "HIGH" | "LOW" | "EMERGENCY";
  since: string; // YYYY-MM-DD
}

/** 식단 직접 입력 한 끼 (REQ-FOOD-002). 음식명만 받고 섭취량·단위는 받지 않는다(IN-083 폐기). */
export interface MealEntry {
  id: string;
  meal: "BREAKFAST" | "LUNCH" | "DINNER" | "SNACK";
  at: string; // 실제 섭취 일시 YYYY-MM-DDTHH:mm
  foods: string[];
}
