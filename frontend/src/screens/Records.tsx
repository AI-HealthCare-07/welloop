import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented } from "../components/ui";
import { BpHoldCard } from "./ChallengePicker";
import { bpLevel, latestHomeBp } from "../logic/challenges";
import { addDays, shortLabel, todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";
import type { BpHold, BpTiming, PracticeLogs, YesNoUnknown } from "../types";
import { ApiError, type SafetyAlertLike } from "../api/client";
import { ApiNotice, SafetyAlertNotice, useAsync } from "../components/apiNotice";
import { TIMING_TO_DTO, measuredAt } from "../api/healthLogs";
import type { BpLogSaved } from "../api/types";
import { BpBand, HIGH_BP_SYMPTOMS, LOW_BP_SYMPTOMS, RemeasureTimer, SymptomChips } from "../components/bpViz";

// 기록 탭: 혈압·허리둘레·체중·증상(MRS)·LDL, 복약, 수면. 수면은 챌린지가 아닌 건강 기록이다.
// 기록이 없는 지표는 목업 값 대신 "기록 없음"으로 보여 준다 (REQ-LOG-006, REQ-DASH-005).
export default function Records() {
  const nav = useNavigate();
  const { assessment, logs, update, live, sv } = useApp();
  const med = useAsync();
  const t = todayKey();
  const bp = latestHomeBp(logs);
  const waist = latestOf(logs.waistLog);
  const weight = latestOf(logs.weightLog);
  const ck = assessment.checkup;

  if (!assessment.consent_health_data) {
    return (
      <>
        <h1>기록</h1>
        <div className="notice"><span>ⓘ</span><span>혈압·허리둘레·증상 같은 건강 기록은 건강정보 수집·이용에 동의해야 쓸 수 있어요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정 › 동의 관리로 가기</button>
      </>
    );
  }

  // 이번 주 가정혈압 평균: 최소 관측 3일 (TBD-013 제안, 평균 방식 TBD-024)
  const weekBp = weekKeys().map((k) => logs.homeBp?.[k]).filter((v): v is NonNullable<typeof v> => !!v);
  const avg = weekBp.length >= 3
    ? `${Math.round(weekBp.reduce((s, v) => s + v.sbp, 0) / weekBp.length)}/${Math.round(weekBp.reduce((s, v) => s + v.dbp, 0) / weekBp.length)}`
    : null;

  return (
    <>
      <h1>기록</h1>
      <div className="stat-grid">
        {bp ? (
          <Stat ico="♥" k={bp.date === t ? "혈압 (오늘)" : `혈압 (${shortLabel(bp.date)})`} v={`${bp.sbp}/${bp.dbp}`} u="mmHg" />
        ) : ck?.sbp != null ? (
          <Stat ico="♥" k="혈압 (검진 수축기)" v={String(ck.sbp)} u="mmHg" />
        ) : (
          <Stat ico="♥" k="혈압" v="기록 없음" u="" />
        )}
        {waist ? (
          <Stat ico="📏" k={`허리둘레 (${shortLabel(waist.date)})`} v={String(waist.v)} u="cm" />
        ) : ck?.waist_cm != null ? (
          <Stat ico="📏" k="허리둘레 (검진)" v={String(ck.waist_cm)} u="cm" />
        ) : (
          <Stat ico="📏" k="허리둘레" v="기록 없음" u="" />
        )}
        {/* MRS는 한국어판 이용허락(TBD-032) 전이라 점수를 보여 주지 않는다 (REQ-LOG-007) */}
        <Stat ico="💬" k="갱년기 증상 (MRS)" v="준비 중" u="" />
        {ck?.ldl != null ? <Stat ico="⚗" k="LDL" v={String(ck.ldl)} u="mg/dL" /> : <Stat ico="⚗" k="LDL" v="기록 없음" u="" />}
      </div>
      <div className="notice">
        <span>ⓘ</span>
        <span>{avg ? `이번 주 가정혈압 평균 ${avg} mmHg (${weekBp.length}일)` : `평균을 내려면 이번 주에 ${3 - weekBp.length}일 더 재 주세요`}</span>
      </div>
      <BpHoldCard />
      <HomeBpCard />
      <BodyCard weight={weight} />
      <button className="ghost" style={{ width: "100%", marginBottom: 12 }} onClick={() => nav("/checkup")}>🩺 검진 결과 넣기 (사진·PDF·직접)</button>
      <div className="card">
        <div className="list-row" style={{ marginBottom: 10 }}><div className="ico">💊</div><div className="t">콜레스테롤 약</div></div>
        {/* 현재 복용 여부만 IN-027(assessment.lipid_med)에 갱신한다. 이력·약 이름은 받지 않는다 (REQ-LOG-008) */}
        <Segmented<YesNoUnknown>
          options={[{ value: "YES", label: "먹어요" }, { value: "NO", label: "안 먹어요" }, { value: "UNKNOWN", label: "모름" }]}
          value={assessment.lipid_med}
          onChange={(v) => (live ? med.run(() => sv.setMedication(v)) : update("lipid_med", v))} // 서버: PATCH /medication-status
        />
        <ApiNotice error={med.error} />
        <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>지금 먹는지만 남겨요. 약을 바꾸거나 끊는 건 의료진과 상의해요.</p>
      </div>
      <div className="card">
        <div className="list-row" style={{ marginBottom: 10 }}>
          <div className="ico">🕒</div>
          <div><div className="t">수면·기상 시간</div><div className="d">기록 없음</div></div>
        </div>
        <div className="grid2">
          <button className="ghost" disabled>잘게요</button>
          <button className="ghost" disabled>일어났어요</button>
        </div>
        <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>수면 기록은 준비 중이에요. 챌린지가 아니라 건강 기록이에요.</p>
      </div>
    </>
  );
}

function latestOf(rec?: Record<string, number>): { date: string; v: number } | null {
  if (!rec) return null;
  const keys = Object.keys(rec).sort();
  if (!keys.length) return null;
  const k = keys[keys.length - 1];
  return { date: k, v: rec[k] };
}

function Stat({ ico, k, v, u }: { ico: string; k: string; v: string; u: string }) {
  return (
    <div className="stat">
      <div className="ico" style={{ width: 30, height: 30, borderRadius: 8, background: "var(--accent-soft)", display: "grid", placeItems: "center", marginBottom: 6 }}>{ico}</div>
      <div className="k">{k}</div>
      <div className="v" style={u ? undefined : { fontSize: 15, color: "var(--muted)" }}>{v}<span className="u">{u}</span></div>
    </div>
  );
}

/**
 * 입력 범위 검사 (NFR-103 §3.5 혈압, §3.6 신체계측). 서비스 입력 기준이며 임상적 정상 범위가 아니다.
 * ok: 일반 허용, hard: 오타 재확인 후 허용 경계. hard 밖은 거부.
 */
type RangeResult = "EMPTY" | "INVALID" | "REJECT" | "CONFIRM" | "OK";
function rangeCheck(raw: string, ok: [number, number], hard: [number, number], decimal: boolean): RangeResult {
  if (raw.trim() === "") return "EMPTY";
  if (!(decimal ? /^\d+(\.\d)?$/ : /^\d+$/).test(raw)) return "INVALID";
  const v = Number(raw);
  if (!(v > 0)) return "INVALID"; // 0·음수 거부
  if (v < hard[0] || v > hard[1]) return "REJECT";
  if (v < ok[0] || v > ok[1]) return "CONFIRM";
  return "OK";
}

const timingLabel: Record<BpTiming, string> = { NOW: "방금", TODAY: "오늘", DAYS_1_2: "1~2일 전", DAYS_3_PLUS: "3일 이상 전" };

/** 혈압 기록 뒤 안전 제한 상태 (SR-035). 3일 이상 전 수치로는 현재 상태를 판정하지 않는다. */
function nextHold(cur: BpHold | null | undefined, level: ReturnType<typeof bpLevel>, timing: BpTiming, day: string) {
  let hold = cur ?? null;
  let released = false;
  if (timing !== "DAYS_3_PLUS") {
    if (level === "HIGH" || level === "LOW") {
      if (hold?.reason !== "EMERGENCY") hold = { reason: level, since: day };
    } else if (timing === "NOW" && hold && hold.reason !== "EMERGENCY") {
      hold = null; // "방금" 다시 잰 값이 기준 안일 때만 푼다. 응급 의심은 의료진 재개 확인으로만 푼다
      released = true;
    }
  }
  return { hold, released };
}

type BpResultState = { level: ReturnType<typeof bpLevel>; timing: BpTiming; released: boolean; emergencyHold: boolean };

// 가정혈압 입력 + 측정 시점 + 현재 증상 확인 (§3.5, SR-035, IN-064).
// - 오타 확인(NFR-103)과 응급 안내(SR-035)는 서로 독립이다. 증상 답과 관계없이 기록은 저장할 수 있다.
// - 고혈압 관련 증상 + 방금 잰 SBP>180 또는 DBP>120이면 즉시 119. 저혈압 일반 증상은 재측정·진료 안내.
function HomeBpCard() {
  const nav = useNavigate();
  const { logs, setLogs, live, sv } = useApp();
  const req = useAsync();
  const [saved, setSaved] = useState<BpLogSaved | null>(null);
  const [rejectAlert, setRejectAlert] = useState<SafetyAlertLike | null>(null); // 400 본문의 safety_alert
  const t = todayKey();
  const [sbp, setSbp] = useState("");
  const [dbp, setDbp] = useState("");
  const [typoOk, setTypoOk] = useState(false);
  const [timing, setTiming] = useState<BpTiming | null>(null);
  const [pastDay, setPastDay] = useState<"1" | "2">("1");
  const [oldDate, setOldDate] = useState(addDays(t, -3));
  const [q1, setQ1] = useState<"YES" | "NO" | null>(null); // 고혈압 관련 증상
  const [q1Acute, setQ1Acute] = useState<"YES" | "NO" | null>(null);
  const [q2, setQ2] = useState<"YES" | "NO" | null>(null); // 저혈압 관련 증상
  const [q2Acute, setQ2Acute] = useState<"YES" | "NO" | null>(null);
  const [result, setResult] = useState<BpResultState | null>(null);

  const sr = rangeCheck(sbp, [70, 250], [50, 300], false);
  const dr = rangeCheck(dbp, [30, 170], [20, 200], false);
  const s = Number(sbp), d = Number(dbp);
  const bothNumbers = (sr === "OK" || sr === "CONFIRM") && (dr === "OK" || dr === "CONFIRM");
  const swapped = bothNumbers && s <= d;
  const needTypo = !swapped && (sr === "CONFIRM" || dr === "CONFIRM");
  const lowPulse = bothNumbers && !swapped && s - d < 10;
  const dateOk = timing !== "DAYS_3_PLUS" || (oldDate >= addDays(t, -365) && oldDate <= addDays(t, -3));
  const canSave = bothNumbers && !swapped && (!needTypo || typoOk) && timing != null && dateOk;

  // 응급 판단에는 입력 범위 밖 수치도 쓴다 (검증 통과가 응급 안내의 선행 조건이 아님, §3.5)
  const rawS = /^\d+$/.test(sbp) ? s : null, rawD = /^\d+$/.test(dbp) ? d : null;
  // 혈압 구간별 증상 문진 (12/10 구조 변경): 두 값을 다 넣은 뒤 고혈압 구간이면 ①만, 저혈압 구간이면 ②만, 그 외는 생략.
  // 갑작스러운 흉통·마비 같은 공통 응급 증상은 혈압과 무관하므로 오늘 화면의 상시 119 안내로 분리했다.
  const bothRaw = rawS != null && rawD != null;
  const rangeHigh = bothRaw && (rawS! > 180 || rawD! > 120);
  const rangeLow = bothRaw && !rangeHigh && (rawS! < 90 || rawD! < 60);
  const currentHigh = timing === "NOW" && rangeHigh;
  const emergency = (rangeHigh && q1 === "YES" && (currentHigh || q1Acute === "YES")) || (rangeLow && q2 === "YES" && q2Acute === "YES");

  // 구간이 바뀌면 이전 구간의 증상 답은 지운다 (다른 구간 답이 판정에 섞이지 않게)
  const range = rangeHigh ? "HIGH" : rangeLow ? "LOW" : "OK";
  useEffect(() => {
    if (range !== "HIGH") { setQ1(null); setQ1Acute(null); }
    if (range !== "LOW") { setQ2(null); setQ2Acute(null); }
  }, [range]);

  // 응급 의심이면 관련 챌린지·독려를 멈춘다 (SR-035). 저장 여부와 관계없다.
  useEffect(() => {
    if (emergency && logs.bpHold?.reason !== "EMERGENCY") setLogs((l) => ({ ...l, bpHold: { reason: "EMERGENCY", since: todayKey() } }));
  }, [emergency]); // eslint-disable-line react-hooks/exhaustive-deps

  const changed = () => { setResult(null); setSaved(null); setTypoOk(false); };

  const save = (confirm = typoOk) => {
    if (!timing) return;
    const day = timing === "NOW" || timing === "TODAY" ? t : timing === "DAYS_1_2" ? addDays(t, -Number(pastDay)) : oldDate;
    if (live) {
      // POST /blood-pressure-logs. 증상 답은 판정에만 쓰고 저장하지 않는다. 안전 안내는 서버 safety_alert를 먼저 보여 준다.
      // 응답이 오면 다른 API(다시 불러오기)를 기다리지 않고 바로 안내를 띄운다 (sv.addBp가 응답을 먼저 돌려준다).
      // 입력이 거부된 400이어도 본문에 safety_alert가 있으면 응급 안내를 먼저 보여 준다.
      setResult(null);
      setSaved(null);
      setRejectAlert(null);
      req.run(async () => {
        const r = await sv.addBp({
          measured_at: measuredAt(day, timing),
          pressure_systolic: s,
          pressure_diastolic: d,
          measure_timing: TIMING_TO_DTO[timing],
          confirm_extreme_value: confirm,
          has_emergency_symptom: emergency,
          high_bp_symptom: !rangeHigh || q1 == null ? null : q1 === "YES",
          high_bp_symptom_acute: !rangeHigh || q1Acute == null ? null : q1Acute === "YES",
          low_bp_symptom: !rangeLow || q2 == null ? null : q2 === "YES",
          low_bp_symptom_acute: !rangeLow || q2Acute == null ? null : q2Acute === "YES",
        }).catch((e: unknown) => {
          if (e instanceof ApiError && e.safetyAlert) setRejectAlert(e.safetyAlert);
          throw e;
        });
        setSaved(r);
      });
      return;
    }
    const at = timing === "NOW" ? new Date().toTimeString().slice(0, 5) : "";
    const level = bpLevel(s, d);
    const { released, hold } = nextHold(logs.bpHold, level, timing, day);
    setLogs((l: PracticeLogs) => ({
      ...l,
      homeBp: { ...(l.homeBp ?? {}), [day]: { sbp: s, dbp: d, at } },
      bpTiming: { ...(l.bpTiming ?? {}), [day]: timing },
      bpHold: nextHold(l.bpHold, level, timing, day).hold,
    }));
    setResult({ level, timing, released, emergencyHold: hold?.reason === "EMERGENCY" });
  };

  const yn = (v: "YES" | "NO" | null, set: (v: "YES" | "NO") => void, labels = ["있어요", "없어요"]) => (
    <Segmented<"YES" | "NO" | ""> options={[{ value: "YES", label: labels[0] }, { value: "NO", label: labels[1] }]} value={v ?? ""} onChange={(x) => { if (x) set(x); }} />
  );

  return (
    <div className="card">
      <h2>혈압 기록</h2>
      {emergency && (
        <div className="notice warn" style={{ marginBottom: 10 }}>
          <span>⚠</span>
          <span>
            <b>응급상황이 의심돼요. 즉시 119에 연락하세요.</b> 다시 재거나 기다리지 않아도 돼요. 몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요.
            <button className="ghost danger" style={{ width: "100%", marginTop: 8 }} onClick={() => nav("/emergency")}>119 안내 보기</button>
          </span>
        </div>
      )}
      <div className="grid2">
        <label className="field">수축기 (위)<input inputMode="numeric" value={sbp} onChange={(e) => { setSbp(e.target.value.replace(/\D/g, "")); changed(); }} placeholder="예: 128" /></label>
        <label className="field">이완기 (아래)<input inputMode="numeric" value={dbp} onChange={(e) => { setDbp(e.target.value.replace(/\D/g, "")); changed(); }} placeholder="예: 82" /></label>
      </div>
      {(sr === "INVALID" || dr === "INVALID") && <div className="notice warn"><span>!</span><span>0보다 큰 숫자(mmHg)로 넣어 주세요.</span></div>}
      {(sr === "REJECT" || dr === "REJECT") && (
        <div className="notice warn"><span>!</span><span>입력할 수 있는 범위를 벗어났어요 (수축기 50~300, 이완기 20~200). 숫자를 다시 확인해 주세요.</span></div>
      )}
      {swapped && <div className="notice warn"><span>!</span><span>수축기(위)가 이완기(아래)보다 커야 해요. 칸이 바뀌었을 수 있어요.</span></div>}
      {needTypo && (
        <div className="notice warn">
          <span>?</span>
          <span>
            흔하지 않은 수치예요. 잘못 누르지 않았는지 확인해 주세요.
            <span className="choices" style={{ marginTop: 6 }}>
              <button className={`choice ${typoOk ? "on" : ""}`} onClick={() => setTypoOk(!typoOk)}>오타가 아니에요</button>
            </span>
          </span>
        </div>
      )}
      {bothNumbers && !swapped && <BpBand sbp={s} dbp={d} />}
      {lowPulse && <div className="notice"><span>ⓘ</span><span>위·아래 차이가 10 미만이에요. 한 번 더 확인해 주세요. 맞으면 그대로 저장할 수 있어요.</span></div>}

      <p style={{ margin: "10px 0 6px", fontWeight: 700 }}>언제 잰 혈압인가요?</p>
      <Segmented<BpTiming | ""> options={(Object.keys(timingLabel) as BpTiming[]).map((k) => ({ value: k, label: timingLabel[k] }))} value={timing ?? ""} onChange={(v) => { if (v) { setTiming(v); setResult(null); } }} />
      {timing === "DAYS_1_2" && (
        <div style={{ marginTop: 8 }}>
          <Segmented<"1" | "2"> options={[{ value: "1", label: `어제 (${shortLabel(addDays(t, -1))})` }, { value: "2", label: `그저께 (${shortLabel(addDays(t, -2))})` }]} value={pastDay} onChange={setPastDay} />
        </div>
      )}
      {timing === "DAYS_3_PLUS" && (
        <label className="field" style={{ marginTop: 8 }}>잰 날 (최근 1년)
          <input type="date" value={oldDate} min={addDays(t, -365)} max={addDays(t, -3)} onChange={(e) => setOldDate(e.target.value)} />
        </label>
      )}
      {(timing === "TODAY" || timing === "DAYS_1_2") && <p className="sub" style={{ margin: "6px 0 0" }}>기록은 남기고, 지금 상태는 다시 재서 '방금'으로 넣어 주세요.</p>}
      {timing === "DAYS_3_PLUS" && <p className="sub" style={{ margin: "6px 0 0" }}>지난 수치로는 지금 상태를 판단하지 않아요. 기록만 남겨요.</p>}

      {rangeHigh && (<>
      <p style={{ margin: "12px 0 4px", fontWeight: 700 }}>혈압이 높아요. 지금 이런 증상이 있나요?</p>
      <SymptomChips items={HIGH_BP_SYMPTOMS} label="고혈압 관련 증상" />
      {yn(q1, (v) => { setQ1(v); setQ1Acute(null); })}
      {q1 === "YES" && !currentHigh && (
        <>
          <p style={{ margin: "8px 0 6px", fontSize: 13 }}>이 증상이 새로 생겼거나 갑자기 심해졌나요?</p>
          {yn(q1Acute, setQ1Acute, ["네", "아니요"])}
          {q1Acute === "NO" && (
            <div className="notice" style={{ marginTop: 8 }}><span>ⓘ</span><span>증상이 이어지면 가능한 한 빨리 의료진과 상담해 보세요. 갑자기 심해지면 바로 119에 연락하세요.</span></div>
          )}
        </>
      )}
      </>)}

      {rangeLow && (<>
      <p style={{ margin: "12px 0 4px", fontWeight: 700 }}>혈압이 낮아요. 지금 이런 증상이 있나요?</p>
      <SymptomChips items={LOW_BP_SYMPTOMS} label="저혈압 관련 증상" />
      {yn(q2, (v) => { setQ2(v); setQ2Acute(null); })}
      {q2 === "YES" && (
        <>
          <p style={{ margin: "8px 0 6px", fontSize: 13 }}>기절했거나 정신이 흐려지나요? 또는 증상이 점점 심해지고 있나요?</p>
          {yn(q2Acute, setQ2Acute, ["네", "아니요"])}
          {q2Acute === "NO" && (
            <div className="notice" style={{ marginTop: 8 }}><span>ⓘ</span><span>1~2분 쉬고 다시 재 보고, 증상과 변화를 살펴보세요. 증상이 계속되면 진료를 받아 보세요.</span></div>
          )}
        </>
      )}
      </>)}

      <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={!canSave || req.busy} onClick={() => save()}>저장하기</button>
      {(rangeHigh || rangeLow) && <p className="sub" style={{ margin: "6px 0 0" }}>증상 답과 관계없이 혈압은 기록할 수 있어요.</p>}

      {result && <BpResult r={result} />}
      <SafetyAlertNotice alert={rejectAlert} onEmergency={() => nav("/emergency")} />
      <ApiNotice error={req.error} onConfirm={() => save(true)} />
      {saved && <LiveBpResult r={saved} onEmergency={() => nav("/emergency")} />}
    </div>
  );
}

/** 서버 모드 저장 결과: safety_alert(119·재측정·연락 안내)를 맨 먼저, 그다음 안내·경고·제한 해제 여부 */
function LiveBpResult({ r, onEmergency }: { r: BpLogSaved; onEmergency: () => void }) {
  const a = r.safety_alert;
  return (
    <>
      <SafetyAlertNotice alert={a} onEmergency={onEmergency} />
      {a?.alert_type === "REMEASURE" && <RemeasureTimer />}
      <div className="notice" style={{ marginTop: 10 }}>
        <span>✓</span>
        <span>
          {r.notice ?? "혈압을 기록했어요."}
          {r.warnings.includes("LOW_PULSE_PRESSURE") && " 위·아래 차이가 10 미만이에요."}
          {r.hold_released && " 다시 잰 혈압이 기준 안이라 몸을 움직이는 챌린지를 다시 할 수 있어요."}
          {r.safety_hold.held && !a && " 혈압 안전 제한은 아직 유지 중이에요."}
        </span>
      </div>
    </>
  );
}

function BpResult({ r }: { r: BpResultState }) {
  const abnormal = r.level === "HIGH" || r.level === "LOW";
  if (r.timing === "DAYS_3_PLUS") {
    return (
      <div className="notice" style={{ marginTop: 10 }}>
        <span>✓</span>
        <span>기록했어요. 지난 수치로는 지금 상태를 판단하지 않아요. 지금 다시 재 보고, 걱정되면 진료 상담을 받아 보세요.</span>
      </div>
    );
  }
  if (r.timing !== "NOW") {
    return (
      <div className={`notice ${abnormal ? "warn" : ""}`} style={{ marginTop: 10 }}>
        <span>{abnormal ? "⚠" : "✓"}</span>
        <span>
          기록했어요. 지금 다시 재서 '방금'으로 넣어 주세요.
          {abnormal && " 기준 밖 수치라 다시 잴 때까지 몸을 움직이는 챌린지는 쉬어요."}
        </span>
      </div>
    );
  }
  if (r.level === "HIGH") {
    return (<>
      <div className="notice warn" style={{ marginTop: 10 }}>
        <span>⚠</span>
        <span>혈압이 매우 높아요. 1~2분 쉬고 다시 재 보세요. 다시 재도 높으면 가능한 한 빨리 의료진에게 연락하세요. 혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요.</span>
      </div>
      <RemeasureTimer />
    </>);
  }
  if (r.level === "LOW") {
    return (<>
      <div className="notice warn" style={{ marginTop: 10 }}>
        <span>⚠</span>
        <span>혈압이 낮아요. 1~2분 쉬고 다시 재 보고, 어지러움 같은 증상과 변화를 살펴보세요. 증상이 계속되면 진료를 받아 보세요. 혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요.</span>
      </div>
      <RemeasureTimer />
    </>);
  }
  return (
    <div className="notice" style={{ marginTop: 10 }}>
      <span>✓</span>
      <span>
        혈압을 기록했어요.
        {r.released && " 다시 잰 혈압이 기준 안이라 몸을 움직이는 챌린지를 다시 할 수 있어요. 증상이 이어지면 쉬고 진료를 받아 보세요."}
        {r.emergencyHold && " 응급 의심 증상으로 멈춘 챌린지는 의료진에게 재개를 확인한 뒤 다시 시작해요."}
      </span>
    </div>
  );
}

// 허리둘레(실측)·체중 일상 기록 (REQ-LOG-002, IN-063, §3.6).
// 키(IN-041)가 있으면 BMI 13 미만·50 초과, 허리둘레가 키의 80% 초과일 때 재확인한다. 키가 없으면 교차검증은 생략한다.
function BodyCard({ weight }: { weight: { date: string; v: number } | null }) {
  const { setLogs, assessment, live, sv } = useApp();
  const req = useAsync();
  const t = todayKey();
  const [day, setDay] = useState(t);
  const [waist, setWaist] = useState("");
  const [kg, setKg] = useState("");
  const [typoOk, setTypoOk] = useState(false);
  const [saved, setSaved] = useState(false);

  const wr = rangeCheck(waist, [55, 130], [40, 200], true);
  const kr = rangeCheck(kg, [35, 150], [20, 300], true);
  const bad = [wr, kr].some((x) => x === "INVALID" || x === "REJECT");
  const h = assessment.height_cm ?? null;
  const bmi = h && kr !== "EMPTY" && !bad ? Number(kg) / (h / 100) ** 2 : null;
  const crossOdd = (bmi != null && (bmi < 13 || bmi > 50)) || (h != null && wr !== "EMPTY" && !bad && Number(waist) > h * 0.8);
  const needTypo = !bad && (wr === "CONFIRM" || kr === "CONFIRM" || crossOdd);
  const any = wr !== "EMPTY" || kr !== "EMPTY";
  const dateOk = day >= addDays(t, -365) && day <= t;
  const canSave = any && !bad && (!needTypo || typoOk) && dateOk;

  const save = (confirm = typoOk) => {
    if (live) {
      // POST /health-logs (실측 허리둘레·체중). 오타 재확인·키 교차검증은 서버 CONFIRM_REQUIRED로도 온다.
      req.run(async () => {
        try {
          await sv.addHealthLog({
            log_date: day,
            waist_size: wr !== "EMPTY" ? Number(waist) : null,
            weight: kr !== "EMPTY" ? Number(kg) : null,
            confirm_extreme_value: confirm,
          });
        } catch (e) {
          if (e instanceof ApiError && e.needsConfirm) setTypoOk(false);
          throw e;
        }
        setSaved(true); setWaist(""); setKg(""); setTypoOk(false);
      });
      return;
    }
    setLogs((l) => ({
      ...l,
      ...(wr !== "EMPTY" ? { waistLog: { ...(l.waistLog ?? {}), [day]: Number(waist) } } : {}),
      ...(kr !== "EMPTY" ? { weightLog: { ...(l.weightLog ?? {}), [day]: Number(kg) } } : {}),
    }));
    setSaved(true); setWaist(""); setKg(""); setTypoOk(false);
  };
  const edit = (set: (v: string) => void) => (e: React.ChangeEvent<HTMLInputElement>) => { set(e.target.value.replace(/[^\d.]/g, "")); setSaved(false); setTypoOk(false); };

  return (
    <div className="card">
      <h2>허리둘레 · 체중 기록</h2>
      <p className="sub" style={{ margin: "0 0 8px" }}>
        최근 체중: {weight ? `${weight.v}kg (${shortLabel(weight.date)})` : "기록 없음"} · 허리둘레는 줄자로 잰 값만 넣어 주세요.
      </p>
      <div className="grid2">
        <label className="field">허리둘레 (cm)<input inputMode="decimal" value={waist} onChange={edit(setWaist)} placeholder="예: 82.5" /></label>
        <label className="field">체중 (kg)<input inputMode="decimal" value={kg} onChange={edit(setKg)} placeholder="예: 58.2" /></label>
      </div>
      <label className="field">잰 날 (최근 1년)<input type="date" value={day} min={addDays(t, -365)} max={t} onChange={(e) => { setDay(e.target.value); setSaved(false); }} /></label>
      {bad && <div className="notice warn"><span>!</span><span>입력할 수 있는 범위를 벗어났어요 (허리둘레 40~200cm, 체중 20~300kg, 소수 첫째 자리까지).</span></div>}
      {needTypo && (
        <div className="notice warn">
          <span>?</span>
          <span>
            {crossOdd ? "키와 함께 보면 흔하지 않은 수치예요." : "흔하지 않은 수치예요."} 잘못 누르지 않았는지 확인해 주세요.
            <span className="choices" style={{ marginTop: 6 }}>
              <button className={`choice ${typoOk ? "on" : ""}`} onClick={() => setTypoOk(!typoOk)}>오타가 아니에요</button>
            </span>
          </span>
        </div>
      )}
      <button className="primary" style={{ width: "100%", marginTop: 6 }} disabled={!canSave || req.busy} onClick={() => save()}>저장하기</button>
      <ApiNotice error={req.error} onConfirm={() => save(true)} />
      {saved && <div className="notice" style={{ marginTop: 10 }}><span>✓</span><span>기록했어요.</span></div>}
    </div>
  );
}
