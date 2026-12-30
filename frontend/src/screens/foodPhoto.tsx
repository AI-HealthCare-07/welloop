import { useEffect, useRef, useState } from "react";
import { recognizeFoodPhoto } from "../api/challenges";
import { ApiError } from "../api/client";
import type { FoodCandidate, PhotoRecognizeResponse } from "../api/types";
import type { MealEntry } from "../types";
import { shrinkPhoto } from "../logic/shrinkPhoto";

// 식단 사진 → 음식 이름 후보 → 사용자 확인 → 체크 제안 (API 51-1, REQ-FOOD-001·003, 챌린지 설계서 5.1).
// - 인식 결과는 초안이다. 틀린 건 빼고, 헷갈린 건 다른 후보로 바꾸고, 빠진 건 더한다(상용 앱 공통 흐름).
// - 체크는 "골라 두기"만 한다. 사용자가 켠 제안만 확인 항목에 반영하고, 반영해도 ○/✕로 다시 고칠 수 있다.
// - 칼로리·양·점수는 보여 주지 않는다. 사진은 서버에서도 바로 지우고, 화면의 미리보기도 확인·취소하면 지운다.
// - 데모(서버 없음)에서는 예시 결과를 보여 준다.

/** IN-008 음식 사진 외부 인식 고지 문안 (12/18 은지님 문안). 동의 버튼 위 "사진은 어디로 가나요?"와 설정에서 같은 글을 보여 준다.
 *  2026-12-21: 화면에 긴 글이 그대로 깔려 읽는 데 지친다는 의견으로 기본은 접어 두고, 펼치면 전체 문안을 그대로 보여 준다 */
export const FOOD_PHOTO_NOTICE =
  "음식 사진을 올리면 위치 등 사진 정보를 지우고 작게 줄인 뒤, 미국의 외부 AI 서비스(OpenAI)로 보내 음식 이름만 찾아요. 웰루프는 사진을 저장하지 않고 바로 지워요. OpenAI는 이 사진을 학습에 쓰지 않고, 남용 감시를 위해 최대 30일 보관한 뒤 지워요. 동의하지 않아도 음식 이름을 직접 적어 기록할 수 있어요.";

export function FoodPhotoNoticeMore({ label = "사진은 어디로 가나요?" }: { label?: string }) {
  return (
    <details style={{ marginTop: 6 }}>
      <summary className="sub" style={{ cursor: "pointer", padding: "6px 0" }}>{label}</summary>
      <p className="sub" style={{ lineHeight: 1.6, margin: "4px 0 0" }}>{FOOD_PHOTO_NOTICE}</p>
    </details>
  );
}

export const itemLabels: Record<string, string> = {
  "DIT-01": "기름진 고기 대신 살코기·생선·콩",
  "DIT-03": "잡곡밥·통곡물 한 끼",
  "DIT-04": "채소 반찬",
  "DIT-05": "등푸른 생선 (이번 주 횟수)",
};

const DEMO: PhotoRecognizeResponse = {
  input_source: "PHOTO_CONFIRMED",
  detected_candidates: [
    { food_name: "잡곡밥", confidence: "high", alternatives: [] },
    { food_name: "고등어구이", confidence: "high", alternatives: [] },
    { food_name: "된장찌개", confidence: "medium", alternatives: [] },
    { food_name: "시금치나물", confidence: "high", alternatives: [] },
    { food_name: "배추김치", confidence: "low", alternatives: ["깍두기", "총각김치"] },
  ],
  suggested_item_codes: ["DIT-01", "DIT-03", "DIT-04", "DIT-05"],
  suggestion_basis: [
    { item_code: "DIT-01", food_names: ["고등어구이"] },
    { item_code: "DIT-03", food_names: ["잡곡밥"] },
    { item_code: "DIT-04", food_names: ["시금치나물", "배추김치"] },
    { item_code: "DIT-05", food_names: ["고등어구이"] },
  ],
  requires_user_confirmation: true,
  notice: "데모 화면이라 예시 결과를 보여 줘요. 실제 서버에서는 올린 사진에서 찾아요.",
};

type Food = FoodCandidate & { key: number; orig: string | null }; // orig: AI가 처음 찾은 이름(체크 제안 근거와 잇는다)
type Meal = MealEntry["meal"];

const MEALS: [Meal, string][] = [["BREAKFAST", "아침"], ["LUNCH", "점심"], ["DINNER", "저녁"], ["SNACK", "간식"]];
export const mealLabel = (m: Meal) => MEALS.find(([k]) => k === m)?.[1] ?? "";
/** 지금 시각으로 끼니를 골라 둔다. 사용자가 바꿀 수 있다 */
const mealNow = (): Meal => {
  const h = new Date().getHours();
  return h >= 5 && h < 10 ? "BREAKFAST" : h >= 10 && h < 15 ? "LUNCH" : h >= 17 && h < 21 ? "DINNER" : "SNACK";
};

export function FoodPhotoCard({ live, disabled, canCheck, onConfirm }: {
  live: boolean;
  disabled?: boolean;
  /** 오늘 확인을 이미 마쳤으면 false: 고칠 수 없으니 체크 제안을 보여 주지 않는다 */
  canCheck: boolean;
  /** 확인한 음식 이름, 사용자가 켜 둔 체크 제안, 고른 끼니. 받는 쪽이 식사 기록까지 바로 남기고, 못 남겼으면 오류 문구를 돌려준다 */
  onConfirm: (foods: string[], codes: string[], meal: Meal) => Promise<string | null>;
}) {
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<PhotoRecognizeResponse | null>(null);
  const [foods, setFoods] = useState<Food[]>([]);
  const [picked, setPicked] = useState<Record<string, boolean>>({});
  const [extra, setExtra] = useState("");
  const [meal, setMeal] = useState<Meal>(mealNow);
  // 마지막으로 뺀 음식: 칩을 잘못 눌렀을 때 되돌린다
  const [removed, setRemoved] = useState<{ food: Food; at: number } | null>(null);
  const seq = useRef(0);

  const clearPreview = () => setPreview((p) => { if (p) URL.revokeObjectURL(p); return null; });
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const reset = () => { clearPreview(); setResult(null); setFoods([]); setPicked({}); setExtra(""); setRemoved(null); setMeal(mealNow()); };

  const pick = async (file: File) => {
    reset();
    setError(null);
    setBusy(true);
    try {
      const small = await shrinkPhoto(file);
      setPreview(URL.createObjectURL(small));
      const r = live ? await recognizeFoodPhoto(small) : await new Promise<PhotoRecognizeResponse>((ok) => setTimeout(() => ok(DEMO), 700));
      setResult(r);
      setFoods(r.detected_candidates.map((c) => ({ ...c, key: seq.current++, orig: c.food_name })));
      setPicked(Object.fromEntries(r.suggested_item_codes.map((c) => [c, true])));
    } catch (e) {
      clearPreview();
      // 서버 문구는 이미 "직접 적어 주세요"까지 담고 있다
      setError(e instanceof ApiError ? e.detail : `${e instanceof Error ? e.message : "사진에서 음식을 찾지 못했어요."} 아래에서 음식 이름을 직접 적을 수 있어요.`);
    } finally {
      setBusy(false);
    }
  };

  const names = foods.map((f) => f.food_name);
  const removeFood = (key: number) => {
    const at = foods.findIndex((f) => f.key === key);
    if (at < 0) return;
    setRemoved({ food: foods[at], at });
    setFoods(foods.filter((f) => f.key !== key));
  };
  const undoRemove = () => {
    if (!removed) return;
    const next = [...foods];
    next.splice(Math.min(removed.at, next.length), 0, removed.food);
    setFoods(next);
    setRemoved(null);
  };
  const swap = (key: number, name: string) =>
    setFoods(foods.map((f) => (f.key === key ? { ...f, food_name: name, confidence: "high", alternatives: [] } : f)));
  const keep = (key: number) => setFoods(foods.map((f) => (f.key === key ? { ...f, confidence: "high", alternatives: [] } : f)));
  const addExtra = () => {
    const n = extra.trim().slice(0, 30);
    if (n && !names.includes(n)) setFoods([...foods, { food_name: n, confidence: "high", alternatives: [], key: seq.current++, orig: null }]);
    setExtra("");
  };
  // 사용자가 음식을 빼면 그 음식만 보고 고른 제안은 근거가 사라지므로 목록에서 숨긴다. 다른 후보로 바꾼 음식은 바꾼 이름으로 보여 준다
  const basis = (canCheck ? result?.suggestion_basis ?? [] : [])
    .map((b) => ({ code: b.item_code, foods: foods.filter((f) => f.orig && b.food_names.includes(f.orig)).map((f) => f.food_name) }))
    .filter((b) => b.foods.length > 0 && itemLabels[b.code]);
  const confirm = async () => {
    setSaving(true);
    setError(null);
    const failed = await onConfirm(names, basis.filter((b) => picked[b.code]).map((b) => b.code), meal);
    setSaving(false);
    if (failed) setError(failed); // 찾은 음식은 그대로 두고 다시 누를 수 있게
    else reset();
  };
  const unsure = foods.filter((f) => f.confidence === "low");

  if (result) {
    return (
      <div className="photo-review">
        <h3 className="photo-sub" style={{ marginTop: 0 }}>찾은 음식 확인</h3>
        {preview && <img className="photo-preview" src={preview} alt="올린 식사 사진 미리보기" />}
        <p className="photo-lead">음식 {foods.length}개를 찾았어요. 틀린 건 ✕로 빼고, 빠진 음식은 더해 주세요.</p>
        <div className="chips">
          {foods.map((f) => (
            <span key={f.key} className={`chip food ${f.confidence === "low" ? "unsure" : ""}`}>
              {f.food_name}{f.confidence === "low" ? "?" : ""}
              <button type="button" className="chip-x" onClick={() => removeFood(f.key)} aria-label={`${f.food_name} 빼기`}>✕</button>
            </span>
          ))}
        </div>
        {removed && (
          <p className="photo-undo" role="status">
            뺀 음식: {removed.food.food_name} <button type="button" className="link" onClick={undoRemove}>되돌리기</button>
          </p>
        )}
        {unsure.map((f) => (
          <div key={f.key} className="notice unsure-box" style={{ marginTop: 8 }}>
            <span>
              ‘<b>{f.food_name}</b>’ 맞나요?
              <span className="chips" style={{ marginTop: 6 }}>
                <button className="chip solid" onClick={() => keep(f.key)}>맞아요</button>
                {f.alternatives.map((a) => <button key={a} className="chip" onClick={() => swap(f.key, a)}>{a}</button>)}
              </span>
            </span>
          </div>
        ))}
        <form className="grid2" style={{ marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); addExtra(); }}>
          <input value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="빠진 음식 (예: 계란말이)" aria-label="빠진 음식 이름" maxLength={30} />
          <button className="ghost" disabled={!extra.trim()}>+ 더하기</button>
        </form>

        {basis.length > 0 && (
          <>
            <h3 className="photo-sub">이렇게 체크해 둘까요?</h3>
            <p className="photo-note" style={{ margin: "0 0 6px" }}>찾은 음식으로 미리 골라 뒀어요. 맞는 것만 남겨 주세요.</p>
            {basis.map((b) => (
              <label key={b.code} className="suggest-row">
                <input type="checkbox" checked={!!picked[b.code]} onChange={(e) => setPicked({ ...picked, [b.code]: e.target.checked })} />
                <span>
                  <span className="t">{itemLabels[b.code]}</span>
                  <span className="d">찾은 음식: {b.foods.join("·")}</span>
                </span>
              </label>
            ))}
          </>
        )}
        <p className="photo-note" style={{ margin: "8px 0 0" }}>
          튀김·과자·빵과 국물은 사진으로 알 수 없어 아래에서 직접 골라 주세요. {result.notice}
        </p>
        <h3 className="photo-sub">어느 끼니였나요?</h3>
        <div className="pills">
          {MEALS.map(([k, label]) => (
            <button key={k} type="button" className={`pill ${meal === k ? "on" : ""}`} onClick={() => setMeal(k)}>{label}</button>
          ))}
        </div>
        <div className="grid2" style={{ marginTop: 10 }}>
          <button className="ghost" disabled={saving} onClick={() => { setError(null); reset(); }}>취소</button>
          <button className="primary" disabled={foods.length === 0 || saving || disabled} onClick={() => void confirm()}>{saving ? "기록하고 있어요…" : `${mealLabel(meal)}으로 기록하기`}</button>
        </div>
        {error && <div className="notice warn" style={{ marginTop: 8 }} role="alert"><span>!</span><span>기록하지 못했어요. {error}</span></div>}
        <p className="photo-note" style={{ margin: "6px 0 0" }}>{canCheck ? "누르면 식사 기록과 고른 체크가 함께 저장돼요." : "누르면 식사 기록만 저장돼요. 오늘 확인 항목은 이미 마쳤어요."} 먹은 때는 지금으로 남고, 아래 기록에서 지울 수 있어요.</p>
      </div>
    );
  }

  return (
    <>
      <label className={`ghost upload ${busy || disabled ? "is-busy" : ""}`} aria-busy={busy}>
        {busy ? "사진에서 음식을 찾고 있어요…" : "📷 밥상 사진으로 음식 찾기"}
        <input type="file" accept="image/*" hidden disabled={busy || disabled} onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) void pick(f);
        }} />
      </label>
      <p className="photo-note" style={{ margin: "6px 0 0" }}>음식 이름만 찾고, 웰루프는 사진을 저장하지 않아요. 칼로리·점수는 매기지 않아요.</p>
      {error && <div className="notice" style={{ marginTop: 8 }}><span>ⓘ</span><span>{error}</span></div>}
    </>
  );
}
