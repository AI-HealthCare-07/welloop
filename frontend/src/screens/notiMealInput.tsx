import { useEffect, useState } from "react";
import { addDays, toKey, todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import type { MealEntry } from "../types";
import { createDiet, deleteDiet, listDiets, mealFromDiet } from "../api/challenges";
import { ApiNotice, useAsync } from "../components/apiNotice";

// REQ-FOOD-002 음식명 직접 입력. DietCheck 화면에서 쓴다.
// - 한 끼에 여러 음식, 식사 구분, 실제 섭취 일시(지금이 기본, 최근 7일까지 고칠 수 있음).
// - 섭취량·단위는 받지 않는다(IN-083 폐기, 12/8).
// - 챌린지 달성·구슬과 무관하다. 달성은 아래 확인 항목을 사용자가 직접 체크한 것만 센다 (REQ-FOOD-003).
export const mealLabels: Record<MealEntry["meal"], string> = { BREAKFAST: "아침", LUNCH: "점심", DINNER: "저녁", SNACK: "간식" };
export const MEAL_ORDER: MealEntry["meal"][] = ["BREAKFAST", "LUNCH", "DINNER", "SNACK"];

const pad = (n: number) => String(n).padStart(2, "0");
export const nowLocal = () => { const d = new Date(); return `${toKey(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };

export type DayMeals = { day: string; entries: MealEntry[] };

/** 최근 7일 식사 기록. 서버 모드: GET/POST/DELETE /diet-analyses (사용자 확인한 음식만). 가짜 데이터 모드: logs.meals */
export function useMeals() {
  const { logs, setLogs, live } = useApp();
  const t = todayKey();
  const req = useAsync();
  const [liveMeals, setLiveMeals] = useState<MealEntry[]>([]);
  const reload = async () => setLiveMeals((await listDiets(addDays(t, -7))).items.map(mealFromDiet));
  useEffect(() => { if (live) req.run(reload); }, [live]); // eslint-disable-line react-hooks/exhaustive-deps

  const all: MealEntry[] = live
    ? liveMeals
    : Object.entries(logs.meals ?? {}).filter(([d]) => d >= addDays(t, -7)).flatMap(([, list]) => list);
  // 날짜별로 묶고 최근 날짜부터. 한 날짜 안에서는 먹은 시각 순
  const byDay = new Map<string, MealEntry[]>();
  for (const m of all) { const d = m.at.slice(0, 10); byDay.set(d, [...(byDay.get(d) ?? []), m]); }
  const days: DayMeals[] = [...byDay.entries()]
    .sort(([a], [b]) => b.localeCompare(a))
    .map(([day, entries]) => ({ day, entries: [...entries].sort((a, b) => a.at.localeCompare(b.at)) }));

  const create = (m: MealEntry["meal"], when: string, list: string[], source: "DIRECT" | "PHOTO_CONFIRMED") =>
    createDiet(m, new Date(when).toISOString(), list, source);
  const record = (m: MealEntry["meal"], when: string, list: string[], source: "DIRECT" | "PHOTO_CONFIRMED", done: () => void) => {
    if (live) { req.run(async () => { await create(m, when, list, source); done(); await reload(); }); return; }
    const day = when.slice(0, 10);
    const entry: MealEntry = { id: `${Date.now()}`, meal: m, at: when, foods: list };
    setLogs((l) => ({ ...l, meals: { ...(l.meals ?? {}), [day]: [...(l.meals?.[day] ?? []), entry] } }));
    done();
  };
  /** 그날 그 끼니에 남긴 기록을 모두 지운다. 서버는 한 건씩 지우므로 중간에 실패해도 남은 기록을 다시 불러온다 */
  const removeMeal = (day: string, meal: MealEntry["meal"]) => {
    if (!live) { setLogs((l) => ({ ...l, meals: { ...(l.meals ?? {}), [day]: (l.meals?.[day] ?? []).filter((m) => m.meal !== meal) } })); return; }
    const ids = liveMeals.filter((m) => m.at.slice(0, 10) === day && m.meal === meal).map((m) => Number(m.id));
    req.run(async () => {
      try { for (const id of ids) await deleteDiet(id); } finally { await reload(); }
    });
  };

  return { days, create, record, reload, removeMeal, req };
}
export type Meals = ReturnType<typeof useMeals>;

/** photoSaved: 사진에서 확인한 음식을 방금 기록했다는 안내. 저장은 DietCheck의 확인 버튼에서 한 번만 한다
 *  (이 카드가 다시 그려질 때마다 같은 기록이 또 저장되지 않게, #270 시윤 리뷰) */
export function MealInput({ meals, photoSaved, onSave }: { meals: Meals; photoSaved: string | null; onSave: () => void }) {
  const { record, req } = meals;
  const t = todayKey();
  const [meal, setMeal] = useState<MealEntry["meal"]>("LUNCH");
  const [at, setAt] = useState(nowLocal);
  const [food, setFood] = useState("");
  const [foods, setFoods] = useState<string[]>([]);
  const minAt = `${addDays(t, -7)}T00:00`;
  const maxAt = nowLocal();

  const addFood = () => {
    const f = food.trim();
    if (f && !foods.includes(f)) setFoods([...foods, f]);
    setFood("");
  };
  const save = () => { onSave(); record(meal, at, foods, "DIRECT", () => setFoods([])); };

  return (
    <div className="card">
      <h2>음식 이름 직접 적기</h2>
      {photoSaved && !req.error && <div className="notice"><span>✓</span><span>{photoSaved} 잘못 남겼다면 아래 식단 기록에서 지울 수 있어요.</span></div>}
      <div className="pills" style={{ marginBottom: 8 }}>
        {MEAL_ORDER.map((k) => (
          <button key={k} className={`pill ${meal === k ? "on" : ""}`} onClick={() => setMeal(k)}>{mealLabels[k]}</button>
        ))}
      </div>
      <label className="field">먹은 때
        <input type="datetime-local" value={at} min={minAt} max={maxAt} onChange={(e) => setAt(e.target.value || nowLocal())} />
      </label>
      <form className="grid2" style={{ marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); addFood(); }}>
        <input value={food} onChange={(e) => setFood(e.target.value)} placeholder="예: 현미밥, 된장국" aria-label="음식 이름" maxLength={30} />
        <button className="ghost" disabled={!food.trim()}>음식 추가</button>
      </form>
      {foods.length > 0 && (
        <div className="chips" style={{ marginTop: 8 }}>
          {foods.map((f) => <button key={f} className="chip" onClick={() => setFoods(foods.filter((x) => x !== f))} aria-label={`${f} 빼기`}>{f} ✕</button>)}
        </div>
      )}
      <button className="primary" style={{ width: "100%", marginTop: 8 }} disabled={foods.length === 0 || req.busy} onClick={save}>
        {mealLabels[meal]} 기록하기
      </button>
      <p className="sub" style={{ margin: "6px 0 0", fontSize: "var(--fs-xs)" }}>먹은 양은 적지 않아요. 지난 기록은 최근 7일까지 새로 남길 수 있어요. 적은 음식은 구슬·달성과 따로예요.</p>
      <ApiNotice error={req.error} />
    </div>
  );
}
