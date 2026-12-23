// 식단 영양소 분석 (REQ-FOOD-004·005 제안, 챌린지 설계서 v0.3 5.1 "영양소 분석과 부족 영양소 피드백").
// - 기준값은 「2025 한국인 영양소 섭취기준」 요약표(설계서 G19)에서 옮긴 코드 상수다 (TBD-036 ⑥: 조회 시 계산, 기준값은 코드 상수).
// - 음식별 영양성분(식약처 표준데이터, G20)과 하루 합계는 서버가 계산한다 (GET /diet-analyses/nutrition).
//   이 파일은 그 합계를 기준과 비교해 상태·안내 문장을 만드는 일만 한다.
// - 성별·나이만 쓴다. LDL-C, 진단·복약, 체중, 예측값으로 기준을 바꾸지 않는다 (검토서 6.5.2 가목).
// - 부족은 평균필요량(단백질·칼슘, 설계서 5.1 표)보다 적을 때만 말한다. 식이섬유는 평균필요량이 없어(충분섭취량만) 부족이라 하지 않고 비율만 알린다.
//   많음은 기준을 넘었을 때(포화지방·콜레스테롤은 "미만" 기준이라 같아도 넘은 것). 팀 확정 전 (TBD-036, #270 시윤 리뷰).
// - 섭취기준 값은 공식 값이지만, 하루 추정값을 그 값과 견줘 안내하는 방식은 서비스 운영 기준이다(영양 상태 판정이 아님). 그래서 문구는 단정하지 않는다.
import type { Sex } from "../types";

export type Nutrients = { fiber: number; protein: number; calcium: number; sodium: number; satFatPct: number | null; cholesterol: number };
/** 하루 합계. 칼로리 값은 화면에 보이지 않는다 (SR-018) */
export type DayNutrition = {
  nutrients: Nutrients;
  missingFoods: number; // 영양 정보를 찾지 못한 음식 수 (TBD-036 ⑦)
  noneFound?: boolean; // 찾은 음식이 하나도 없음. 합계 0을 보여 주지 않는다
  missingNames?: string[]; // 그 음식 이름
  missingBy?: Partial<Record<keyof Nutrients, number>>; // 음식은 찾았지만 그 영양소 값만 자료에 없는 음식 수. 값은 0으로 보지 않는다
  partial: boolean; // 기록하지 않은 끼니가 있음
};

type Ref = { fiber: number; protein: number; calcium: number; sodium: number };
/** 평균필요량 (단백질 g, 칼슘 mg). KDRI와 같은 순서 */
type Ear = { protein: number; calcium: number };
const EAR: Record<Sex, Ear[]> = {
  FEMALE: [{ protein: 45, calcium: 500 }, { protein: 40, calcium: 500 }, { protein: 40, calcium: 650 }, { protein: 40, calcium: 600 }, { protein: 40, calcium: 600 }],
  MALE: [{ protein: 50, calcium: 650 }, { protein: 50, calcium: 650 }, { protein: 50, calcium: 650 }, { protein: 50, calcium: 650 }, { protein: 50, calcium: 650 }],
};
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

export function ageOn(birth: string, on: string): number {
  const [by, bm, bd] = birth.split("-").map(Number);
  const [y, m, d] = on.split("-").map(Number);
  return y - by - (m < bm || (m === bm && d < bd) ? 1 : 0);
}

/** 성별·나이별 기준. 정보가 없거나 19세 미만이면 null (가입은 만 19세 이상) */
export function kdriFor(sex: Sex | undefined, age: number | null): (Ref & { ear: Ear }) | null {
  if (!sex || age == null || Number.isNaN(age) || age < 19) return null;
  const i = AGE_BANDS.reduce((acc, b, idx) => (age >= b ? idx : acc), 0);
  return { ...KDRI[sex][i], ear: EAR[sex][i] };
}

export type Tone = "ok" | "low" | "tip" | "watch" | "none";
export type NutrientRow = { key: string; name: string; tone: Tone; word: string; pct: number; earPct?: number; detail: string };

const fmt = (n: number) => n.toLocaleString("ko-KR");

export function judge(day: DayNutrition, ref: Ref & { ear: Ear }, isToday: boolean) {
  // 빠진 끼니·음식이 있으면 부족도 "충분·기준 안"도 말하지 않는다. 이미 기준을 넘은 나트륨·콜레스테롤만 알린다 (TBD-036 ⑦)
  const quiet = day.partial || day.missingFoods > 0;
  // 값이 없는 음식이 있는 영양소는 그 영양소만 같은 규칙으로 보류한다
  const lacks = (key: keyof Nutrients) => (day.missingBy?.[key] ?? 0) > 0;
  const hold = (key: keyof Nutrients) => quiet || lacks(key) || day.nutrients[key] == null;
  const n = day.nutrients;
  const fat = n.satFatPct; // null이면 열량을 아는 음식이 없어 비율을 낼 수 없다
  const HOLD: [Tone, string] = ["none", "판단 보류"];
  const more = (key: "protein" | "calcium", name: string, unit: string): NutrientRow => {
    const v = n[key], r = ref[key], ear = ref.ear[key];
    const [tone, word]: [Tone, string] = hold(key) ? HOLD : v < ear ? ["low", "부족해 보여요"] : v < r ? ["ok", "권장량에 가까워 보여요"] : ["ok", "권장량만큼 드신 것 같아요"];
    return { key, name, tone, word, pct: (v / r) * 100, earPct: (ear / r) * 100, detail: `${fmt(v)}${unit} · 평균필요량 ${fmt(ear)}${unit} · 권장량 ${fmt(r)}${unit}` };
  };
  // 충분섭취량은 이보다 적어도 부족하다고 볼 수 없는 값이라 비율만 알린다
  const fiberPct = (n.fiber / ref.fiber) * 100;
  const fiber: NutrientRow = {
    key: "fiber", name: "식이섬유", pct: fiberPct,
    ...(hold("fiber") ? { tone: "none" as Tone, word: "판단 보류" } : n.fiber < ref.fiber ? { tone: "tip" as Tone, word: "더 챙겨 보세요" } : { tone: "ok" as Tone, word: "기준만큼 드신 것 같아요" }),
    detail: `${fmt(n.fiber)}g · 충분섭취량 ${fmt(ref.fiber)}g의 ${Math.floor(fiberPct)}%`,
  };
  // over는 반올림하지 않은 값으로 가른다. 나트륨은 기준까지, 포화지방·콜레스테롤은 "미만"이라 기준과 같아도 넘은 것으로 본다
  const less = (key: keyof Nutrients, name: string, v: number, r: number, over: boolean, detail: string): NutrientRow => {
    const [tone, word]: [Tone, string] = over ? ["watch", "많아 보여요"] : hold(key) ? HOLD : ["ok", "기준 안으로 보여요"];
    return { key, name, tone, word, pct: (v / r) * 100, detail };
  };
  const moreRows = [fiber, more("calcium", "칼슘", "mg"), more("protein", "단백질", "g")];
  const lessRows = [
    less("sodium", "나트륨", n.sodium, ref.sodium, n.sodium > ref.sodium, `${fmt(n.sodium)}mg · 기준 ${fmt(ref.sodium)}mg 이하`),
    // 포화지방은 하루 열량 중 비율이라 빠진 끼니·값이 있으면 달라질 수 있어 넘었다고도 하지 않는다
    less("satFatPct", "포화지방", fat ?? 0, SAT_FAT_PCT, fat != null && !hold("satFatPct") && fat >= SAT_FAT_PCT, `${fat == null ? "계산할 음식이 없어요" : `열량의 ${fat}%`} · 기준 ${SAT_FAT_PCT}% 미만`),
    less("cholesterol", "콜레스테롤", n.cholesterol, CHOLESTEROL, n.cholesterol >= CHOLESTEROL, `${fmt(n.cholesterol)}mg · 기준 ${CHOLESTEROL}mg 미만`),
  ];
  // 끼니·음식은 다 있는데 값만 빠진 영양소 이름. 이미 "많아 보여요"인 것은 뺀다
  const lacking = quiet ? [] : [...moreRows, ...lessRows].filter((r) => r.tone === "none").map((r) => r.name);
  return { quiet, lacking, more: moreRows, less: lessRows, guide: guideText(day, moreRows, lessRows, isToday) };
}

// 안내 문장: 설계서 5.1 예시 문장. 특정 식품이 콜레스테롤을 낮춘다는 표현·보충제 권유는 쓰지 않는다 (검토서 6.5.3)
const TIPS: Record<string, string> = {
  fiber: "식이섬유는 기준보다 적어 보여요. 잡곡밥이나 채소 반찬을 더해 보세요.",
  calcium: "칼슘이 부족해 보여요. 두부나 우유를 더해 보세요.",
  protein: "단백질이 부족해 보여요. 살코기·생선·콩 반찬을 더해 보세요.",
  sodium: "나트륨이 많아 보여요. 국물은 반만 드셔 보세요.",
  satFatPct: "포화지방이 많아 보여요. 다음 끼니는 살코기·생선·콩으로 바꿔 보세요.",
  cholesterol: "콜레스테롤이 많아 보여요. 다음 끼니는 살코기·생선·콩으로 바꿔 보세요.",
};

function guideText(day: DayNutrition, more: NutrientRow[], less: NutrientRow[], isToday: boolean): string {
  const lines: string[] = [];
  if (day.partial) lines.push(isToday ? "아직 기록하지 않은 끼니가 있어 지금까지 드신 것으로만 봤어요." : "기록하지 않은 끼니가 있어 남긴 음식으로만 봤어요.");
  const high = less.filter((r) => r.tone === "watch");
  const low = more.filter((r) => r.tone === "low" || r.tone === "tip").sort((a, b) => Number(b.tone === "low") - Number(a.tone === "low"));
  // 보류한 영양소가 하나라도 있으면 "고르게"라고 말할 수 없다
  const held = [...more, ...less].filter((r) => r.tone === "none").length;
  if (high.length === 0 && low.length === 0) lines.push(held === more.length + less.length ? "아직 영양소를 판단하지 않았어요." : held > 0 ? "판단한 영양소 중에는 부족하거나 많아 보이는 것이 없어요." : isToday ? "오늘은 고르게 드신 것 같아요." : "이날은 고르게 드신 것 같아요.");
  // 포화지방·콜레스테롤 문장이 같으면 한 번만
  const tips = [...high, ...low].map((r) => TIPS[r.key]);
  lines.push(...tips.filter((t, i) => tips.indexOf(t) === i));
  return lines.join(" ");
}
