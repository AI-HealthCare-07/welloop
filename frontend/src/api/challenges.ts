// 챌린지 추천·배정·진행(32~35), 식단 확인(36-1~36-3), 실천 기록(36·37), 구슬·생활통지표(43·43-1), 식단 기록(51-1·52~53) + 매퍼.
import { http } from "./client";
import type {
  ActiveItem, ActiveList, ActivityLogRequest, ActivityLogResponse, AssignedItem, ChallengeCode, Checklist, Diet, DietInputSource, DietNutrition,
  GamificationSummary, Marbles, MealType, ModifyResponse, Page, PhotoRecognizeResponse, Recommendations, TransitionList, YN,
} from "./types";
import { challenges as META } from "../mocks/data";
import type { ChallengeView, WeeklyProgress } from "../logic/challenges";
import type { DayNutrition } from "../logic/nutrition";
import type { MealEntry } from "../types";
import { toKey } from "../logic/dates";

// ── API ──
export const getRecommendations = () => http.get<Recommendations>("/challenges/recommendations");
export const getActive = () => http.get<ActiveList>("/challenges/active");
export const assign = (selections: { challenge_id: number; level?: number; quit_intention?: YN | null; started_on?: string | null }[]) =>
  http.post<{ assigned_items: AssignedItem[] }>("/challenges/active", { selections });
export const modify = (userChallengeId: number, body: { action: "STOP" | "PAUSE" | "RESUME" | "CHANGE_LEVEL" | "REPLACE"; new_level?: number; new_challenge_id?: number }) =>
  http.patch<ModifyResponse>(`/challenges/active/${userChallengeId}`, body);
export const getTransition = () => http.get<TransitionList>("/challenges/weekly-transition");
export const postTransition = (decisions: { user_challenge_id: number; status: "ACCEPTED" | "DECLINED"; suggestion_id?: number | null; suggestion_type?: string | null }[]) =>
  http.post<{ processed_count: number; accepted_count: number; effective_from_monday: string }>("/challenges/weekly-transition", { decisions });

export const getChecklist = (ucId: number, date: string) => http.get<Checklist>(`/challenges/active/${ucId}/checklist`, { date });
export const putChecklistItems = (ucId: number, date: string, kept: string[]) =>
  http.put<Checklist>(`/challenges/active/${ucId}/checklist-items`, { log_date: date, kept_item_codes: kept, suggested_item_codes: [] });
export const closeChecklist = (ucId: number, date: string) => http.post<Checklist>(`/challenges/active/${ucId}/checklist/close`, { log_date: date });

export const postActivity = (body: ActivityLogRequest) => http.post<ActivityLogResponse>("/activity-logs", body);

export const getMarbles = () => http.get<Marbles>("/marbles");
export const getGamification = () => http.get<GamificationSummary>("/gamification/summary");

export const listDiets = (fromDate: string) => http.get<Page<Diet>>("/diet-analyses", { from_date: fromDate, size: 100 });
export const createDiet = (meal: MealType, eatenAt: string, foods: string[], source: DietInputSource = "DIRECT") =>
  http.post<Diet>("/diet-analyses", { input_source: source, is_user_confirmed: true, meal_type: meal, eaten_at: eatenAt, foods: foods.map((f) => ({ food_name: f })) });
/** 51-1 식단 사진에서 음식 이름 후보만 찾기 (미저장). 사진은 화면에서 줄이고 메타데이터를 지운 JPEG로 보낸다 */
export const recognizeFoodPhoto = (image: Blob) => {
  const form = new FormData();
  form.append("image", image, "meal.jpg");
  return http.postForm<PhotoRecognizeResponse>("/diet-analyses/photo-recognize", form);
};
export const deleteDiet = (id: number) => http.del(`/diet-analyses/${id}`);
export const getDietNutrition = (day: string) => http.get<DietNutrition>("/diet-analyses/nutrition", { meal_date: day });

// ── 집 운동 종목 (백엔드 마이그레이션 초기 데이터, challenge_rules.HOME_EXERCISE_TYPE_BY_CODE) ──
export const HOME_EXERCISE: Record<"ACT-11" | "ACT-12" | "ACT-13", { id: number; intensity: "LIGHT" | "MODERATE" }> = {
  "ACT-11": { id: 11, intensity: "LIGHT" },
  "ACT-12": { id: 12, intensity: "MODERATE" },
  "ACT-13": { id: 13, intensity: "LIGHT" },
};

// ── 매퍼 ──
/** 추천 응답(잠금 사유·근거 포함) → 화면 ChallengeView. 단계 목표·게임 설명은 화면 상수(mocks/data)에서 가져온다. */
export function viewsFromServer(rec: Recommendations | null, active: ActiveList | null): ChallengeView[] {
  if (!rec) return [];
  const out: ChallengeView[] = [];
  const meta = (code: ChallengeCode) => META.find((c) => c.code === code);
  for (const r of rec.recommended_items) {
    const m = meta(r.code);
    if (!m) continue;
    out.push({ ...m, title: r.title, reason: r.priority_reason, recommended: r.is_recommended, preselect: r.is_preselected, locked: null });
  }
  for (const x of rec.excluded_items) {
    const m = meta(x.code);
    if (!m) continue;
    out.push({ ...m, title: x.title, reason: null, recommended: false, preselect: false, locked: x.excluded_message, lockKind: x.lock_kind === "BP" ? "BP" : "RESTRICTION" });
  }
  // 진행 중인데 추천 목록에 없는 챌린지(예: 흡연 답을 바꾼 뒤의 SMK-10)도 보여 준다
  for (const a of active?.items ?? []) {
    if (a.status === "ENDED" || out.some((v) => v.code === a.code)) continue;
    const m = meta(a.code);
    if (m) out.push({ ...m, title: a.title, reason: null, recommended: false, preselect: false, locked: a.status === "SAFETY_HOLD" ? (a.status_notice ?? "지금은 쉬어요") : null, lockKind: a.status === "SAFETY_HOLD" ? "BP" : undefined });
  }
  return out;
}

export const challengeIdOf = (rec: Recommendations | null, code: ChallengeCode): number | null =>
  rec?.recommended_items.find((r) => r.code === code)?.challenge_id ?? rec?.excluded_items.find((r) => r.code === code)?.challenge_id ?? null;

/** 진행 현황 항목 → 이번 주 진행 표시. 미집계는 rate null(0%가 아님, REQ-DASH-005). */
export function progressFromActive(a: ActiveItem | undefined): WeeklyProgress {
  if (!a) return { value: 0, target: null, rate: null, label: "아직 시작 전이에요" };
  const target = a.target_value;
  const rate = a.achievement_rate == null ? null : Math.min(a.achievement_rate / 100, 1);
  if (a.code === "SMK-10") return { value: a.streak_days ?? 0, target: null, rate: null, label: `개근 ${a.streak_days ?? 0}일째 · 정근 ${a.total_days ?? 0}일` };
  if (a.code === "DIT-10") {
    const days = a.weekly_recorded_days ?? 0;
    if (rate == null || !days) return { value: 0, target, rate: null, label: `아직 기록 없음 · 목표 주 ${target}일` };
    return { value: days, target, rate, label: `${days}일 기록 · 목표 주 ${target}일` };
  }
  const unit = a.unit ?? (a.goal_type === "WEEKLY_TOTAL" ? "분" : "일");
  if (rate == null || !a.actual_value) return { value: 0, target, rate: null, label: `아직 기록 없음 · 목표 주 ${target}${unit}` };
  return { value: a.actual_value, target, rate, label: `${a.actual_value}${unit} / 주 ${target}${unit}` };
}

export function todayStatusFromActive(a: ActiveItem | undefined): string {
  if (!a) return "오늘 기록 전";
  if (a.code === "DIT-10") return a.is_today_closed ? "오늘 확인했어요" : "오늘 확인 전";
  if (a.code === "SMK-10") return a.today_is_done === true ? "오늘 출석" : a.today_is_done === false ? "다시 시작해요" : "오늘 기록 전";
  return a.weekly_rounds ? `이번 주 ${a.weekly_rounds}판` : "오늘 아직";
}

export function marblesFromServer(m: Marbles | null) {
  const b = m?.by_type ?? { glass: 0, cider_green: 0, amber: 0 };
  return { glass: b.glass, cider: b.cider_green, amber: b.amber, total: m?.total_collected_marbles ?? b.glass + b.cider_green + b.amber };
}

export function mealFromDiet(d: Diet): MealEntry {
  const at = new Date(d.eaten_at);
  const pad = (n: number) => String(n).padStart(2, "0");
  return { id: String(d.diet_analysis_id), meal: d.meal_type, at: `${toKey(at)}T${pad(at.getHours())}:${pad(at.getMinutes())}`, foods: d.foods.map((f) => f.food_name) };
}

/** 하루 영양소 합계 → 화면 판단에 넣는 모양. 아침·점심·저녁이 모두 있어야 하루치로 본다 */
export function dayNutritionFromServer(d: DietNutrition): DayNutrition {
  const n = d.nutrients, m = d.missing_values;
  return {
    nutrients: { fiber: n.fiber_g, protein: n.protein_g, calcium: n.calcium_mg, sodium: n.sodium_mg, satFatPct: n.saturated_fat_energy_pct, cholesterol: n.cholesterol_mg },
    noneFound: d.food_count > 0 && d.found_food_count === 0,
    missingFoods: d.unknown_foods.length,
    missingNames: d.unknown_foods,
    missingBy: { fiber: m.fiber_g, protein: m.protein_g, calcium: m.calcium_mg, sodium: m.sodium_mg, satFatPct: m.saturated_fat_energy_pct, cholesterol: m.cholesterol_mg },
    partial: !(["BREAKFAST", "LUNCH", "DINNER"] as const).every((k) => d.recorded_meals.includes(k)),
  };
}
