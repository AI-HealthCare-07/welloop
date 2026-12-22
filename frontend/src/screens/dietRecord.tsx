import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { fromKey, todayKey } from "../logic/dates";
import { ageOn, judge, kdriFor, type MacroRow, type NutrientRow } from "../logic/nutrition";
import { sampleNutrition } from "../mocks/nutrition";
import { useApp } from "../state/AppState";
import { ApiNotice } from "../components/apiNotice";
import { MEAL_ORDER, mealLabels, type DayMeals, type Meals } from "./notiMealInput";

// 식단 기록 (REQ-FOOD-002·004·005, 챌린지 설계서 v0.3 5.1). 데모(2026-12-21 은지) 그대로:
// - 날짜별 목록, 최근 3일만 보이고 "더보기"로 나머지. 날짜를 누르면 그날 식단 · 오늘의 영양안내 · 오늘의 영양소.
// - 영양소는 성별·나이 기준(2025 KDRI)과 비교한다. 하루 합계 API가 아직 없어 서버 모드에서는 "연결 전" 안내만,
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

/** 그날 식단: 끼니별 음식 · 오늘의 영양안내 · 오늘의 영양소 */
export function DietDayView({ day, meals, onBack }: { day: DayMeals; meals: Meals; onBack: () => void }) {
  const nav = useNavigate();
  const { live, profile, assessment } = useApp();
  // 의료진 식이 제한이 있거나 모르면 영양 안내와 함께 보여준다 (IN-049, REQ-FOOD-005, 설계서 5.1·4.3)
  const medDiet = assessment.diet_restriction === "YES" || assessment.diet_restriction === "UNKNOWN";
  const [editing, setEditing] = useState(false);
  const isToday = day.day === todayKey();
  const when = isToday ? "오늘" : "그날";
  const ref = kdriFor(profile.sex, profile.birth_date ? ageOn(profile.birth_date, day.day) : null);
  const eatenMeals = MEAL_ORDER.filter((m) => day.entries.some((e) => e.meal === m));
  // 하루 영양 합계 API가 생기면 서버 모드에서 그 값을 넣는다 (TBD-036)
  const data = live ? null : sampleNutrition(day.day, eatenMeals);
  const r = data && ref ? judge(data, ref, isToday) : null;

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
          const foods = [...new Set(day.entries.filter((e) => e.meal === m).flatMap((e) => e.foods))];
          return (
            <div key={m} className="dday-meal">
              <span className="dday-ml">{mealLabels[m]}</span>
              <span className={foods.length ? "" : "dday-empty"}>{foods.length ? foods.join(" · ") : "기록 없음"}</span>
            </div>
          );
        })}
        {editing && (
          <div style={{ marginTop: 8 }}>
            {day.entries.map((e) => (
              <div key={e.id} className="diet-row">
                <div style={{ minWidth: 0 }}>
                  <div className="t">{mealLabels[e.meal]} · {e.at.slice(11)}</div>
                  <div className="d">{e.foods.join(", ")}</div>
                </div>
                <button className="link" disabled={meals.req.busy} onClick={() => meals.remove(day.day, e.id)}>지우기</button>
              </div>
            ))}
          </div>
        )}
        <button className="link" style={{ marginTop: 6, minHeight: 44 }} onClick={() => setEditing(!editing)}>{editing ? "다 지웠어요" : "기록 지우기"}</button>
        <ApiNotice error={meals.req.error} />
      </div>

      <div className="card">
        <h2>{when}의 영양안내</h2>
        {medDiet && <div className="notice"><span>ⓘ</span><span>의료진 안내를 먼저 따르세요.</span></div>}
        {!r ? (
          <div className="notice"><span>ⓘ</span><span>{!ref ? "가입 정보(성별·생년월일)가 있어야 기준과 비교할 수 있어요." : "영양 분석은 아직 연결 전이에요. 남긴 음식 이름은 그대로 기록돼 있어요."}</span></div>
        ) : (
          <>
            <p style={{ margin: 0 }}>{r.guide}</p>
            {r.quiet && (
              <div className="notice" style={{ marginTop: 10, marginBottom: 0 }}><span>ⓘ</span><span>
                {data!.missingFoods > 0 ? `${data!.missingFoods}개 음식은 영양 정보를 찾지 못했어요. 그래서 부족한 영양소는 판단하지 않았어요.` : "기록하지 않은 끼니가 있어 부족한 영양소는 판단하지 않았어요."}
              </span></div>
            )}
          </>
        )}
      </div>

      {r && (
        <div className="card ntr">
          <h2>{when}의 영양소 {!live && <span className="chip">예시 값</span>}</h2>
          <h3 className="ntr-h3">탄수화물 · 단백질 · 지방 비율</h3>
          <div className="ntr-macro" role="img" aria-label={r.macro.map((m) => `${m.name} ${m.pct}%`).join(", ")}>
            {r.macro.map((m) => <div key={m.key} className={`mc-${m.key}`} style={{ width: `${m.pct}%` }}>{m.pct}%</div>)}
          </div>
          {r.macro.map((m: MacroRow) => (
            <div key={m.key} className="ntr-mrow">
              <i className={`ntr-dot mc-${m.key}`} />
              <span className="ntr-mname">{m.name} <span>{m.pct}%</span></span>
              <span className={`ntr-chip ${m.tone}`}>{m.word}</span>
            </div>
          ))}
          <NutrientGroup title="더 챙기면 좋은 것" kind="more" rows={r.more} />
          <NutrientGroup title="줄이면 좋은 것" kind="less" rows={r.less} />
          <p className="ntr-legend"><i />세로선은 하루 권장량·기준이에요</p>
          <button className="link ntr-src" onClick={() => nav("/challenges/guide", { state: { focus: "nutrition" } })}>ⓘ 근거 보기</button>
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
          <div className="ntr-track"><div className={`ntr-fill ${n.tone}`} style={{ width: `${Math.min(n.pct, 150) / 1.5}%` }} /><div className="ntr-mark" /></div>
          <div className="ntr-detail">{n.detail}</div>
        </div>
      ))}
    </div>
  );
}
