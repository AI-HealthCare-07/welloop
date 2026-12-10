import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../state/AppState";
import { ApiNotice, useAsync } from "../components/apiNotice";
import * as logApi from "../api/healthLogs";
import * as asmtApi from "../api/assessment";
import type { BpLog, CheckupItem, HealthLog } from "../api/types";
import { shortLabel, toKey } from "../logic/dates";
import { EmergencyInfoCard } from "../components/emergencyCard";

// 제한 계정 (REQ-AUTH-004): 생년월일 정정으로 만 19세 미만이 확인되면 개인 기능(오늘 결과·챌린지·게임·기록 입력·내 건강·리포트)을 멈춘다.
// 정보주체 권리(SR-037)는 계속 보장한다: 본인 기록 열람·삭제, 동의 철회, 회원 탈퇴, 로그아웃.
// 서버는 개인 기능에 403 USER_RESTRICTED를 주고, 화면은 users/me status === "RESTRICTED"로 이 안내를 띄운다.

/** 개인 기능 화면 대신 보여 주는 안내 카드 */
export function RestrictedNotice({ name }: { name?: string }) {
  const nav = useNavigate();
  const { server } = useApp();
  return (
    <>
      <h1>{name ?? "이용 제한"}</h1>
      <div className="notice warn" role="alert">
        <span>!</span>
        <span>
          <b>만 19세 미만으로 확인되어 개인 기능을 쓸 수 없어요.</b> WELLOOP은 만 19세 이상만 이용할 수 있어요.
          건강정보는 더 받지 않고, AI 판정·예측도 하지 않아요.
          {server.restrictedMsg && <><br />{server.restrictedMsg}</>}
        </span>
      </div>
      <div className="card">
        <h2>계속 할 수 있는 것</h2>
        <ul className="plain" style={{ margin: "0 0 10px" }}>
          <li>내 기록 보기·고치기·지우기 (기록 탭)</li>
          <li>건강정보 동의 철회 (설정 › 동의 관리)</li>
          <li>회원 탈퇴 (설정 › 회원 탈퇴)</li>
          <li>로그아웃</li>
        </ul>
        <div className="grid2">
          <button className="ghost" onClick={() => nav("/records")}>내 기록 보기</button>
          <button className="primary" onClick={() => nav("/settings")}>설정으로 가기</button>
        </div>
        <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>생년월일을 잘못 넣었다면 설정 › 회원정보 수정에서 고칠 수 있어요.</p>
      </div>
      <EmergencyInfoCard />
    </>
  );
}

/** 라우트 가드: 제한 계정이면 개인 기능 화면 대신 안내를 보여 준다 */
export function RequireActive({ children, name }: { children: React.ReactNode; name?: string }) {
  const { restricted } = useApp();
  return restricted ? <RestrictedNotice name={name} /> : <>{children}</>;
}

/** vals: 고치기 칸의 현재 값. BP [수축기, 이완기], BODY [허리둘레, 체중], CHECKUP [LDL] */
type Row = { key: string; kind: "BP" | "BODY" | "CHECKUP"; id: number | string; date: string; text: string; vals: string[] };

const FIELDS: Record<Row["kind"], { label: string; decimal: boolean; optional: boolean }[]> = {
  BP: [{ label: "수축기 (mmHg)", decimal: false, optional: false }, { label: "이완기 (mmHg)", decimal: false, optional: false }],
  BODY: [{ label: "허리둘레 (cm)", decimal: true, optional: true }, { label: "체중 (kg)", decimal: true, optional: true }],
  CHECKUP: [{ label: "LDL (mg/dL)", decimal: false, optional: false }],
};

/** 고치기 값 형식 검사. 범위·오타 재확인은 서버가 한다(CONFIRM_REQUIRED → "맞아요, 그대로 저장") */
function editProblem(kind: Row["kind"], vals: string[]): string | null {
  const fs = FIELDS[kind];
  for (let i = 0; i < fs.length; i++) {
    const v = vals[i]?.trim() ?? "";
    if (v === "") { if (!fs[i].optional) return `${fs[i].label}을(를) 넣어 주세요.`; continue; }
    if (!(fs[i].decimal ? /^\d+(\.\d)?$/ : /^\d+$/).test(v) || !(Number(v) > 0)) return `${fs[i].label}은(는) 0보다 큰 숫자로 넣어 주세요.`;
  }
  if (kind === "BODY" && vals.every((v) => !v?.trim())) return "허리둘레나 체중 중 하나는 넣어 주세요.";
  if (kind === "BP" && Number(vals[0]) <= Number(vals[1])) return "수축기(위)가 이완기(아래)보다 커야 해요.";
  return null;
}
const numOrNull = (v: string | undefined) => (v && v.trim() ? Number(v) : null);

/** 제한 계정의 기록 탭: 새 입력 폼 없이 본인 기록 열람·정정·삭제만 (SR-037) */
export function RestrictedRecords() {
  const { live, logs, setLogs, assessment, setAssessment } = useApp();
  const req = useAsync();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [confirmKey, setConfirmKey] = useState<string | null>(null);
  const [editKey, setEditKey] = useState<string | null>(null);
  const [editVals, setEditVals] = useState<string[]>([]);
  const [editMsg, setEditMsg] = useState<string | null>(null);
  const ereq = useAsync();

  const startEdit = (r: Row) => { setConfirmKey(null); setEditKey(r.key); setEditVals([...r.vals]); setEditMsg(null); ereq.setError(null); };
  const stopEdit = () => { setEditKey(null); setEditMsg(null); ereq.setError(null); };

  const saveEdit = (r: Row, confirm = false) => {
    const problem = editProblem(r.kind, editVals);
    setEditMsg(problem);
    if (problem) return;
    const [a, b] = editVals;
    if (live) {
      ereq.run(async () => {
        if (r.kind === "BP") await logApi.updateBpLog(Number(r.id), { pressure_systolic: Number(a), pressure_diastolic: Number(b), confirm_extreme_value: confirm });
        else if (r.kind === "BODY") await logApi.updateHealthLog(Number(r.id), { waist_size: numOrNull(a), weight: numOrNull(b), confirm_extreme_value: confirm });
        else await asmtApi.patchCheckupLdl(Number(r.id), Number(a), confirm);
        await load();
        setEditKey(null);
      });
      return;
    }
    if (r.kind === "BP") setLogs((l) => ({ ...l, homeBp: { ...(l.homeBp ?? {}), [r.date]: { ...(l.homeBp?.[r.date] ?? { at: "" }), sbp: Number(a), dbp: Number(b) } } }));
    else if (r.kind === "BODY") setLogs((l) => {
      const waistLog = { ...(l.waistLog ?? {}) }; const weightLog = { ...(l.weightLog ?? {}) };
      if (numOrNull(a) != null) waistLog[r.date] = Number(a); else delete waistLog[r.date];
      if (numOrNull(b) != null) weightLog[r.date] = Number(b); else delete weightLog[r.date];
      return { ...l, waistLog, weightLog };
    });
    else setAssessment({
      ...assessment,
      checkup_history: (assessment.checkup_history ?? []).map((c) => (c.exam_date === r.date ? { ...c, ldl: Number(a) } : c)),
      checkup: assessment.checkup?.exam_date === r.date ? { ...assessment.checkup, ldl: Number(a) } : assessment.checkup,
    });
    setEditKey(null);
  };

  const load = useCallback(async () => {
    if (!live) return;
    // 목록 조회는 제한 계정도 허용된다. 실패한 목록은 비워 두고 오류만 보여 준다.
    const [bp, hl, ck] = await Promise.all([logApi.listBpLogs(), logApi.listHealthLogs(), asmtApi.listCheckups()]);
    setRows(serverRows(bp.items, hl.items, ck.items));
  }, [live]);

  useEffect(() => { if (live) req.run(load); }, [live]); // eslint-disable-line react-hooks/exhaustive-deps

  const list = live ? rows ?? [] : mockRows(logs, assessment.checkup_history ?? []);

  const remove = (r: Row) => {
    setConfirmKey(null);
    if (live) {
      req.run(async () => {
        if (r.kind === "BP") await logApi.deleteBpLog(Number(r.id));
        else if (r.kind === "BODY") await logApi.deleteHealthLog(Number(r.id));
        else await asmtApi.deleteCheckup(Number(r.id));
        await load();
      });
      return;
    }
    if (r.kind === "BP") setLogs((l) => { const homeBp = { ...(l.homeBp ?? {}) }; delete homeBp[r.date]; return { ...l, homeBp }; });
    else if (r.kind === "BODY") setLogs((l) => {
      const waistLog = { ...(l.waistLog ?? {}) }; const weightLog = { ...(l.weightLog ?? {}) };
      delete waistLog[r.date]; delete weightLog[r.date];
      return { ...l, waistLog, weightLog };
    });
    else setAssessment({ ...assessment, checkup_history: (assessment.checkup_history ?? []).filter((c) => c.exam_date !== r.date) });
  };

  return (
    <>
      <h1>기록</h1>
      <div className="notice warn">
        <span>!</span>
        <span>만 19세 미만으로 확인되어 새 기록은 넣을 수 없어요. 이미 남긴 내 기록은 보고, 고치고, 지울 수 있어요.</span>
      </div>
      <ApiNotice error={req.error} />
      {live && rows == null && req.busy && <p className="sub">불러오는 중…</p>}
      {list.length === 0 && !(live && rows == null) && <p className="sub">남아 있는 기록이 없어요.</p>}
      {list.map((r) => (
        <div key={r.key} className="card list-row" style={{ alignItems: "center", flexWrap: "wrap" }}>
          <div className="ico">{r.kind === "BP" ? "♥" : r.kind === "BODY" ? "📏" : "🩺"}</div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="t">{r.text}</div>
            <div className="d">{shortLabel(r.date)}</div>
          </div>
          {editKey === r.key ? null : confirmKey === r.key ? (
            <span style={{ display: "flex", gap: 6 }}>
              <button className="pill on" disabled={req.busy} onClick={() => remove(r)}>지우기</button>
              <button className="pill" onClick={() => setConfirmKey(null)}>취소</button>
            </span>
          ) : (
            <span style={{ display: "flex", gap: 10 }}>
              <button className="link" onClick={() => startEdit(r)}>고치기</button>
              <button className="link" onClick={() => { stopEdit(); setConfirmKey(r.key); }}>삭제</button>
            </span>
          )}
          {editKey === r.key && (
            <form style={{ width: "100%", marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); saveEdit(r); }}>
              <div className={FIELDS[r.kind].length > 1 ? "grid2" : undefined}>
                {FIELDS[r.kind].map((f, i) => (
                  <label key={f.label} className="field">{f.label}
                    <input
                      inputMode={f.decimal ? "decimal" : "numeric"} value={editVals[i] ?? ""}
                      onChange={(e) => { const v = e.target.value.replace(f.decimal ? /[^\d.]/g : /\D/g, ""); setEditVals((cur) => cur.map((x, j) => (j === i ? v : x))); setEditMsg(null); ereq.setError(null); }}
                    />
                  </label>
                ))}
              </div>
              {editMsg && <div className="notice warn" style={{ marginTop: 6 }}><span>!</span><span>{editMsg}</span></div>}
              <ApiNotice error={ereq.error} onConfirm={() => saveEdit(r, true)} />
              <div className="grid2" style={{ marginTop: 6 }}>
                <button type="submit" className="pill on" disabled={ereq.busy}>저장</button>
                <button type="button" className="pill" onClick={stopEdit}>취소</button>
              </div>
            </form>
          )}
        </div>
      ))}
      <p className="sub">지운 기록은 되돌릴 수 없어요. 건강정보 전체를 지우려면 설정 › 동의 관리에서 철회하거나 회원 탈퇴를 해 주세요.</p>
    </>
  );
}

function serverRows(bp: BpLog[], hl: HealthLog[], ck: CheckupItem[]): Row[] {
  const out: Row[] = [
    ...bp.map((b): Row => ({ key: `bp-${b.bp_log_id}`, kind: "BP", id: b.bp_log_id, date: toKey(new Date(b.measured_at)), text: `혈압 ${b.pressure_systolic}/${b.pressure_diastolic} mmHg`, vals: [String(b.pressure_systolic), String(b.pressure_diastolic)] })),
    ...hl.map((h): Row => ({ key: `hl-${h.health_log_id}`, kind: "BODY", id: h.health_log_id, date: h.log_date, text: bodyText(h.waist_size, h.weight), vals: [str(h.waist_size), str(h.weight)] })),
    ...ck.map((c): Row => ({ key: `ck-${c.record_id}`, kind: "CHECKUP", id: c.record_id, date: c.checkup_date, text: `검진 결과${c.ldl_cholesterol != null ? ` · LDL ${c.ldl_cholesterol} mg/dL` : ""}`, vals: [str(c.ldl_cholesterol)] })),
  ];
  return out.sort((a, b) => b.date.localeCompare(a.date));
}

function mockRows(logs: ReturnType<typeof useApp>["logs"], history: { exam_date: string | null; ldl: number | null }[]): Row[] {
  const out: Row[] = [];
  for (const [d, v] of Object.entries(logs.homeBp ?? {})) out.push({ key: `bp-${d}`, kind: "BP", id: d, date: d, text: `혈압 ${v.sbp}/${v.dbp} mmHg`, vals: [String(v.sbp), String(v.dbp)] });
  const days = new Set([...Object.keys(logs.waistLog ?? {}), ...Object.keys(logs.weightLog ?? {})]);
  for (const d of days) {
    const w = logs.waistLog?.[d] ?? null, kg = logs.weightLog?.[d] ?? null;
    out.push({ key: `hl-${d}`, kind: "BODY", id: d, date: d, text: bodyText(w, kg), vals: [str(w), str(kg)] });
  }
  for (const c of history) if (c.exam_date) out.push({ key: `ck-${c.exam_date}`, kind: "CHECKUP", id: c.exam_date, date: c.exam_date, text: `검진 결과${c.ldl != null ? ` · LDL ${c.ldl} mg/dL` : ""}`, vals: [str(c.ldl)] });
  return out.sort((a, b) => b.date.localeCompare(a.date));
}

const str = (v: number | null | undefined) => (v == null ? "" : String(v));

function bodyText(waist: number | null, weight: number | null) {
  return [waist != null ? `허리둘레 ${waist}cm` : null, weight != null ? `체중 ${weight}kg` : null].filter(Boolean).join(" · ") || "신체 기록";
}
