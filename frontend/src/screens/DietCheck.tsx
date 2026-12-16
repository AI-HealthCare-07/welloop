import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { dietItems } from "../mocks/data";
import { weekKeys, todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import { MealInput } from "./notiMealInput";
import { useActiveItem } from "../state/views";
import { closeChecklist, getChecklist, putChecklistItems } from "../api/challenges";
import type { Checklist } from "../api/types";
import { ApiNotice, useAsync } from "../components/apiNotice";
import flagImg from "../assets/retro/d_flag.png";
import { BackBar, BackToClass, BoardTitle, ChallengeStatus } from "./Challenges";

// 이모지는 색을 바꿀 수 없어 SVG로 그린다. 색은 WELLOOP 로고와 같은 주황(.ox svg, retro.css)
const OMark = () => <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden><circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" strokeWidth="2.8" /></svg>;
const XMark = () => <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden><path d="M4.5 4.5l11 11M15.5 4.5l-11 11" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" /></svg>;

const FISH = "DIT-05"; // 등푸른 생선: 주간 횟수만, 하루 달성률 제외 (서버 challenge_rules.DIET_FISH_CODE)

// 식단 사진 기록 DIT-10 (챌린지 설계서 v0.3 5.1).
// - 사진은 음식명 인식에만 쓰고 남기지 않는다. 인식(P1, POST /diet-analyses/photo-recognize)은 연결 전.
// - 사용자가 확인한 항목만 달성으로 센다. 등급·칼로리·영양소를 계산하지 않는다.
export default function DietCheck() {
  const nav = useNavigate();
  const { logs, setLogs, assessment, update, live, sv } = useApp();
  const t = todayKey();
  const [photoNote, setPhotoNote] = useState<string | null>(null);

  // 서버 모드: GET /challenges/active/{id}/checklist → PUT checklist-items(지킨 항목) → POST checklist/close
  // 서버는 '지켰어요'만 받는다. '못 지켰어요'는 화면에서만 표시하고, 마감 때 나머지는 서버가 NOT_KEPT로 채운다.
  const uc = useActiveItem("DIT-10");
  const req = useAsync();
  const [ck, setCk] = useState<Checklist | null>(null);
  const [notKept, setNotKept] = useState<Record<string, boolean>>({});
  useEffect(() => {
    if (live && uc) req.run(async () => setCk(await getChecklist(uc.user_challenge_id, t)));
  }, [live, uc?.user_challenge_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const keptCodes = (ck?.items ?? []).filter((i) => i.result === "KEPT").map((i) => i.item_code);
  const liveDay = { done: !!ck?.is_closed, items: Object.fromEntries(dietItems.map((it) => [it.code, keptCodes.includes(it.code) ? true : notKept[it.code] ? false : null])) as Record<string, boolean | null> };
  const putKept = (next: string[]) => {
    if (!uc) return;
    req.run(async () => setCk(await putChecklistItems(uc.user_challenge_id, t, next)));
  };

  const day = live ? liveDay : logs.diet[t] ?? { items: {}, done: false };
  const fishWeek = live ? ck?.weekly_fish_count ?? 0 : weekKeys().reduce((s, d) => s + (logs.fish[d] ?? 0), 0);

  const setItem = (code: string, v: boolean) => {
    if (live) {
      const on = day.items[code] === v; // 같은 버튼을 다시 누르면 선택 해제
      setNotKept((n) => ({ ...n, [code]: !on && !v }));
      const next = keptCodes.filter((c) => c !== code);
      if (v && !on) next.push(code);
      if (next.length !== keptCodes.length || v) putKept(next);
      return;
    }
    setLogs((l) => ({ ...l, diet: { ...l.diet, [t]: { ...day, items: { ...day.items, [code]: day.items[code] === v ? null : v } } } }));
  };
  const kept = live ? keptCodes.filter((c) => c !== FISH).length : Object.values(day.items).filter((v) => v === true).length;
  const finish = () => {
    if (!live) { setLogs((l) => ({ ...l, diet: { ...l.diet, [t]: { ...day, done: true } } })); return; }
    if (uc) req.run(async () => { setCk(await closeChecklist(uc.user_challenge_id, t)); await sv.reloadProgress(); });
  };

  if (live && !uc) {
    return (
      <>
        <div className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code="DIT-10" /></h1></div>
        <div className="notice"><span>ⓘ</span><span>식단 확인(DIT-10) 챌린지를 아직 시작하지 않았어요. 챌린지 고르기에서 먼저 골라 주세요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/challenges/pick")}>챌린지 고르기</button>
      </>
    );
  }

  return (
    <div className="rpage readable">
      {/* 갱지 가정통신문 (데모 디자인). 문구는 프로토타입 그대로 */}
      <div className="dhead">
        <span className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code="DIT-10" /></h1></span>
        <span className="dlogo"><img src={flagImg} alt="" />WELLOOP</span>
      </div>
      <p className="dnote">오늘 먹은 것을 떠올리며 확인 항목을 체크해요. 지킨 개수와 관계없이 확인을 마치면 구슬을 받아요.</p>

      <div className="card">
        <h2>사진으로 음식 찾기 <span className="chip">P1</span></h2>
        {!assessment.consent_health_data ? (
          <div className="notice"><span>ⓘ</span><span>사진 인식은 건강정보 동의 후 쓸 수 있어요. 아래 항목은 직접 체크할 수 있어요.</span></div>
        ) : !assessment.consent_image_processing ? (
          <>
            <div className="notice"><span>ⓘ</span><span>음식 사진은 음식 이름을 찾는 데만 쓰고 바로 지워요. 처음 한 번 사진 처리 동의가 필요해요. 동의하지 않아도 아래 항목은 직접 체크할 수 있어요.</span></div>
            <button className="ghost" style={{ width: "100%" }} onClick={() => (live ? req.run(() => sv.setConsent("IMAGE_PROCESSING", true)) : update("consent_image_processing", true))}>사진 처리에 동의하기</button>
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
        <h2 className="dbox">오늘의 확인 항목</h2>
        {dietItems.map((it) => (
          <div key={it.code} className="diet-row">
            <div style={{ minWidth: 0 }}>
              <div className="t">{it.label}</div>
              <div className="d">{it.rule}</div>
            </div>
            <div className="seg mini ox">
              {/* 글 대신 ○/✕ (로고 주황색). 화면 읽기에는 "지켰어요/못 지켰어요"로 읽힌다 */}
              <button className={day.items[it.code] === true ? "on" : ""} aria-label="지켰어요" aria-pressed={day.items[it.code] === true} disabled={day.done || req.busy} onClick={() => setItem(it.code, true)}><OMark /></button>
              <button className={day.items[it.code] === false ? "on off" : ""} aria-label="못 지켰어요" aria-pressed={day.items[it.code] === false} disabled={day.done || req.busy} onClick={() => setItem(it.code, false)}><XMark /></button>
            </div>
          </div>
        ))}
        <div className="diet-row">
          <div><div className="t">등푸른 생선</div><div className="d">이번 주 {fishWeek}회 / 주 2회<br />(하루 달성률에는 넣지 않아요)</div></div>
          {live ? (
            // 서버는 하루 1회까지 센다(오늘 DIT-05 지킴 여부)
            <button className={`pill fishbtn ${keptCodes.includes(FISH) ? "on" : ""}`} disabled={day.done || req.busy}
              onClick={() => putKept(keptCodes.includes(FISH) ? keptCodes.filter((c) => c !== FISH) : [...keptCodes, FISH])}>
              {keptCodes.includes(FISH) ? "오늘 먹었어요 ✓" : "오늘 먹었어요"}
            </button>
          ) : (
            <button className="pill fishbtn" onClick={() => setLogs((l) => ({ ...l, fish: { ...l.fish, [t]: (l.fish[t] ?? 0) + 1 } }))}>+1회</button>
          )}
        </div>
      </div>

      <ApiNotice error={req.error} />
      {day.done ? (
        <div className="card" style={{ textAlign: "center" }}>
          <div style={{ fontSize: "calc(30px * var(--ui-scale))" }}>🍱</div>
          <h2>오늘 확인한 항목 5개 중 {kept}개 지켰어요</h2>
          <p className="sub" style={{ margin: "0 0 10px" }}>초록 사이다 구슬 1개를 받았어요. 오늘 도시락에 담아 뒀어요.</p>
          {live ? <p className="sub" style={{ margin: 0 }}>확인을 마친 날은 고칠 수 없어요.</p> : <button className="link" onClick={() => setLogs((l) => ({ ...l, diet: { ...l.diet, [t]: { ...day, done: false } } }))}>오늘 기록 고치기</button>}
        </div>
      ) : (
        <button className="primary" style={{ width: "100%" }} disabled={req.busy} onClick={finish}>
          오늘 확인 마치기
        </button>
      )}
      <ChallengeStatus code="DIT-10" />
      <BackToClass />
    </div>
  );
}
