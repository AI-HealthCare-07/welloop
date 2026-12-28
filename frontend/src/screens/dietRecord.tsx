import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { fromKey, todayKey } from "../logic/dates";
import { dayNutritionFromServer, getDietNutrition } from "../api/challenges";
import { ageOn, judge, kdriFor, type DayNutrition, type NutrientRow } from "../logic/nutrition";
import { sampleNutrition } from "../mocks/nutrition";
import { useApp } from "../state/AppState";
import type { MealEntry } from "../types";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { MEAL_ORDER, mealLabels, type DayMeals, type Meals } from "./notiMealInput";

// 식단 기록 (REQ-FOOD-002·004·005, 챌린지 설계서 v0.3 5.1). 데모(2026-12-21 은지) 그대로:
// - 날짜별 목록, 최근 3일만 보이고 "더보기"로 나머지. 날짜를 누르면 그날 식단 · 오늘의 영양안내 · 오늘의 영양소.
// - 영양소는 성별·나이 기준(2025 KDRI)과 비교한다. 하루 합계는 서버가 계산하고,
//   가짜 데이터 모드에서는 화면 모양을 보이는 예시 값을 쓴다 (mocks/nutrition.ts).
// - 칼로리·점수·식사 등급은 보여 주지 않고, 많아 보이는 영양소도 빨간 경고 대신 주황 글자로만 (SR-018, SR-034).

const DOW = ["일", "월", "화", "수", "목", "금", "토"];
export const dayLabel = (k: string) => { const d = fromKey(k); return `${d.getMonth() + 1}월 ${d.getDate()}일 (${DOW[d.getDay()]})`; };
const SHOW = 3;

const Chevron = ({ d }: { d: string }) => (
  <svg width="18" height="18" viewBox="0 0 20 20" aria-hidden><path d={d} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
);

/** 식단 기록 카드: 날짜 줄을 누르면 onOpen(날짜) */
export function DietRecordCard({ days, onOpen }: { days: DayMeals[]; onOpen: (day: string) => void }) {
  const [more, setMore] = useState(false);
  const t = todayKey();
  const shown = more ? days : days.slice(0, SHOW);
  return (
    <div className="card">
      <h2>식단 기록</h2>
      {days.length === 0 ? (
        <p className="sub" style={{ margin: 0 }}>아직 남긴 기록이 없어요. 사진이나 음식 이름으로 남겨 보세요.</p>
      ) : (
        <>
          <p className="sub" style={{ margin: "0 0 4px" }}>날짜를 누르면 그날 식단과 영양 안내를 볼 수 있어요.</p>
          {shown.map(({ day, entries }) => {
            const eaten = MEAL_ORDER.filter((m) => entries.some((e) => e.meal === m));
            const count = new Set(entries.flatMap((e) => e.foods)).size;
            return (
              <button key={day} className="drec-row" onClick={() => onOpen(day)}>
                <span className="drec-main">
                  <span className="t">{dayLabel(day)} {day === t && <span className="chip solid">오늘</span>}</span>
                  <span className="d">{eaten.map((m) => mealLabels[m]).join(" · ")} · 음식 {count}가지</span>
                </span>
                <Chevron d="M7 4l6 6-6 6" />
              </button>
            );
          })}
          {days.length > SHOW && (
            <button className="drec-more" aria-expanded={more} onClick={() => setMore(!more)}>
              {more ? "접기" : "더보기"} <Chevron d={more ? "M4 13l6-6 6 6" : "M4 7l6 6 6-6"} />
            </button>
          )}
        </>
      )}
    </div>
  );
}

/** 한 끼에 남긴 음식. 같은 이름은 한 번만 */
const foodsOf = (day: DayMeals, meal: MealEntry["meal"]) => [...new Set(day.entries.filter((e) => e.meal === meal).flatMap((e) => e.foods))];

/** 서버가 계산한 하루 영양소 합계. 기록을 지우거나 더하면 다시 받는다 */
function useDayNutrition(live: boolean, day: DayMeals) {
  const [got, setGot] = useState<{ key: string; data: DayNutrition } | null>(null);
  const [tries, setTries] = useState(0);
  const { error, run } = useAsync();
  const key = `${day.day}:${day.entries.map((e) => e.id).join(",")}`;
  useEffect(() => {
    if (!live) return;
    let stale = false;
    run(async () => {
      const data = dayNutritionFromServer(await getDietNutrition(day.day));
      if (!stale) setGot({ key, data });
    });
    return () => { stale = true; };
  }, [live, key, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data: got?.key === key ? got.data : null, error, retry: () => setTries((n) => n + 1) };
}

/** 그날 식단: 끼니별 음식 · 오늘의 영양안내 · 오늘의 영양소 */
export function DietDayView({ day, meals, onBack }: { day: DayMeals; meals: Meals; onBack: () => void }) {
  const nav = useNavigate();
  const { live, profile, assessment } = useApp();
  // 의료진 식이 제한이 있거나 모르면 영양 안내와 함께 보여준다 (IN-049, REQ-FOOD-005, 설계서 5.1·4.3)
  const medDiet = assessment.diet_restriction === "YES" || assessment.diet_restriction === "UNKNOWN";
  const [asking, setAsking] = useState<MealEntry["meal"] | null>(null); // 지울지 한 번 더 묻는 끼니
  const isToday = day.day === todayKey();
  const when = isToday ? "오늘" : "그날";
  const ref = kdriFor(profile.sex, profile.birth_date ? ageOn(profile.birth_date, day.day) : null);
  const eatenMeals = MEAL_ORDER.filter((m) => day.entries.some((e) => e.meal === m));
  const { data: serverDay, error, retry } = useDayNutrition(live, day);
  const data = live ? serverDay : sampleNutrition(day.day, eatenMeals);
  const r = data && ref && !data.noneFound ? judge(data, ref, isToday) : null;

  return (
    <div className="rpage readable">
      <div className="dday-head">
        <span className="titleback">
          <button className="dday-back" aria-label="식단 화면으로" onClick={onBack}><Chevron d="M13 4l-6 6 6 6" /></button>
          <h1 className="dtitle">{when} 식단</h1>
        </span>
        <span className="sub">{dayLabel(day.day)}</span>
      </div>

      <div className="card">
        <h2>{when} 남긴 기록</h2>
        {MEAL_ORDER.map((m) => {
          const foods = foodsOf(day, m);
          return (
            <div key={m} className="dday-item">
              <div className="dday-meal">
                <span className="dday-ml">{mealLabels[m]}</span>
                <span className={`dday-foods ${foods.length ? "" : "dday-empty"}`}>{foods.length ? foods.join(" · ") : "기록 없음"}</span>
                {foods.length > 0 && asking !== m && (
                  <button className="dday-del" aria-label={`${mealLabels[m]} 기록 지우기`} disabled={meals.req.busy} onClick={() => setAsking(m)}>지우기</button>
                )}
              </div>
              {foods.length > 0 && asking === m && (
                <div className="dday-ask" role="group" aria-label={`${mealLabels[m]} 기록 지우기 확인`}>
                  <span>기록을 지울까요?</span>
                  <button className="dday-del" onClick={() => setAsking(null)}>취소</button>
                  <button className="dday-del yes" disabled={meals.req.busy} onClick={() => { setAsking(null); meals.removeMeal(day.day, m); }}>지울게요</button>
                </div>
              )}
            </div>
          );
        })}
        <ApiNotice error={meals.req.error} />
      </div>

      <div className="card">
        <h2>{when}의 영양안내 {r && !live && <span className="chip">예시</span>}</h2>
        {medDiet && <div className="notice"><span>ⓘ</span><span>의료진 안내를 먼저 따르세요.</span></div>}
        {!ref ? (
          <div className="notice"><span>ⓘ</span><span>가입 정보(성별·생년월일)가 있어야 기준과 비교할 수 있어요.</span></div>
        ) : error ? (
          <>
            <ApiNotice error={error} />
            <button className="ghost" style={{ width: "100%", marginTop: 8 }} onClick={retry}>다시 불러오기</button>
          </>
        ) : !data ? (
          <p className="sub" style={{ margin: 0 }}>영양소를 계산하고 있어요.</p>
        ) : !r ? (
          <div className="notice"><span>ⓘ</span><span>남긴 음식의 영양 정보를 찾지 못했어요. 음식 이름은 그대로 기록돼 있어요.</span></div>
        ) : (
          <>
            <p style={{ margin: 0 }}>{r.guide}</p>
            {r.lacking.length > 0 && (
              <div className="notice" style={{ marginTop: 10, marginBottom: 0 }}><span>ⓘ</span><span>{r.lacking.join("·")} 값이 없는 음식이 있어 판단하지 않았어요.</span></div>
            )}
            {r.quiet && (
              <div className="notice" style={{ marginTop: 10, marginBottom: 0 }}><span>ⓘ</span><span>
                {data.missingFoods > 0 ? `${data.missingNames?.length ? data.missingNames.join("·") : `${data.missingFoods}개 음식`}의 영양 정보를 찾지 못했어요. 그래서 부족한 영양소는 판단하지 않았어요.` : "끼니를 모두 기록하면 부족한 영양소도 알려 드려요."}
              </span></div>
            )}
          </>
        )}
      </div>

      {r && (
        <div className="card ntr">
          <h2>{when}의 영양소 {!live && <span className="chip">예시 값</span>}</h2>
          <p className="ntr-note">음식마다 1인분을 먹었다고 보고 어림한 값이에요.</p>
          <NutrientGroup title="더 챙기면 좋은 것" kind="more" rows={r.more} />
          <NutrientGroup title="줄이면 좋은 것" kind="less" rows={r.less} />
          <p className="ntr-legend"><i className="ear" />점선은 평균필요량 <i style={{ marginLeft: 8 }} />실선은 권장량·기준</p>
          <button className="link ntr-src" onClick={() => nav("/challenges/guide", { state: { focus: "nutrition" } })}>ⓘ 영양 안내 보기</button>
        </div>
      )}
    </div>
  );
}

function NutrientGroup({ title, kind, rows }: { title: string; kind: "more" | "less"; rows: NutrientRow[] }) {
  return (
    <div className={`ntr-group ${kind}`}>
      <h3 className="ntr-h3">
        <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden><circle cx="11" cy="11" r="9.5" fill="currentColor" /><path d={kind === "more" ? "M11 6.5v9M6.5 11h9" : "M6.5 11h9"} stroke="#fffaf0" strokeWidth="2.2" strokeLinecap="round" /></svg>
        {title}
      </h3>
      {rows.map((n) => (
        <div key={n.key} className="ntr-row">
          <div className="ntr-top"><span className="ntr-name">{n.name}</span><span className={`ntr-chip ${n.tone}`}>{n.word}</span></div>
          <div className="ntr-track"><div className={`ntr-fill ${n.tone}`} style={{ width: `${Math.min(n.pct, 150) / 1.5}%` }} />{n.earPct != null && <div className="ntr-ear" style={{ left: `${n.earPct / 1.5}%` }} />}<div className="ntr-mark" /></div>
          <div className="ntr-detail">{n.detail}</div>
        </div>
      ))}
    </div>
  );
}
