import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../state/AppState";
import { ApiNotice, SafetyAlertNotice } from "../components/apiNotice";
import { ApiError, type SafetyAlertLike } from "../api/client";
import * as logApi from "../api/healthLogs";
import * as asmtApi from "../api/assessment";
import type { BpLog, CheckupItem, HealthLog, Page } from "../api/types";
import { toKey, todayKey } from "../logic/dates";
import { fetchMore, refetchLoaded, type PageResult } from "../logic/recordPages";

// 본인 건강기록 열람·정정·삭제 (REQ-LOG-005, SR-037). 일반 계정(/records/history)과 제한 계정(기록 탭)이 같이 쓴다.
// - 기간 제한 없이 모든 기존 기록을 쪽 단위로 불러와 고치고 지운다. 고치기·지우기 전에 한 번 더 묻는다.
// - 혈압 정정은 새 측정이 아니다 (SR-035, 명세 28-3): 수치·측정 일시만 고치고, 측정 시점 분류는 서버가 고친 일시로 정한다.
//   재측정 여부·증상은 묻지 않는다. 고치거나 지워도 지금 상태를 새로 판단하지 않고 이미 걸린 안전 제한도 풀리지 않는다.
// - 서버에 반영되면 그 종류 목록을 서버 기준으로 다시 받고(쪽 경계가 바뀌어도 빠짐·중복 없음), 화면 전체 상태를 다시 불러온다.
//   기록 변경 성공과 뒤이은 다시 불러오기 실패는 나눠 안내하고, 실패하면 안전 제한은 이전 상태 그대로 둔다.

export type RecordKind = "BP" | "BODY" | "CHECKUP";

/** vals: 고치기 칸의 현재 값. BP [수축기, 이완기], BODY [허리둘레, 체중], CHECKUP [LDL] */
type Row = {
  key: string; kind: RecordKind; id: number | string;
  /** 측정일(검진은 검사일) YYYY-MM-DD, 혈압 측정 시각 HH:MM (기록에 시각이 없으면 "") */
  date: string; time: string;
  /** 혈압: 기록한 일시(ISO). 이보다 뒤로는 고칠 수 없다 */
  createdAt: string | null;
  text: string; vals: string[];
};

const PAGE_SIZE = 20;
const FUTURE_TOLERANCE_MS = 5 * 60 * 1000; // 서버와 같은 기기 시계 차이 허용

const FIELDS: Record<RecordKind, { label: string; decimal: boolean; optional: boolean }[]> = {
  BP: [{ label: "수축기 (mmHg)", decimal: false, optional: false }, { label: "이완기 (mmHg)", decimal: false, optional: false }],
  BODY: [{ label: "허리둘레 (cm)", decimal: true, optional: true }, { label: "체중 (kg)", decimal: true, optional: true }],
  CHECKUP: [{ label: "LDL (mg/dL)", decimal: false, optional: false }],
};

const SECTION: Record<RecordKind, { title: string; ico: string }> = {
  BP: { title: "가정혈압", ico: "♥" },
  BODY: { title: "허리둘레 · 체중", ico: "📏" },
  CHECKUP: { title: "검진 결과", ico: "🩺" },
};

type Edit = { vals: string[]; date: string; time: string };

const localDateTime = (date: string, time: string) => {
  const [y, m, d] = date.split("-").map(Number);
  const [hh, mm] = time.split(":").map(Number);
  return new Date(y, m - 1, d, hh, mm, 0);
};

/** 고치기 값 형식 검사. 범위·오타 재확인은 서버가 한다(CONFIRM_REQUIRED → "맞아요, 그대로 저장") */
function editProblem(r: Row, e: Edit): string | null {
  const fs = FIELDS[r.kind];
  for (let i = 0; i < fs.length; i++) {
    const v = e.vals[i]?.trim() ?? "";
    if (v === "") { if (!fs[i].optional) return `${fs[i].label}을(를) 넣어 주세요.`; continue; }
    if (!(fs[i].decimal ? /^\d+(\.\d)?$/ : /^\d+$/).test(v) || !(Number(v) > 0)) return `${fs[i].label}은(는) 0보다 큰 숫자로 넣어 주세요.`;
  }
  if (r.kind === "BODY" && e.vals.every((v) => !v?.trim())) return "허리둘레나 체중 중 하나는 넣어 주세요.";
  if (r.kind === "BP" && Number(e.vals[0]) <= Number(e.vals[1])) return "수축기(위)가 이완기(아래)보다 커야 해요.";
  if (r.kind === "CHECKUP") return null;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(e.date)) return "잰 날을 넣어 주세요.";
  if (e.date > todayKey()) return "미래 날짜로는 고칠 수 없어요.";
  if (r.kind === "BP") {
    // 시각이 없던 기록(가짜 데이터의 지난 기록)은 시각을 비워 둔 채 고칠 수 있다. 시각을 만들어 넣지 않는다
    if (e.time === "") return r.time ? "잰 시각을 넣어 주세요." : null;
    if (!/^\d{2}:\d{2}$/.test(e.time)) return "잰 시각을 다시 확인해 주세요.";
    const at = localDateTime(e.date, e.time).getTime();
    if (at > Date.now() + FUTURE_TOLERANCE_MS) return "미래 일시로는 고칠 수 없어요.";
    if (r.createdAt && at > new Date(r.createdAt).getTime() + FUTURE_TOLERANCE_MS) return "기록한 때보다 뒤의 일시로는 고칠 수 없어요.";
  }
  return null;
}
const numOrNull = (v: string | undefined) => (v && v.trim() ? Number(v) : null);
const str = (v: number | null | undefined) => (v == null ? "" : String(v));

function bodyText(waist: number | null, weight: number | null) {
  return [waist != null ? `허리둘레 ${waist}cm` : null, weight != null ? `체중 ${weight}kg` : null].filter(Boolean).join(" · ") || "신체 기록";
}

const bpRow = (b: BpLog): Row => {
  const at = new Date(b.measured_at);
  return {
    key: `bp-${b.bp_log_id}`, kind: "BP", id: b.bp_log_id, date: toKey(at), time: at.toTimeString().slice(0, 5), createdAt: b.created_at,
    text: `혈압 ${b.pressure_systolic}/${b.pressure_diastolic} mmHg`, vals: [String(b.pressure_systolic), String(b.pressure_diastolic)],
  };
};
const bodyRow = (h: HealthLog): Row => ({
  key: `hl-${h.health_log_id}`, kind: "BODY", id: h.health_log_id, date: h.log_date, time: "", createdAt: null,
  text: bodyText(h.waist_size, h.weight), vals: [str(h.waist_size), str(h.weight)],
});
const checkupRow = (c: CheckupItem): Row => ({
  key: `ck-${c.record_id}`, kind: "CHECKUP", id: c.record_id, date: c.checkup_date, time: "", createdAt: null,
  text: `검진 결과${c.ldl_cholesterol != null ? ` · LDL ${c.ldl_cholesterol} mg/dL` : ""}`, vals: [str(c.ldl_cholesterol)],
});

const byRecent = (a: Row, b: Row) => (b.date + b.time).localeCompare(a.date + a.time) || String(b.id).localeCompare(String(a.id));
const rowKey = (r: Row) => r.key;

/** 종류별 서버 쪽 조회 (최근 측정순은 서버가 정한다) */
const fetcher = (kind: RecordKind) => async (page: number, size: number): Promise<PageResult<Row>> => {
  const conv = <T,>(p: Page<T>, f: (x: T) => Row) => ({ rows: p.items.map(f), total: p.total });
  if (kind === "BP") return conv(await logApi.listBpLogsPage(page, size), bpRow);
  if (kind === "BODY") return conv(await logApi.listHealthLogsPage(page, size), bodyRow);
  return conv(await asmtApi.listCheckupsPage(page, size), checkupRow);
};

type Section = PageResult<Row>;
type Done = { key: string; kind: RecordKind; text: string; alert?: SafetyAlertLike | null };

/**
 * kinds: 보여 줄 기록 종류. canAddNew: 새 기록을 넣을 수 있는 계정인지(제한 계정은 false) — 안내 문구만 다르다.
 */
export function RecordManager({ kinds, canAddNew }: { kinds: RecordKind[]; canAddNew: boolean }) {
  const nav = useNavigate();
  const { live, logs, setLogs, assessment, setAssessment, sv } = useApp();
  const [sections, setSections] = useState<Partial<Record<RecordKind, Section>>>({});
  const [loadError, setLoadError] = useState<unknown>(null);
  const [editKey, setEditKey] = useState<string | null>(null);
  const [edit, setEdit] = useState<Edit>({ vals: [], date: "", time: "" });
  const [editMsg, setEditMsg] = useState<string | null>(null);
  /** 고치기·지우기 전 확인 단계 (REQ-LOG-005 "확인 절차") */
  const [pending, setPending] = useState<{ key: string; action: "SAVE" | "DELETE" } | null>(null);
  /** 고치기·지우기 요청 자체가 실패한 경우 (기록은 바뀌지 않음) */
  const [opError, setOpError] = useState<{ key: string; error: unknown } | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  /** 기록은 바뀌었지만 뒤이은 다시 불러오기가 실패한 경우 */
  const [syncFailed, setSyncFailed] = useState(false);

  // 처리 중에는 다른 조작을 막는다 (같은 요청을 두 번 보내지 않게). 상태 반영 전 연속 클릭은 ref로 막는다
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const guarded = async (fn: () => Promise<void>) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    try { await fn(); } finally { inFlight.current = false; setBusy(false); }
  };

  const kindsKey = kinds.join(",");
  const reloadSections = useCallback(async (ks: RecordKind[], loaded: Partial<Record<RecordKind, number>>) => {
    const pages = await Promise.all(ks.map((k) => refetchLoaded(fetcher(k), loaded[k] ?? 0, PAGE_SIZE, rowKey)));
    setSections((s) => ({ ...s, ...Object.fromEntries(ks.map((k, i) => [k, pages[i]])) }));
  }, []);

  useEffect(() => {
    if (!live) return;
    // 목록 조회는 제한 계정도 허용된다 (SR-037)
    guarded(async () => {
      try { setLoadError(null); await reloadSections(kinds, {}); } catch (e) { setLoadError(e); }
    });
  }, [live, kindsKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadedCount = (k: RecordKind) => sections[k]?.rows.length ?? 0;

  const more = (kind: RecordKind) => guarded(async () => {
    const cur = sections[kind];
    if (!cur) return;
    try {
      setLoadError(null);
      const next = await fetchMore(fetcher(kind), cur.rows, PAGE_SIZE, rowKey);
      setSections((s) => ({ ...s, [kind]: next }));
    } catch (e) { setLoadError(e); }
  });

  /** 변경 뒤: 그 종류 목록을 서버 기준으로 다시 받고 화면 전체 상태(기록 탭·안전 제한·판정)를 다시 불러온다 */
  const sync = async (ks: RecordKind[]) => {
    let failed = false;
    try { await reloadSections(ks, Object.fromEntries(ks.map((k) => [k, loadedCount(k)]))); } catch { failed = true; }
    try { await sv.reload(); } catch { failed = true; }
    setSyncFailed(failed);
  };

  /** 서버 변경 실행. 요청 실패(opError)와 성공 뒤 다시 불러오기 실패(syncFailed)를 나눈다 */
  const mutate = (r: Row, op: () => Promise<{ text: string; alert?: SafetyAlertLike | null }>) => guarded(async () => {
    setOpError(null);
    setSyncFailed(false);
    let res: { text: string; alert?: SafetyAlertLike | null };
    try { res = await op(); } catch (e) {
      setOpError({ key: r.key, error: e });
      setPending((p) => (p?.action === "SAVE" ? null : p)); // 저장 실패는 폼에, 삭제 실패는 삭제 확인 칸에 보여 준다
      return;
    }
    setEditKey(null);
    setPending(null);
    setDone({ key: r.key, kind: r.kind, ...res });
    await sync([r.kind]);
  });

  const mockRows = (kind: RecordKind): Row[] => {
    const out: Row[] = [];
    if (kind === "BP") for (const [d, v] of Object.entries(logs.homeBp ?? {})) out.push({ key: `bp-${d}`, kind, id: d, date: d, time: v.at, createdAt: null, text: `혈압 ${v.sbp}/${v.dbp} mmHg`, vals: [String(v.sbp), String(v.dbp)] });
    if (kind === "BODY") {
      for (const d of new Set([...Object.keys(logs.waistLog ?? {}), ...Object.keys(logs.weightLog ?? {})])) {
        const w = logs.waistLog?.[d] ?? null, kg = logs.weightLog?.[d] ?? null;
        out.push({ key: `hl-${d}`, kind, id: d, date: d, time: "", createdAt: null, text: bodyText(w, kg), vals: [str(w), str(kg)] });
      }
    }
    if (kind === "CHECKUP") for (const c of assessment.checkup_history ?? []) if (c.exam_date) out.push({ key: `ck-${c.exam_date}`, kind, id: c.exam_date, date: c.exam_date, time: "", createdAt: null, text: `검진 결과${c.ldl != null ? ` · LDL ${c.ldl} mg/dL` : ""}`, vals: [str(c.ldl)] });
    return out.sort(byRecent);
  };

  /** 가짜 데이터는 날짜가 기록 키라, 다른 날짜로 옮길 때 그날 기록이 있으면 덮어쓰지 않고 막는다 */
  const mockDateTaken = (r: Row, date: string) => {
    if (date === r.date) return false;
    if (r.kind === "BP") return !!logs.homeBp?.[date];
    if (r.kind === "BODY") return logs.waistLog?.[date] != null || logs.weightLog?.[date] != null;
    return false;
  };

  const clearMsgs = () => { setEditMsg(null); setPending(null); setOpError(null); };
  const startEdit = (r: Row) => {
    if (busy) return;
    setDone(null); setEditKey(r.key); setEdit({ vals: [...r.vals], date: r.date, time: r.time }); clearMsgs();
  };
  const stopEdit = () => { setEditKey(null); clearMsgs(); };

  /** 저장 버튼: 형식 검사 뒤 확인 단계로 */
  const askSave = (r: Row) => {
    if (busy) return;
    let problem = editProblem(r, edit);
    if (!problem && !live && mockDateTaken(r, edit.date)) problem = "그 날짜에는 이미 기록이 있어요. 그 기록을 먼저 고치거나 지워 주세요.";
    setEditMsg(problem);
    if (!problem) setPending({ key: r.key, action: "SAVE" });
  };

  const save = (r: Row, confirm = false) => {
    const [a, b] = edit.vals;
    const dateChanged = edit.date !== r.date || edit.time !== r.time;
    if (live) {
      mutate(r, async () => {
        if (r.kind === "BP") {
          // 측정 일시는 고쳤을 때만 보낸다. 측정 시점 분류·재측정 여부·증상은 보내지 않는다 (정정 ≠ 새 측정)
          const res = await sv.updateBp(Number(r.id), {
            pressure_systolic: Number(a), pressure_diastolic: Number(b), confirm_extreme_value: confirm,
            ...(dateChanged ? { measured_at: localDateTime(edit.date, edit.time).toISOString() } : {}),
          });
          return { text: res.notice ?? "고쳤어요.", alert: res.safety_alert };
        }
        if (r.kind === "BODY") {
          await logApi.updateHealthLog(Number(r.id), {
            waist_size: numOrNull(a), weight: numOrNull(b), confirm_extreme_value: confirm, ...(dateChanged ? { log_date: edit.date } : {}),
          });
          return { text: "고쳤어요." };
        }
        const res = await asmtApi.patchCheckupLdl(Number(r.id), Number(a), confirm);
        return { text: res.branch_recheck_triggered ? "고쳤어요. 고친 검사 결과로 모델 적용 조건을 다시 확인했어요." : "고쳤어요." };
      });
      return;
    }
    // 가짜 데이터 모드: 기기 상태만 고친다. 날짜를 고치면 그 날짜로 옮기고(빈 날짜만), 시각은 사용자가 넣은 값만 쓴다
    if (mockDateTaken(r, edit.date)) return;
    if (r.kind === "BP") setLogs((l) => {
      const homeBp = { ...(l.homeBp ?? {}) }; const bpTiming = { ...(l.bpTiming ?? {}) }; const homeBpAll = { ...(l.homeBpAll ?? {}) };
      const timing = bpTiming[r.date];
      delete homeBp[r.date]; delete bpTiming[r.date]; delete homeBpAll[r.date];
      homeBp[edit.date] = { sbp: Number(a), dbp: Number(b), at: edit.time };
      // 가짜 데이터는 날짜마다 기록 하나라, 고치면 그날 측정 목록도 고친 값 하나로 둔다 (서버는 측정마다 따로 고침)
      homeBpAll[edit.date] = [homeBp[edit.date]];
      if (timing) bpTiming[edit.date] = timing;
      return { ...l, homeBp, homeBpAll, bpTiming };
    });
    else if (r.kind === "BODY") setLogs((l) => {
      const waistLog = { ...(l.waistLog ?? {}) }; const weightLog = { ...(l.weightLog ?? {}) };
      delete waistLog[r.date]; delete weightLog[r.date];
      if (numOrNull(a) != null) waistLog[edit.date] = Number(a);
      if (numOrNull(b) != null) weightLog[edit.date] = Number(b);
      return { ...l, waistLog, weightLog };
    });
    else setAssessment({
      ...assessment,
      checkup_history: (assessment.checkup_history ?? []).map((c) => (c.exam_date === r.date ? { ...c, ldl: Number(a) } : c)),
      checkup: assessment.checkup?.exam_date === r.date ? { ...assessment.checkup, ldl: Number(a) } : assessment.checkup,
    });
    setDone({ key: r.key.replace(r.date, edit.date), kind: r.kind, text: "고쳤어요." });
    setEditKey(null); setPending(null);
  };

  const remove = (r: Row) => {
    if (live) {
      mutate(r, async () => {
        if (r.kind === "BP") await logApi.deleteBpLog(Number(r.id));
        else if (r.kind === "BODY") await logApi.deleteHealthLog(Number(r.id));
        else await asmtApi.deleteCheckup(Number(r.id));
        return { text: "지웠어요." };
      });
      return;
    }
    if (r.kind === "BP") setLogs((l) => {
      const homeBp = { ...(l.homeBp ?? {}) }; const bpTiming = { ...(l.bpTiming ?? {}) }; const homeBpAll = { ...(l.homeBpAll ?? {}) };
      delete homeBp[r.date]; delete bpTiming[r.date]; delete homeBpAll[r.date];
      return { ...l, homeBp, homeBpAll, bpTiming };
    });
    else if (r.kind === "BODY") setLogs((l) => {
      const waistLog = { ...(l.waistLog ?? {}) }; const weightLog = { ...(l.weightLog ?? {}) };
      delete waistLog[r.date]; delete weightLog[r.date];
      return { ...l, waistLog, weightLog };
    });
    else setAssessment({ ...assessment, checkup_history: (assessment.checkup_history ?? []).filter((c) => c.exam_date !== r.date) });
    setDone({ key: r.key, kind: r.kind, text: "지웠어요." });
    setPending(null);
  };

  const doneBox = (d: Done) => (
    <div style={{ width: "100%" }}>
      <SafetyAlertNotice alert={d.alert} onEmergency={() => nav("/emergency")} />
      <div className="notice" style={{ marginTop: 8 }} role="status"><span>✓</span><span>{d.text}</span></div>
    </div>
  );

  return (
    <>
      {syncFailed && (
        <div className="notice warn" role="alert">
          <span>!</span>
          <span>
            기록 변경은 저장했지만 최신 목록과 화면 상태를 다시 불러오지 못했어요. 혈압 안전 제한은 이전 상태 그대로 유지해요.
            <button className="ghost" style={{ width: "100%", marginTop: 8 }} disabled={busy} onClick={() => guarded(() => sync(kinds))}>다시 불러오기</button>
          </span>
        </div>
      )}
      <ApiNotice error={loadError} />
      {live && !sections[kinds[0]] && busy && <p className="sub">불러오는 중…</p>}
      {kinds.map((kind) => {
        const sec = live ? sections[kind] : (() => { const rows = mockRows(kind); return { rows, total: rows.length }; })();
        if (!sec) return null;
        // 고친 기록이 다시 받은 쪽 밖으로 옮겨졌거나 지운 경우: 안내를 종류 머리에 보여 준다
        const doneHere = done?.kind === kind && !sec.rows.some((r) => r.key === done.key) ? done : null;
        return (
          <section key={kind} style={{ marginBottom: 16 }} aria-label={SECTION[kind].title} aria-busy={busy}>
            <h2 style={{ margin: "8px 2px" }}>{SECTION[kind].title} <span className="sub" style={{ fontWeight: 400 }}>{sec.total}건</span></h2>
            {kind === "BP" && (
              <p className="sub" style={{ margin: "0 2px 8px" }}>
                지난 기록을 고치거나 지워도 지금 혈압 상태를 새로 판단하지 않고, 이미 걸린 혈압 안전 제한도 풀리지 않아요.
                {canAddNew && " 지금 혈압은 기록 탭에서 새로 재서 넣어 주세요."}
              </p>
            )}
            {kind === "CHECKUP" && <p className="sub" style={{ margin: "0 2px 8px" }}>검사 결과를 지우면 되돌릴 수 없어요.</p>}
            {doneHere && doneBox(doneHere)}
            {sec.rows.length === 0 && <p className="sub" style={{ margin: "0 2px" }}>남아 있는 기록이 없어요.</p>}
            {sec.rows.map((r) => (
              <div key={r.key} className="card list-row" style={{ alignItems: "center", flexWrap: "wrap" }}>
                <div className="ico">{SECTION[kind].ico}</div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="t">{r.text}</div>
                  <div className="d">{r.date}{r.time ? ` ${r.time}` : ""}</div>
                </div>
                {editKey === r.key ? null : pending?.key === r.key && pending.action === "DELETE" ? (
                  <span style={{ width: "100%", marginTop: 8 }}>
                    <span className="notice warn" style={{ display: "flex" }}>
                      <span>!</span>
                      <span>
                        이 기록을 지울까요? 지운 기록은 되돌릴 수 없어요.
                        {kind === "CHECKUP" && canAddNew && " 지우면 남은 검사 기록으로 모델 적용 조건을 다시 확인해요."}
                      </span>
                    </span>
                    <span className="grid2" style={{ marginTop: 6 }}>
                      <button className="pill on" disabled={busy} onClick={() => remove(r)}>{busy ? "지우는 중…" : "지우기"}</button>
                      <button className="pill" disabled={busy} onClick={() => setPending(null)}>취소</button>
                    </span>
                    {opError?.key === r.key && <ApiNotice error={opError.error} />}
                  </span>
                ) : (
                  <span style={{ display: "flex", gap: 10 }}>
                    <button className="link" disabled={busy} onClick={() => startEdit(r)}>고치기</button>
                    <button className="link" disabled={busy} onClick={() => { stopEdit(); setDone(null); setPending({ key: r.key, action: "DELETE" }); }}>삭제</button>
                  </span>
                )}
                {editKey === r.key && (
                  <form style={{ width: "100%", marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); askSave(r); }}>
                    <fieldset disabled={busy} style={{ border: 0, padding: 0, margin: 0 }}>
                      <div className={FIELDS[kind].length > 1 ? "grid2" : undefined}>
                        {FIELDS[kind].map((f, i) => (
                          <label key={f.label} className="field">{f.label}
                            <input
                              inputMode={f.decimal ? "decimal" : "numeric"} value={edit.vals[i] ?? ""}
                              onChange={(e) => { const v = e.target.value.replace(f.decimal ? /[^\d.]/g : /\D/g, ""); setEdit((cur) => ({ ...cur, vals: cur.vals.map((x, j) => (j === i ? v : x)) })); clearMsgs(); }}
                            />
                          </label>
                        ))}
                      </div>
                      {kind !== "CHECKUP" && (
                        <div className={kind === "BP" ? "grid2" : undefined}>
                          <label className="field">잰 날
                            <input type="date" value={edit.date} max={todayKey()} onChange={(e) => { setEdit((cur) => ({ ...cur, date: e.target.value })); clearMsgs(); }} />
                          </label>
                          {kind === "BP" && (
                            <label className="field">잰 시각{!r.time && " (선택)"}
                              <input type="time" value={edit.time} onChange={(e) => { setEdit((cur) => ({ ...cur, time: e.target.value })); clearMsgs(); }} />
                            </label>
                          )}
                        </div>
                      )}
                      {kind === "BP" && <p className="sub" style={{ margin: "4px 0 0" }}>측정 시점(방금·오늘·지난 기록)은 고친 날짜에 맞춰 정해지고, 기록한 때보다 뒤로는 고칠 수 없어요. 다시 잰 값은 고치지 말고 새로 기록해 주세요.</p>}
                      {editMsg && <div className="notice warn" style={{ marginTop: 6 }}><span>!</span><span>{editMsg}</span></div>}
                      {opError?.key === r.key && (
                        <>
                          <SafetyAlertNotice alert={opError.error instanceof ApiError ? opError.error.safetyAlert : null} onEmergency={() => nav("/emergency")} />
                          <ApiNotice error={opError.error} onConfirm={() => save(r, true)} />
                        </>
                      )}
                      {pending?.key === r.key && pending.action === "SAVE" ? (
                        <>
                          <div className="notice" style={{ marginTop: 6 }}><span>?</span><span>이 값으로 고칠까요? 고치기 전 값은 남지 않아요.</span></div>
                          <div className="grid2" style={{ marginTop: 6 }}>
                            <button type="button" className="pill on" onClick={() => save(r)}>{busy ? "고치는 중…" : "고치기"}</button>
                            <button type="button" className="pill" onClick={() => setPending(null)}>취소</button>
                          </div>
                        </>
                      ) : (
                        <div className="grid2" style={{ marginTop: 6 }}>
                          <button type="submit" className="pill on">저장</button>
                          <button type="button" className="pill" onClick={stopEdit}>취소</button>
                        </div>
                      )}
                    </fieldset>
                  </form>
                )}
                {editKey !== r.key && done?.key === r.key && doneBox(done)}
              </div>
            ))}
            {live && sec.rows.length < sec.total && (
              <button className="ghost" style={{ width: "100%" }} disabled={busy} onClick={() => more(kind)}>더 보기 ({sec.total - sec.rows.length}건 남음)</button>
            )}
          </section>
        );
      })}
    </>
  );
}
