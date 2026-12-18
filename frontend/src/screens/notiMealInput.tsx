import { useEffect, useState } from "react";
import { addDays, shortLabel, toKey, todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import type { MealEntry } from "../types";
import { createDiet, deleteDiet, listDiets, mealFromDiet } from "../api/challenges";
import { ApiNotice, useAsync } from "../components/apiNotice";

// REQ-FOOD-002 음식명 직접 입력 (P1). DietCheck 화면에서 쓴다.
// - 한 끼에 여러 음식, 식사 구분, 실제 섭취 일시(지금이 기본, 최근 7일까지 고칠 수 있음).
// - 섭취량·단위는 받지 않는다(IN-083 폐기, 12/8). 칼로리·영양 분석·등급을 만들지 않는다.
// - 챌린지 달성·구슬과 무관하다. 달성은 아래 확인 항목을 사용자가 직접 체크한 것만 센다 (REQ-FOOD-003).
const mealLabels: Record<MealEntry["meal"], string> = { BREAKFAST: "아침", LUNCH: "점심", DINNER: "저녁", SNACK: "간식" };

const pad = (n: number) => String(n).padStart(2, "0");
const nowLocal = () => { const d = new Date(); return `${toKey(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };

/** photo: 사진에서 확인한 음식 이름과 끼니(51-1). key가 바뀔 때마다 지금 시각으로 바로 기록한다(PHOTO_CONFIRMED).
 *  "담기"만 하고 아래 기록 버튼을 한 번 더 눌러야 저장되던 것을 한 번에 끝낸다 (12/18 시연 점검) */
export function MealInput({ photo }: { photo?: { key: number; foods: string[]; meal: MealEntry["meal"] } }) {
  const { logs, setLogs, live } = useApp();
  const t = todayKey();
  // 서버 모드: GET/POST/DELETE /diet-analyses (input_source=DIRECT, 사용자 확인한 음식만)
  const req = useAsync();
  const [liveMeals, setLiveMeals] = useState<MealEntry[]>([]);
  const reload = async () => setLiveMeals((await listDiets(addDays(t, -7))).items.map(mealFromDiet));
  useEffect(() => { if (live) req.run(reload); }, [live]); // eslint-disable-line react-hooks/exhaustive-deps
  const [meal, setMeal] = useState<MealEntry["meal"]>("LUNCH");
  const [at, setAt] = useState(nowLocal);
  const [food, setFood] = useState("");
  const [foods, setFoods] = useState<string[]>([]);
  const [photoSaved, setPhotoSaved] = useState<string | null>(null);
  const minAt = `${addDays(t, -7)}T00:00`;
  const maxAt = nowLocal();

  const addFood = () => {
    const f = food.trim();
    if (f && !foods.includes(f)) setFoods([...foods, f]);
    setFood("");
  };
  const record = (m: MealEntry["meal"], when: string, list: string[], source: "DIRECT" | "PHOTO_CONFIRMED", done: () => void) => {
    if (live) { req.run(async () => { await createDiet(m, new Date(when).toISOString(), list, source); done(); await reload(); }); return; }
    const day = when.slice(0, 10);
    const entry: MealEntry = { id: `${Date.now()}`, meal: m, at: when, foods: list };
    setLogs((l) => ({ ...l, meals: { ...(l.meals ?? {}), [day]: [...(l.meals?.[day] ?? []), entry] } }));
    done();
  };
  const save = () => { setPhotoSaved(null); record(meal, at, foods, "DIRECT", () => setFoods([])); };
  useEffect(() => {
    if (!photo || photo.foods.length === 0) return;
    const list = photo.foods.slice(0, 30);
    record(photo.meal, nowLocal(), list, "PHOTO_CONFIRMED", () => setPhotoSaved(`${mealLabels[photo.meal]} 기록으로 남겼어요: ${list.join(", ")}.`));
  }, [photo?.key]); // eslint-disable-line react-hooks/exhaustive-deps
  const remove = (day: string, id: string) =>
    live ? req.run(async () => { await deleteDiet(Number(id)); await reload(); }) : setLogs((l) => ({ ...l, meals: { ...(l.meals ?? {}), [day]: (l.meals?.[day] ?? []).filter((m) => m.id !== id) } }));

  const recent = live ? liveMeals.map((m) => ({ d: m.at.slice(0, 10), m })).sort((a, b) => b.m.at.localeCompare(a.m.at)) : Object.entries(logs.meals ?? {})
    .filter(([d]) => d >= addDays(t, -7))
    .flatMap(([d, list]) => list.map((m) => ({ d, m })))
    .sort((a, b) => b.m.at.localeCompare(a.m.at));

  return (
    <div className="card">
      <h2>음식 이름 직접 적기 <span className="chip">P1</span></h2>
      {photoSaved && !req.error && <div className="notice"><span>✓</span><span>{photoSaved} 잘못 남겼다면 아래 기록에서 지울 수 있어요.</span></div>}
      <div className="pills" style={{ marginBottom: 8 }}>
        {(Object.keys(mealLabels) as MealEntry["meal"][]).map((k) => (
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
      {recent.length > 0 && (
        <div style={{ marginTop: 8 }}>
          {recent.map(({ d, m }) => (
            <div key={m.id} className="diet-row">
              <div style={{ minWidth: 0 }}>
                <div className="t">{shortLabel(d)} {mealLabels[m.meal]} · {m.at.slice(11)}</div>
                <div className="d">{m.foods.join(", ")}</div>
              </div>
              <button className="link" onClick={() => remove(d, m.id)}>지우기</button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
