import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { dietItems } from "../mocks/data";
import { weekKeys, todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import { MealInput } from "./notiMealInput";

// 식단 사진 기록 DIT-10 (챌린지 설계서 v0.3 5.1).
// - 사진은 음식명 인식에만 쓰고 남기지 않는다. 인식(P1, POST /diet-analyses/photo-recognize)은 연결 전.
// - 사용자가 확인한 항목만 달성으로 센다. 등급·칼로리·영양소를 계산하지 않는다.
export default function DietCheck() {
  const nav = useNavigate();
  const { logs, setLogs, assessment, update } = useApp();
  const t = todayKey();
  const day = logs.diet[t] ?? { items: {}, done: false };
  const [photoNote, setPhotoNote] = useState<string | null>(null);
  const fishWeek = weekKeys().reduce((s, d) => s + (logs.fish[d] ?? 0), 0);

  const setItem = (code: string, v: boolean) =>
    setLogs((l) => ({ ...l, diet: { ...l.diet, [t]: { ...day, items: { ...day.items, [code]: day.items[code] === v ? null : v } } } }));
  const kept = Object.values(day.items).filter((v) => v === true).length;

  return (
    <>
      <h1>식단 사진 기록</h1>
      <p className="sub">오늘 먹은 것을 떠올리며 확인 항목을 체크해요. 지킨 개수와 관계없이 확인을 마치면 구슬을 받아요.</p>

      <div className="card">
        <h2>사진으로 음식 찾기 <span className="chip">P1</span></h2>
        {!assessment.consent_health_data ? (
          <div className="notice"><span>ⓘ</span><span>사진 인식은 건강정보 동의 후 쓸 수 있어요. 아래 항목은 직접 체크할 수 있어요.</span></div>
        ) : !assessment.consent_image_processing ? (
          <>
            <div className="notice"><span>ⓘ</span><span>음식 사진은 음식 이름을 찾는 데만 쓰고 바로 지워요. 처음 한 번 사진 처리 동의가 필요해요. 동의하지 않아도 아래 항목은 직접 체크할 수 있어요.</span></div>
            <button className="ghost" style={{ width: "100%" }} onClick={() => update("consent_image_processing", true)}>사진 처리에 동의하기</button>
          </>
        ) : (
        <label className="ghost upload">
          📷 아침·점심·저녁·간식 사진 올리기
          <input type="file" accept="image/*" capture="environment" hidden onChange={(e) => {
            if (e.target.files?.length) setPhotoNote("사진 인식은 아직 연결 전이에요. 아래에 음식 이름을 직접 적고, 확인 항목을 체크해 주세요. 올린 사진은 저장하지 않았어요.");
            e.target.value = "";
          }} />
        </label>
        )}
        {photoNote && <div className="notice" style={{ marginTop: 8 }}><span>ⓘ</span><span>{photoNote}</span></div>}
      </div>

      <MealInput />

      <div className="card lunchbox">
        <h2>오늘의 확인 항목</h2>
        {dietItems.map((it) => (
          <div key={it.code} className="diet-row">
            <div style={{ minWidth: 0 }}>
              <div className="t">{it.label}</div>
              <div className="d">{it.rule}</div>
            </div>
            <div className="seg mini">
              <button className={day.items[it.code] === true ? "on" : ""} disabled={day.done} onClick={() => setItem(it.code, true)}>지켰어요</button>
              <button className={day.items[it.code] === false ? "on off" : ""} disabled={day.done} onClick={() => setItem(it.code, false)}>못 지켰어요</button>
            </div>
          </div>
        ))}
        <div className="diet-row">
          <div><div className="t">등푸른 생선</div><div className="d">이번 주 {fishWeek}회 / 주 2회 (하루 달성률에는 넣지 않아요)</div></div>
          <button className="pill" onClick={() => setLogs((l) => ({ ...l, fish: { ...l.fish, [t]: (l.fish[t] ?? 0) + 1 } }))}>+1회</button>
        </div>
      </div>

      {day.done ? (
        <div className="card" style={{ textAlign: "center" }}>
          <div style={{ fontSize: 30 }}>🍱</div>
          <h2>오늘 확인한 항목 5개 중 {kept}개 지켰어요</h2>
          <p className="sub" style={{ margin: "0 0 10px" }}>초록 사이다 구슬 1개를 받았어요. 오늘 도시락에 담아 뒀어요.</p>
          <button className="link" onClick={() => setLogs((l) => ({ ...l, diet: { ...l.diet, [t]: { ...day, done: false } } }))}>오늘 기록 고치기</button>
        </div>
      ) : (
        <button className="primary" style={{ width: "100%" }} onClick={() => setLogs((l) => ({ ...l, diet: { ...l.diet, [t]: { ...day, done: true } } }))}>
          오늘 확인 마치기
        </button>
      )}
      <button className="link" style={{ width: "100%", marginTop: 10 }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
    </>
  );
}
