// 식단 영양소 분석 (REQ-FOOD-004·005 제안, 챌린지 설계서 v0.3 5.1 "영양소 분석과 부족 영양소 피드백").
// - 기준값은 「2025 한국인 영양소 섭취기준」 요약표(설계서 G19)에서 옮긴 코드 상수다 (TBD-036 ⑥: 조회 시 계산, 기준값은 코드 상수).
// - 음식별 영양성분(식약처 표준데이터, G20)과 하루 합계 계산은 서버에 아직 없다. 그래서 이 파일은 "합계가 주어졌을 때"
//   기준과 비교해 상태·안내 문장을 만드는 일만 한다. 합계는 서버가 생기면 그 응답을 넣는다.
// - 성별·나이만 쓴다. LDL-C, 진단·복약, 체중, 예측값으로 기준을 바꾸지 않는다 (검토서 6.5.2 가목).
// - 부족·많음을 가르는 비율(권장량 75% 미만, 기준 100% 초과)은 시연용 가정이다. 팀 확정 전 (TBD-036).
import type { Sex } from "../types";

export type Nutrients = { fiber: number; protein: number; calcium: number; sodium: number; satFatPct: number; cholesterol: number };
/** 하루 합계. macro는 열량 중 탄수화물·단백질·지방 비율(%). 칼로리 값 자체는 화면에 보이지 않는다 (SR-018) */
export type DayNutrition = {
  nutrients: Nutrients;
  macro: { carb: number; protein: number; fat: number };
  missingFoods: number; // 영양 정보를 찾지 못한 음식 수 (TBD-036 ⑦)
  partial: boolean; // 기록하지 않은 끼니가 있음
};

type Ref = { fiber: number; protein: number; calcium: number; sodium: number };
const AGE_BANDS = [19, 30, 50, 65, 75] as const; // 19-29, 30-49, 50-64, 65-74, 75 이상
const KDRI: Record<Sex, Ref[]> = {
  // 식이섬유 충분섭취량(g), 단백질·칼슘 권장섭취량(g, mg), 나트륨 만성질환위험감소섭취량(mg)
  FEMALE: [
    { fiber: 20, protein: 55, calcium: 650, sodium: 2300 },
    { fiber: 20, protein: 50, calcium: 650, sodium: 2300 },
    { fiber: 25, protein: 50, calcium: 750, sodium: 2300 },
    { fiber: 25, protein: 50, calcium: 750, sodium: 1900 },
    { fiber: 25, protein: 50, calcium: 750, sodium: 1800 },
  ],
  MALE: [
    { fiber: 30, protein: 65, calcium: 800, sodium: 2300 },
    { fiber: 30, protein: 65, calcium: 800, sodium: 2300 },
    { fiber: 30, protein: 60, calcium: 800, sodium: 2300 },
    { fiber: 30, protein: 60, calcium: 800, sodium: 1900 },
    { fiber: 30, protein: 60, calcium: 800, sodium: 1800 },
  ],
};
const SAT_FAT_PCT = 7; // 포화지방산: 에너지의 7% 미만 (19세 이상)
const CHOLESTEROL = 300; // 콜레스테롤: 300mg 미만 권고 (19세 이상)
const MACRO_RANGE = { carb: [50, 65], protein: [10, 20], fat: [15, 30] } as const; // 에너지적정비율(%)

const LOW_BELOW = 75; // 권장량의 이 % 미만이면 "부족해 보여요" (가정)

export function ageOn(birth: string, on: string): number {
  const [by, bm, bd] = birth.split("-").map(Number);
  const [y, m, d] = on.split("-").map(Number);
  return y - by - (m < bm || (m === bm && d < bd) ? 1 : 0);
}

/** 성별·나이별 기준. 정보가 없거나 19세 미만이면 null (가입은 만 19세 이상) */
export function kdriFor(sex: Sex | undefined, age: number | null): Ref | null {
  if (!sex || age == null || Number.isNaN(age) || age < 19) return null;
  const i = AGE_BANDS.reduce((acc, b, idx) => (age >= b ? idx : acc), 0);
  return KDRI[sex][i];
}

export type Tone = "ok" | "low" | "watch" | "none";
export type NutrientRow = { key: string; name: string; tone: Tone; word: string; pct: number; detail: string };
export type MacroRow = { key: string; name: string; pct: number; tone: Tone; word: string };

const fmt = (n: number) => n.toLocaleString("ko-KR");

export function judge(day: DayNutrition, ref: Ref, isToday: boolean) {
  const quiet = day.partial || day.missingFoods > 0; // 빠진 끼니·음식이 있으면 부족은 판단하지 않는다 (TBD-036 ⑦)
  const more = (key: keyof Ref, name: string, v: number, r: number, unit: string): NutrientRow => {
    const pct = Math.round((v / r) * 100);
    const [tone, word]: [Tone, string] = quiet ? ["none", "판단 보류"] : pct < LOW_BELOW ? ["low", "부족해 보여요"] : ["ok", "충분해요"];
    return { key, name, tone, word, pct, detail: `${fmt(v)}${unit} · 권장 ${fmt(r)}${unit}의 ${pct}%` };
  };
  const less = (key: string, name: string, v: number, r: number, detail: string): NutrientRow => {
    const pct = Math.round((v / r) * 100);
    const [tone, word]: [Tone, string] = pct > 100 ? ["watch", "많아 보여요"] : ["ok", "기준 안이에요"];
    return { key, name, tone, word, pct, detail };
  };
  const n = day.nutrients;
  const moreRows = [
    more("fiber", "식이섬유", n.fiber, ref.fiber, "g"),
    more("calcium", "칼슘", n.calcium, ref.calcium, "mg"),
    more("protein", "단백질", n.protein, ref.protein, "g"),
  ];
  const lessRows = [
    less("sodium", "나트륨", n.sodium, ref.sodium, `${fmt(n.sodium)}mg · 기준 ${fmt(ref.sodium)}mg의 ${Math.round((n.sodium / ref.sodium) * 100)}%`),
    less("satFat", "포화지방", n.satFatPct, SAT_FAT_PCT, `열량의 ${n.satFatPct}% · 기준 ${SAT_FAT_PCT}% 미만`),
    less("cholesterol", "콜레스테롤", n.cholesterol, CHOLESTEROL, `${fmt(n.cholesterol)}mg · 기준 ${CHOLESTEROL}mg의 ${Math.round((n.cholesterol / CHOLESTEROL) * 100)}%`),
  ];
  const macroRow = (key: keyof typeof MACRO_RANGE, name: string): MacroRow => {
    const pct = day.macro[key];
    const [lo, hi] = MACRO_RANGE[key];
    const [tone, word]: [Tone, string] = pct > hi ? ["watch", "많은 편이에요"] : pct < lo ? ["low", "적은 편이에요"] : ["ok", "적정해요"];
    return { key, name, pct, tone, word };
  };
  const macro = [macroRow("carb", "탄수화물"), macroRow("protein", "단백질"), macroRow("fat", "지방")];
  return { quiet, more: moreRows, less: lessRows, macro, guide: guideText(day, moreRows, lessRows, isToday) };
}

// 안내 문장: 설계서 5.1 예시 문장. 특정 식품이 콜레스테롤을 낮춘다는 표현·보충제 권유는 쓰지 않는다 (검토서 6.5.3)
const TIPS: Record<string, string> = {
  fiber: "식이섬유가 부족해 보여요. 잡곡밥이나 채소 반찬을 더해 보세요.",
  calcium: "칼슘이 부족해 보여요. 두부나 우유를 더해 보세요.",
  protein: "단백질이 부족해 보여요. 살코기·생선·콩 반찬을 더해 보세요.",
  sodium: "나트륨이 많아 보여요. 국물은 반만 드셔 보세요.",
  satFat: "포화지방이 많아 보여요. 다음 끼니는 살코기·생선·콩으로 바꿔 보세요.",
  cholesterol: "콜레스테롤이 많아 보여요. 다음 끼니는 살코기·생선·콩으로 바꿔 보세요.",
};

function guideText(day: DayNutrition, more: NutrientRow[], less: NutrientRow[], isToday: boolean): string {
  const lines: string[] = [];
  if (day.partial) lines.push(isToday ? "아직 기록하지 않은 끼니가 있어 지금까지 드신 것으로만 봤어요." : "기록하지 않은 끼니가 있어 남긴 음식으로만 봤어요.");
  const high = less.filter((r) => r.tone === "watch");
  const low = more.filter((r) => r.tone === "low");
  // 부족 판단을 보류한 날은 "고르게"라고 말할 수 없다
  const quiet = day.partial || day.missingFoods > 0;
  if (high.length === 0 && low.length === 0) lines.push(quiet ? "많아 보이는 영양소는 없어요." : isToday ? "오늘은 고르게 드셨어요." : "이날은 고르게 드셨어요.");
  // 포화지방·콜레스테롤 문장이 같으면 한 번만
  const tips = [...high, ...low].map((r) => TIPS[r.key]);
  lines.push(...tips.filter((t, i) => tips.indexOf(t) === i));
  return lines.join(" ");
}
