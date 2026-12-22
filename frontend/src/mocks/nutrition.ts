import type { DayNutrition } from "../logic/nutrition";

// 가짜 데이터 모드에서 영양소 화면 모양을 보여 주는 예시 값. 실제 음식으로 계산한 값이 아니다.
// 서버 모드에는 하루 영양 합계 API가 아직 없어 이 값을 쓰지 않는다 (TBD-036).
const SAMPLES: DayNutrition[] = [
  { nutrients: { fiber: 20, protein: 60, calcium: 390, sodium: 4100, satFatPct: 8, cholesterol: 180 }, macro: { carb: 60, protein: 17, fat: 23 }, missingFoods: 0, partial: false },
  { nutrients: { fiber: 13, protein: 71, calcium: 430, sodium: 3900, satFatPct: 11, cholesterol: 330 }, macro: { carb: 48, protein: 17, fat: 35 }, missingFoods: 0, partial: false },
  { nutrients: { fiber: 24, protein: 52, calcium: 520, sodium: 2100, satFatPct: 6, cholesterol: 190 }, macro: { carb: 63, protein: 16, fat: 21 }, missingFoods: 1, partial: false },
];

/** 날짜마다 다른 예시를 고른다. 오늘 저녁 기록 전이면 partial로 본다 */
export function sampleNutrition(day: string, meals: string[]): DayNutrition {
  const s = SAMPLES[Number(day.slice(-2)) % SAMPLES.length];
  const partial = !(meals.includes("BREAKFAST") && meals.includes("LUNCH") && meals.includes("DINNER"));
  return { ...s, partial };
}
