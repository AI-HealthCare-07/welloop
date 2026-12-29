// 백엔드 연결 전 가짜 데이터. 실제 사용자 데이터가 아니다.
import type { Assessment, Challenge, PracticeLogs, Profile } from "../types";
import { addDays, shortLabel, todayKey, weekKeys } from "../logic/dates";

export const defaultProfile: Profile = { sex: "FEMALE", birth_date: "1975-03-15" };

export const defaultAssessment: Assessment = {
  consent_health_data: false,
  consent_image_processing: false,
  consent_food_photo: false,
  menstrual_confounder: "NONE",
  last_period: "LT_3M",
  cycle_change: "UNKNOWN",
  high_ldl_dx: "NO",
  lipid_med: "NO",
  smoking: true,
  quit_intent: true, // 가짜 사용자는 이미 SMK-10을 시작하며 답한 상태 (아래 출석 기록과 맞춤)
  exercise_restriction: "NONE",
  checkup: { ldl: 142, exam_date: "2026-06-12", tg_status: "LT_400", waist_cm: 84, sbp: 128, dbp: 82 },
};

// 챌린지 설계서 v0.3 MVP 5개 (DIT-10, ACT-11·12·13, SMK-10). 목록 순서는 추천 순서와 별개다.
export const challenges: Challenge[] = [
  {
    code: "DIT-10", title: "식단 사진 기록", category: "DIET", type: "DAILY_CHECKLIST", levels: [3, 5, 7], unit: "일",
    how: "하루 식단을 기록하고 확인 항목 5개를 체크해요. 사진은 음식명을 찾는 데만 쓰고 남기지 않아요.",
    evidence: "포화지방·트랜스지방은 줄이고 식이섬유는 챙기라는 권고와 하루 나트륨 기준에서 확인 항목을 골랐어요.",
    sources: ["한국지질·동맥경화학회, 이상지질혈증 진료지침 제5판(2022)", "보건복지부·한국영양학회, 한국인 영양소 섭취기준(2020)"],
  },
  {
    code: "ACT-11", title: "제자리 걷기", category: "ACTIVITY", type: "WEEKLY_TOTAL", levels: [60, 100, 150], unit: "분",
    game: { name: "연탄재 밟아 부수기", prop: "⚫", posture: "STANDING" },
    how: "휴대폰을 바지 주머니에 넣고 1분 동안 팔을 흔들며 제자리 걷기를 해요. 연탄재 밟는 소리와 응원으로 함께해요. 의자 등받이를 잡아도 돼요.",
    evidence: "조금이라도 더 움직이고 앉아 있는 시간을 줄이라는 권고를 따랐어요. 주 60 → 100 → 150분은 서비스가 정한 목표예요. 150분은 중강도 유산소 권장량에서 숫자만 빌렸어요.",
    sources: ["보건복지부·한국건강증진개발원, 한국인을 위한 신체활동 지침서(2023)", "미국심장학회·미국심장협회(ACC/AHA), 심혈관질환 1차 예방 지침(2019)"],
  },
  {
    code: "ACT-12", title: "의자에 앉았다 일어나기", category: "ACTIVITY", type: "WEEKLY_DAYS", levels: [1, 2, 3], unit: "일",
    game: { name: "딱지치기", prop: "🟥", posture: "CHAIR" },
    how: "휴대폰을 바지 주머니에 넣고 1분 동안 튼튼한 의자에 앉았다 일어나요. 횟수는 소리로 알려 줘요. 무릎을 짚거나 팔걸이를 잡아도 돼요.",
    evidence: "근력 운동을 주 2일 이상 하라는 권고를 따랐어요.",
    sources: ["세계보건기구(WHO), 신체활동·좌식행동 지침(2020)", "보건복지부·한국건강증진개발원, 한국인을 위한 신체활동 지침서(2023)"],
  },
  {
    code: "ACT-13", title: "앉아서 팔 들기", category: "ACTIVITY", type: "WEEKLY_DAYS", levels: [3, 5, 5], unit: "일",
    game: { name: "주번의 칠판 지우기", prop: "🧽", posture: "SEATED" },
    how: "의자에 앉아 휴대폰을 손에 쥐고(한 손이나 두 손) 1분 동안 칠판을 지우듯 팔을 좌우로 크게 움직여요. 불편하면 어깨 높이까지만 올려도 돼요. 횟수는 소리로 알려 줘요. 운동 범위가 제한된 분도 할 수 있어요.",
    evidence: "운동 범위가 제한된 분도 앉아서 할 수 있게 고른 가벼운 활동이에요. 주 3 → 5일은 서비스가 정한 목표예요.",
    sources: ["보건복지부·한국건강증진개발원, 한국인을 위한 신체활동 지침서(2023)"],
  },
  {
    code: "SMK-10", title: "금연 연속 일수", category: "SMOKING", type: "STREAK", levels: null, unit: "일",
    how: "하루 한 번 \"피우지 않았어요 / 피웠어요\"를 눌러 출석부에 남겨요. 개비 수는 받지 않아요.",
    evidence: "흡연하는 모든 분께 금연을 강하게 권하는 권고를 따랐어요.",
    sources: ["한국지질·동맥경화학회, 이상지질혈증 진료지침 제5판(2022)"],
  },
];

// 식단 확인 항목 (설계서 5.1). DIT-05 등푸른 생선은 주간 횟수라 하루 달성률에 넣지 않는다.
export const dietItems = [
  { code: "DIT-01", label: "기름진 고기 대신 살코기·생선·콩", rule: "한 끼 이상 바꿈" },
  { code: "DIT-02", label: "튀김·과자·빵 쉬는 날", rule: "그날 먹지 않음" },
  { code: "DIT-03", label: "잡곡밥·통곡물 한 끼", rule: "한 끼 이상" },
  { code: "DIT-04", label: "채소 반찬", rule: "두 끼 이상" },
  { code: "DIT-06", label: "국물은 먹지 않거나 반만", rule: "국·찌개 국물 반 이하" },
];

/** 예시 주간 달성률. 라벨은 이번 주 월요일까지 5주 (마지막이 이번 주). 미기록은 0%가 아니다 (REQ-DASH-005)
 *  지난 4주는 예시값, 이번 주는 오늘 화면과 같은 실제 계산값(0~1, overallWeekRate)을 받는다 */
const sampleRates = [55, null, 72, 100];
export function weeklyRates(thisWeek: number | null, base = todayKey()): { week: string; rate: number | null }[] {
  const monday = weekKeys(base)[0];
  const rates = [...sampleRates, thisWeek == null ? null : Math.round(thisWeek * 100)];
  return rates.map((rate, i) => ({ week: shortLabel(addDays(monday, (i - (rates.length - 1)) * 7)), rate }));
}

// 알림 유형 (요구사항 4.9 표). ACHIEVEMENT·COMMUNITY는 유형 자리만 잡아 두고 아직 만들지 않는다.
export type NotiKind = "CHALLENGE" | "RECORD" | "CHECKUP" | "WEEKLY" | "ACHIEVEMENT" | "COMMUNITY";

// 알림 템플릿 (REQ-NOTI-007, 문구 확정은 TBD-025). 검진·주간 요약·실천 독려는 logic/notiRules.ts가
// 지금 상태(검사일·기록·안전 제한)로 문구를 채우거나 숨긴다.
export const notifications: { id: number; kind: NotiKind; text: string; at: string }[] = [
  { id: 1, kind: "CHALLENGE", text: "오늘 기록할 챌린지가 있어요. 1분이면 돼요.", at: "오늘 09:00" },
  { id: 2, kind: "RECORD", text: "이번 주 혈압을 2일 더 재면 평균을 볼 수 있어요.", at: "어제 20:00" },
  { id: 3, kind: "CHECKUP", text: "지질검사 시기 안내예요. 의료진 권고가 있으면 그에 따르세요.", at: "검진 안내" },
  { id: 4, kind: "WEEKLY", text: "지난주 생활통지표가 나왔어요.", at: "월요일" },
];

// 화면에 숫자가 보이도록 지난 기록 몇 개를 미리 넣어 둔다 (가짜).
function seedLogs(): PracticeLogs {
  const t = todayKey();
  const d = (n: number) => addDays(t, -n);
  const smoking: PracticeLogs["smoking"] = {};
  for (let i = 1; i <= 40; i++) if (i !== 13 && i !== 27) smoking[d(i)] = "NO_SMOKE";
  smoking[d(13)] = "SMOKED";
  return {
    rounds: { [d(1)]: { "ACT-11": 6, "ACT-12": 2 }, [d(2)]: { "ACT-11": 10 }, [d(4)]: { "ACT-11": 8, "ACT-13": 3 }, [d(9)]: { "ACT-11": 9 } },
    manualExercise: { [d(3)]: [{ kind: "AEROBIC", minutes: 20 }] },
    diet: {
      [d(1)]: { items: { "DIT-01": true, "DIT-02": true, "DIT-03": false, "DIT-04": true, "DIT-06": true }, done: true },
      [d(2)]: { items: { "DIT-01": true, "DIT-02": false, "DIT-03": true, "DIT-04": true, "DIT-06": false }, done: true },
      [d(8)]: { items: { "DIT-01": true, "DIT-02": true, "DIT-03": true, "DIT-04": true, "DIT-06": true }, done: true },
    },
    fish: { [d(2)]: 1 },
    smoking,
    smokingStartedOn: d(40),
  };
}
export const seededLogs = seedLogs();
