import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Segmented } from "../components/ui";
import { BpHoldCard } from "./ChallengePicker";
import { bpBand, bpBandExtreme, bpBandSide, bpMixed, latestHomeBp, type BpBandKind } from "../logic/challenges";
import { addDays, shortLabel, todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";
import { latestWaist } from "../logic/bodyTrends";
import type { BpHold, BpTiming, PracticeLogs, YesNoUnknown } from "../types";
import { ApiError, type SafetyAlertLike } from "../api/client";
import { ApiNotice, SafetyAlertNotice, useAsync } from "../components/apiNotice";
import { TIMING_TO_DTO } from "../api/healthLogs";
import type { BpLogSaved } from "../api/types";
import { BpBand, HIGH_BP_SYMPTOMS, LOW_BP_SYMPTOMS, RemeasureTimer, SymptomChips } from "../components/bpViz";
import { SleepCard, sleepStatusText } from "../components/sleepCard";
import { weeklyHomeBp } from "../logic/bpStats";

// 기록 탭: 혈압·허리둘레·체중·증상(MRS)·LDL, 복약, 수면. 수면은 챌린지가 아닌 건강 기록이다.
// 기록이 없는 지표는 목업 값 대신 "기록 없음"으로 보여 준다 (REQ-LOG-006, REQ-DASH-005).
export default function Records() {
  const nav = useNavigate();
  const { assessment, logs, live, server } = useApp();
  const t = todayKey();
  const bp = latestHomeBp(logs);
  const waist = latestWaist(logs, assessment).now; // 직접 잰 값·검진값 중 실제 측정일이 가장 늦은 값 (IN-063)
  const weight = latestOf(logs.weightLog);
  const ck = assessment.checkup;

  if (!assessment.consent_health_data) {
    // 동의 조회 실패(이전 상태 없음)는 미동의가 아니다 — 공통 안내(MainLayout)에서 다시 불러온다
    if (live && server.consentStatus === "unknown") {
      return (
        <>
          <h1>기록</h1>
          <div className="notice"><span>ⓘ</span><span>건강정보 동의 상태를 확인하지 못해 기록을 열지 않았어요. 위 안내에서 다시 불러와 주세요.</span></div>
        </>
      );
    }
    return (
      <>
        <h1>기록</h1>
        <div className="notice"><span>ⓘ</span><span>혈압·허리둘레·증상 같은 건강 기록은 건강정보 수집·이용에 동의해야 쓸 수 있어요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정 › 동의 관리로 가기</button>
      </>
    );
  }

  // 이번 주 가정혈압 평균: 잰 날 5일 이상, 그 주 첫 측정일은 빼고 같은 날 여러 번 잰 값도 모두 (설계서 8장 G9, logic/bpStats.ts)
  const wk = weeklyHomeBp(logs, weekKeys());

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <h1>기록</h1>
        {/* 지난 혈압·허리둘레·체중 기록 열람·정정·삭제 (REQ-LOG-005, SR-037) */}
        <button className="pill" onClick={() => nav("/records/history")}>기록 내역</button>
      </div>
      <div className="stat-grid">
        {bp ? (
          <Stat ico="♥" k={bp.date === t ? "혈압 (오늘)" : `혈압 (${shortLabel(bp.date)})`} v={`${bp.sbp}/${bp.dbp}`} u="mmHg" />
        ) : ck?.sbp != null ? (
          <Stat ico="♥" k="혈압 (검진)" v={ck.dbp != null ? `${ck.sbp}/${ck.dbp}` : String(ck.sbp)} u="mmHg" />
        ) : (
          <Stat ico="♥" k="혈압" v="기록 없음" u="" />
        )}
        {waist ? (
          <Stat ico="📏" k={`허리둘레 (${waist.date ? `${shortLabel(waist.date)} ` : ""}${waist.source === "checkup" ? "검진" : "실측"})`} v={String(waist.v)} u="cm" />
        ) : (
          <Stat ico="📏" k="허리둘레" v="기록 없음" u="" />
        )}
        {/* MRS는 한국어판 이용허락(TBD-032) 전이라 점수를 보여 주지 않는다 (REQ-LOG-007) */}
        <Stat ico="💬" k="갱년기 증상 (MRS)" v="준비 중" u="" />
        {ck?.ldl != null ? <Stat ico="⚗" k="LDL" v={String(ck.ldl)} u="mg/dL" /> : <Stat ico="⚗" k="LDL" v="기록 없음" u="" />}
      </div>
      <div className="notice">
        <span>ⓘ</span>
        <span>{wk.avg
          ? `이번 주 가정혈압 평균 ${wk.avg.sbp}/${wk.avg.dbp} mmHg`
          : `이번 주 혈압을 ${wk.need}일 더 재면 평균을 볼 수 있어요.`}</span>
      </div>
      <BpHoldCard />
      <button className="ghost" style={{ width: "100%", marginBottom: 12 }} onClick={() => nav("/checkup")}>🩺 검진 결과 넣기 (사진·PDF·직접)</button>
      {/* 입력은 눌러서 들어간 화면에서 한다 (혈압 · 허리둘레 · 체중 따로). 위 요약은 그대로 */}
      <div className="card entry-list">
        <EntryRow ico="♥" t="혈압 기록하기" to="/records/bp" />
        <EntryRow ico="📏" t="허리둘레 기록하기" to="/records/waist" />
        <EntryRow ico="⚖" t="체중 기록하기" to="/records/weight" d={weight ? `최근 ${weight.v}kg (${shortLabel(weight.date)})` : "기록 없음"} />
        {/* 복약·수면도 누르면 바로 저장되던 칸이라, 화면을 스치다 잘못 눌리지 않게 들어가서 바꾼다 */}
        <EntryRow ico="💊" t="콜레스테롤 약" to="/records/med" d={MED_LABEL[assessment.lipid_med] ?? "기록 없음"} />
        <EntryRow ico="🕒" t="수면·기상 시간" to="/records/sleep" d={sleepStatusText(logs.sleepLog, true)} />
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
      <div className="v" style={u ? undefined : { fontSize: "var(--fs-md)", color: "var(--muted)" }}>{v}<span className="u">{u}</span></div>
    </div>
  );
}

/** 기록 탭 항목 한 줄: 아이콘 · 이름 · (보조 설명) · › — 누르면 입력 화면 */
function EntryRow({ ico, t, d, to }: { ico: string; t: string; d?: string; to: string }) {
  const nav = useNavigate();
  return (
    <button type="button" className="entry-row" onClick={() => nav(to)} aria-label={`${t}${d ? `, ${d}` : ""}`}>
      <div className="ico">{ico}</div>
      <div className="et"><div className="t">{t}</div>{d && <div className="d">{d}</div>}</div>
      <span className="chev" aria-hidden="true">›</span>
    </button>
  );
}

const MED_LABEL: Record<string, string> = { YES: "먹어요", NO: "안 먹어요", UNKNOWN: "모름" };

/** 콜레스테롤 약: 고르고 "저장하기"를 눌러야 바뀐다 (예전엔 누르는 즉시 저장돼 잘못 눌리기 쉬웠다) */
function MedCard() {
  const { assessment, update, live, sv } = useApp();
  const med = useAsync();
  const [pick, setPick] = useState<YesNoUnknown>(assessment.lipid_med);
  const [saved, setSaved] = useState(false);
  const save = () => {
    if (live) { med.run(async () => { await sv.setMedication(pick); setSaved(true); }); return; } // 서버: PATCH /medication-status
    update("lipid_med", pick); setSaved(true);
  };
  return (
    <div className="card">
      {/* 현재 복용 여부만 IN-027(assessment.lipid_med)에 갱신한다. 이력·약 이름은 받지 않는다 (REQ-LOG-008) */}
      <p className="sub" style={{ margin: "0 0 8px" }}>지금: {MED_LABEL[assessment.lipid_med] ?? "기록 없음"}</p>
      <p style={{ margin: "0 0 6px", fontWeight: 700 }}>콜레스테롤 약을 지금 먹고 있나요?</p>
      <Segmented<YesNoUnknown>
        options={[{ value: "YES", label: "먹어요" }, { value: "NO", label: "안 먹어요" }, { value: "UNKNOWN", label: "모름" }]}
        value={pick}
        onChange={(v) => { setPick(v); setSaved(false); }}
      />
      <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>지금 먹는지만 남겨요. 약을 바꾸거나 끊는 건 의료진과 상의해요.</p>
      <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={pick === assessment.lipid_med || med.busy} onClick={save}>저장하기</button>
      <ApiNotice error={med.error} />
      {saved && pick === assessment.lipid_med && <div className="notice" style={{ marginTop: 10 }}><span>✓</span><span>저장했어요.</span></div>}
    </div>
  );
}

/** 기록 입력 화면 (기록 탭에서 항목을 눌러 들어온다): 혈압 · 허리둘레 · 체중 · 콜레스테롤 약 · 수면을 따로 넣는다 */
export function RecordEntry({ kind }: { kind: "bp" | "waist" | "weight" | "med" | "sleep" }) {
  const nav = useNavigate();
  const { assessment, logs } = useApp();
  const title = { bp: "혈압 기록", waist: "허리둘레 기록", weight: "체중 기록", med: "콜레스테롤 약", sleep: "수면·기상 시간" }[kind];
  return (
    <>
      <button type="button" className="ck-back" onClick={() => nav("/records")}>‹ 기록으로</button>
      <h1>{title}</h1>
      {kind === "bp" ? (<><BpHoldCard /><HomeBpCard /></>)
        : kind === "waist" ? <BodyCard field="waist" last={latestWaist(logs, assessment).now} />
        : kind === "weight" ? <BodyCard field="weight" last={latestOf(logs.weightLog)} />
        : kind === "med" ? <MedCard />
        : <SleepCard />}
    </>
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


/**
 * 혈압 기록 뒤 안전 제한 상태 (SR-035 세부, §3.5, 설계서 v0.3 4.3 제안 4).
 * 제한은 "방금" 잰 값으로만 정한다. 오늘·1~2일 전·3일 이상 전 값은 기록만 하고, 지금 다시 잰 값에 같은 절차를 적용한다
 * (§3.5 "재측정 권고 후 새 측정값에 동일 프로토콜"). 이미 걸린 제한은 그대로 둔다.
 * - "방금" 잰 극심한 구간(≥220, <80): 응급 제한
 * - "방금" 잰 매우 높은 혈압·저혈압: 일시 제한
 * - 사용자가 "다시 잰 값"이라고 고른 "방금" 값이 제한 없는 구간(일반 범위·높은 혈압·일반 고혈압)이면 일시 제한을 푼다.
 *   높은 혈압·일반 고혈압으로 바뀐 경우에도 푼다(설계서 v0.3 4.3 제안 4, #152 리뷰에서 확정).
 *   처음 잰 값은 정상이어도 풀지 않는다. 비응급 제한은 실제 재측정으로만 푼다 (#179 SR-035 "비응급 제한 해제", #185 리뷰).
 * - 응급 제한은 정상 수치만으로 풀지 않는다(의료진 재개 확인으로만).
 * - 호출하는 곳은 입력 검증을 통과한 값만 넘긴다(저장할 수 있을 때만 부른다).
 */
function nextHold(cur: BpHold | null | undefined, band: BpBandKind | null, timing: BpTiming, day: string, remeasure: boolean) {
  let hold = cur ?? null;
  let released = false;
  if (timing !== "NOW" || band == null) return { hold, released };
  const side = bpBandSide(band);
  if (bpBandExtreme(band)) {
    hold = { reason: "EMERGENCY", since: day };
  } else if (side) {
    if (hold?.reason !== "EMERGENCY") hold = { reason: side, since: day };
  } else if (band === "MIXED") {
    // 일반 동시 충족: 새로 제한하지도, 걸린 제한을 풀지도 않는다 (#179)
  } else if (remeasure && hold && hold.reason !== "EMERGENCY") {
    hold = null;
    released = true;
  }
  return { hold, released };
}

type BpResultState = {
  band: BpBandKind | null; timing: BpTiming; released: boolean; emergencyHold: boolean;
  /** 사용자가 "다시 잰 값"이라고 고른 "방금" 값인지 (#179 재측정 판단) */
  recheck: boolean;
  /** 저장 뒤에도 비응급 제한이 남아 있는지 */
  held: boolean;
  /** 다시 잰 값이 매우 높은 혈압·저혈압일 때 증상 답. 답하지 않고 저장하면 null */
  symptom: "YES" | "NO" | null;
};

// 가정혈압 입력: ① 언제 쟀나요 → ② 수치 → ③ (필요할 때만) 처음/다시 잰 값·증상 → ④ 결과. 한 화면에 다 펼치지 않고 단계로 넘긴다.
// 측정 시점(§3.5, SR-035 세부, IN-064)은 사용자가 고르는 4칸 대신 아래처럼 정한다. 판정 로직은 4가지 그대로다.
// - "지금 쟀어요"를 고르면 '방금'. ('방금'의 분 단위 한계는 두지 않고 사용자 선택을 따른다, §3.5)
// - "날짜·시간 입력"이면 입력한 날짜로 오늘 / 1~2일 전 / 3일 이상 전을 앱이 고른다. 시각은 그래프·기록에 실제 측정 일시로 남는다.
// - 오타 확인(NFR-103)과 응급 안내(SR-035)는 서로 독립이다. 증상 답과 관계없이 기록은 저장할 수 있다.
// - '방금' 잰 극심한 값(수축기 ≥220, <80)은 증상을 묻지 않고 바로 119를 먼저 보여 준다(오타 확인보다 먼저).
// - '방금' 잰 매우 높은 혈압·저혈압은 저장을 기다리지 않고 값을 넣는 즉시 일시 제한을 건다(#158 리뷰 1).
// - 다시 잰 값은 사용자가 직접 고른다(#179 재측정 판단). 같은 날 이상 기록이나 입력 시간으로 추측하지 않는다.
//   다시 잰 값은 바뀐 구간의 "다시 잰 뒤" 대응을 적용하고 또 재라고 하지 않는다(#152, #158 리뷰 2).
// - 다시 재도 고·저혈압 동시 충족이면 저장하지 않고 진료를 권한다(NFR-103). 안전 안내·제한은 저장과 관계없이 적용한다.
// - 증상은 다시 잰 값이 매우 높은 혈압·저혈압일 때만 묻는다. 하나라도 있으면 119. 답하지 않고 저장하면 "없어요"와 다르게 안내한다.
const nowHM = () => new Date().toTimeString().slice(0, 5);
/** 직접 넣은 날짜 → 판정용 측정 시점 (오늘 / 1~2일 전 / 3일 이상 전) */
function timingOfDate(day: string, today: string): BpTiming {
  if (day === today) return "TODAY";
  if (day === addDays(today, -1) || day === addDays(today, -2)) return "DAYS_1_2";
  return "DAYS_3_PLUS";
}

function HomeBpCard() {
  const nav = useNavigate();
  const { logs, setLogs, live, sv } = useApp();
  const req = useAsync();
  const [saved, setSaved] = useState<BpLogSaved | null>(null);
  const [rejectAlert, setRejectAlert] = useState<SafetyAlertLike | null>(null); // 400 본문의 safety_alert
  const t = todayKey();
  const [params] = useSearchParams();
  const viaRemeasure = params.get("remeasure") === "1";
  // 혈압 쉼 카드의 "혈압 다시 재서 기록하기"로 오면 '지금'·다시 잰 값으로 수치 단계부터
  const [step, setStep] = useState<"when" | "values" | "detail" | "done">(viaRemeasure ? "values" : "when");
  const [when, setWhen] = useState<"NOW" | "PICK" | null>(viaRemeasure ? "NOW" : null);
  const [pickDate, setPickDate] = useState(t);
  const [pickTime, setPickTime] = useState(nowHM);
  const [sbp, setSbp] = useState("");
  const [dbp, setDbp] = useState("");
  const [typoOk, setTypoOk] = useState(false);
  const [q1, setQ1] = useState<"YES" | "NO" | null>(null); // 고혈압 관련 증상
  const [q2, setQ2] = useState<"YES" | "NO" | null>(null); // 저혈압 관련 증상
  const [kind, setKind] = useState<"FIRST" | "RE">(viaRemeasure ? "RE" : "FIRST");
  // 앱이 다시 재라고 안내한 뒤 들어온 경우 (혈압 쉼 카드의 링크, 저장 뒤 "다시 잰 값 넣기")
  const [remeasureMode, setRemeasureMode] = useState(viaRemeasure);
  const [result, setResult] = useState<BpResultState | null>(null);

  // ① 측정 시점
  const pickOk = /^\d{4}-\d{2}-\d{2}$/.test(pickDate) && /^\d{2}:\d{2}$/.test(pickTime)
    && pickDate >= addDays(t, -365) && pickDate <= t && !(pickDate === t && pickTime > nowHM());
  const timing: BpTiming | null = when === "NOW" ? "NOW" : when === "PICK" && pickOk ? timingOfDate(pickDate, t) : null;
  const day = when === "PICK" ? pickDate : t;

  // ② 수치
  const sr = rangeCheck(sbp, [70, 250], [50, 300], false);
  const dr = rangeCheck(dbp, [30, 170], [20, 200], false);
  const s = Number(sbp), d = Number(dbp);
  const bothNumbers = (sr === "OK" || sr === "CONFIRM") && (dr === "OK" || dr === "CONFIRM");
  const swapped = bothNumbers && s <= d;
  const needTypo = !swapped && (sr === "CONFIRM" || dr === "CONFIRM");
  const lowPulse = bothNumbers && !swapped && s - d < 10;
  const canSave0 = bothNumbers && !swapped && (!needTypo || typoOk) && timing != null;

  // 응급 판단에는 입력 범위 밖 수치도 쓴다 (검증 통과가 응급 안내의 선행 조건이 아님, §3.5)
  const rawS = /^\d+$/.test(sbp) ? s : null, rawD = /^\d+$/.test(dbp) ? d : null;
  const bothRaw = rawS != null && rawD != null;
  // 수축기가 이완기보다 클 때만 안전 판단에 쓴다. 한 칸을 고치는 중(예: 145를 치다 "14")에 119가 잘못 뜨지 않게 한다.
  const band = bothRaw && rawS! > rawD! ? bpBand(rawS, rawD) : null;
  const extremeNow = bpBandExtreme(band) && timing === "NOW";
  // "어떤 측정인가요?"는 다시 재는 게 의미 있을 때만 묻는다 (#275 후속 ③)
  const releasableHold = !!logs.bpHold && logs.bpHold.reason !== "EMERGENCY";
  const askKind = timing === "NOW" && band != null && !bpBandExtreme(band) && (band !== "NORMAL" || releasableHold || remeasureMode);
  const recheck = askKind && kind === "RE";
  const mixedStill = recheck && bothNumbers && bpMixed(s, d);
  // 수축기 ≥220 동시 충족(이완기 <60)은 처음 잰 값부터 고혈압 증상을 먼저 묻는다 (#179, 바로 119 아님)
  const mixedSevere = timing === "NOW" && band === "MIXED_EXTREME_HIGH";
  const askHigh = (recheck && band === "VERY_HIGH") || mixedSevere;
  const askLow = recheck && band === "LOW";
  const symptomYes = (askHigh && q1 === "YES") || (askLow && q2 === "YES");
  const emergency = extremeNow || symptomYes;
  const restrictNow = timing === "NOW" && bothNumbers && !swapped && !bpBandExtreme(band) ? bpBandSide(band) : null;
  const canSave = canSave0 && !mixedStill;
  // ③ 단계가 필요한지: 처음/다시 잰 값을 묻거나, 220 이상 동시 충족이라 증상을 먼저 물을 때
  const needDetail = askKind || mixedSevere;

  useEffect(() => { if (!askHigh) setQ1(null); }, [askHigh]);
  useEffect(() => { if (!askLow) setQ2(null); }, [askLow]);

  // 응급 의심 증상에 "있어요"라고 답하면 관련 챌린지·독려를 멈춘다 (SR-035). 저장 여부와 관계없고, 답을 바꿔도 풀지 않는다.
  useEffect(() => {
    if (!symptomYes) return;
    if (live) { void sv.reportEmergency("BP_LOG"); return; }
    if (logs.bpHold?.reason !== "EMERGENCY") setLogs((l) => ({ ...l, bpHold: { reason: "EMERGENCY", since: todayKey() } }));
  }, [symptomYes]); // eslint-disable-line react-hooks/exhaustive-deps
  // 수치로 거는 제한: 극심한 값은 응급 제한, 매우 높은 혈압·저혈압은 일시 제한. 저장과 관계없이 값을 넣는 즉시 건다 (SR-035 "최초 측정부터").
  // 이 카드가 건 제한은 기억해 두고, 저장 전에 값이 바뀌어 더 이상 그 구간이 아니면 걸기 전 상태(base)로 되돌린다 (#158 리뷰).
  const auto = useRef<{ hold: BpHold; base: BpHold | null } | null>(null);
  const autoWant: BpHold["reason"] | null = extremeNow ? "EMERGENCY" : restrictNow;
  useEffect(() => { if (kind === "RE") auto.current = null; }, [kind]);
  useEffect(() => {
    const cur = logs.bpHold ?? null;
    if (auto.current && cur !== auto.current.hold) auto.current = null;
    const mine = auto.current;
    let next: BpHold | null | undefined;
    if (autoWant) {
      if (mine) { if (mine.hold.reason !== autoWant) next = { reason: autoWant, since: todayKey() }; }
      else if (!cur || (autoWant === "EMERGENCY" && cur.reason !== "EMERGENCY")) next = { reason: autoWant, since: todayKey() };
    } else if (mine) next = mine.base;
    if (next === undefined) return;
    auto.current = autoWant && next ? { hold: next, base: mine ? mine.base : cur } : null;
    setLogs((l) => ({ ...l, bpHold: next }));
  }, [autoWant, kind, logs.bpHold, s, d]); // eslint-disable-line react-hooks/exhaustive-deps

  const changed = () => { setResult(null); setSaved(null); setTypoOk(false); setRejectAlert(null); };
  const clearValues = () => { setSbp(""); setDbp(""); setQ1(null); setQ2(null); changed(); };
  // 저장 뒤 "다시 잰 값 넣기": '지금'·다시 잰 값으로 수치 단계부터
  const startRemeasure = () => { clearValues(); setWhen("NOW"); setKind("RE"); setRemeasureMode(true); setStep("values"); };
  // "새로 기록하기": 처음부터
  const startNew = () => { clearValues(); setWhen(null); setPickDate(t); setPickTime(nowHM()); setKind("FIRST"); setRemeasureMode(false); setStep("when"); };

  const save = (confirm = typoOk) => {
    if (!timing) return;
    auto.current = null;
    const wasRecheck = recheck;
    setKind("FIRST");
    setRemeasureMode(false);
    const at = when === "PICK" ? pickTime : nowHM();
    if (live) {
      // POST /blood-pressure-logs. 측정 일시는 실제 시각(지금이면 지금, 직접 넣었으면 그 날짜·시각). 증상 답은 판정에만 쓴다.
      setResult(null);
      setSaved(null);
      setRejectAlert(null);
      const [y, m, dd] = day.split("-").map(Number);
      const [hh, mm] = at.split(":").map(Number);
      const iso = when === "PICK" ? new Date(y, m - 1, dd, hh, mm, 0).toISOString() : new Date().toISOString();
      req.run(async () => {
        const r = await sv.addBp({
          measured_at: iso,
          pressure_systolic: s,
          pressure_diastolic: d,
          measure_timing: TIMING_TO_DTO[timing],
          is_remeasure: wasRecheck, // 사용자가 고른 재측정 여부 (ERD 정합 7, #179)
          confirm_extreme_value: confirm,
          has_emergency_symptom: symptomYes,
          high_bp_symptom: !askHigh || q1 == null ? null : q1 === "YES",
          high_bp_symptom_acute: null,
          low_bp_symptom: !askLow || q2 == null ? null : q2 === "YES",
          low_bp_symptom_acute: null,
        }).catch((e: unknown) => {
          if (e instanceof ApiError && e.safetyAlert) setRejectAlert(e.safetyAlert);
          throw e;
        });
        setSaved(r);
        setStep("done");
      });
      return;
    }
    const b = bpBand(s, d);
    const cur = symptomYes ? { reason: "EMERGENCY" as const, since: t } : logs.bpHold;
    const { released, hold } = nextHold(cur, b, timing, day, wasRecheck);
    setLogs((l: PracticeLogs) => ({
      ...l,
      homeBp: { ...(l.homeBp ?? {}), [day]: { sbp: s, dbp: d, at } },
      homeBpAll: { ...(l.homeBpAll ?? {}), [day]: [...(l.homeBpAll?.[day] ?? (l.homeBp?.[day] ? [l.homeBp[day]] : [])), { sbp: s, dbp: d, at, remeasure: wasRecheck }] },
      bpTiming: { ...(l.bpTiming ?? {}), [day]: timing },
      bpHold: hold,
    }));
    setResult({ band: b, timing, released, emergencyHold: hold?.reason === "EMERGENCY", recheck: wasRecheck, held: !!hold && hold.reason !== "EMERGENCY", symptom: askHigh ? q1 : askLow ? q2 : null });
    setStep("done");
  };

  const yn = (v: "YES" | "NO" | null, set: (v: "YES" | "NO") => void, labels = ["있어요", "없어요"]) => (
    <Segmented<"YES" | "NO" | ""> options={[{ value: "YES", label: labels[0] }, { value: "NO", label: labels[1] }]} value={v ?? ""} onChange={(x) => { if (x) set(x); }} />
  );
  const back = (to: "when" | "values") => <button type="button" className="ck-back" onClick={() => setStep(to)}>‹ 이전</button>;
  const whenText = when === "NOW" ? "지금 잰 혈압" : `${shortLabel(pickDate)} ${pickTime}에 잰 혈압`;
  const stepNo = (n: number, title: string) => <p style={{ margin: "0 0 8px", fontWeight: 700 }}><span className="sub" style={{ fontWeight: 400 }}>{n}/3 · </span>{title}</p>;

  const emergencyNotice = emergency && (
    <div className="notice warn" style={{ marginBottom: 10 }}>
      <span>⚠</span>
      <span>
        <b>응급상황이 의심돼요. 즉시 119에 연락하세요.</b>{" "}
        {extremeNow ? "119에 먼저 연락하고, 기다리는 동안 다시 재 봐도 돼요." : "다시 재거나 기다리지 않아도 돼요."} 몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요.
        <button className="ghost danger" style={{ width: "100%", marginTop: 8 }} onClick={() => nav("/emergency")}>119 안내 보기</button>
      </span>
    </div>
  );
  const serverNotices = (<>
    <SafetyAlertNotice alert={rejectAlert} onEmergency={() => nav("/emergency")} />
    <ApiNotice error={req.error} onConfirm={() => save(true)} />
  </>);

  // ① 언제 쟀나요
  if (step === "when") {
    return (
      <div className="card">
        {stepNo(1, "언제 잰 혈압인가요?")}
        <div className="choices" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
          <button type="button" className={`choice ${when === "NOW" ? "on" : ""}`} onClick={() => setWhen("NOW")}>지금 쟀어요</button>
          <button type="button" className={`choice ${when === "PICK" ? "on" : ""}`} onClick={() => setWhen("PICK")}>날짜·시간 입력</button>
        </div>
        {when === "PICK" && (<>
          <div className="grid2" style={{ marginTop: 10 }}>
            <label className="field">날짜<input type="date" value={pickDate} min={addDays(t, -365)} max={t} onChange={(e) => setPickDate(e.target.value)} /></label>
            <label className="field">시간<input type="time" value={pickTime} onChange={(e) => setPickTime(e.target.value)} /></label>
          </div>
          {!pickOk && <div className="notice warn"><span>!</span><span>최근 1년 안, 지금보다 앞선 날짜·시간으로 넣어 주세요.</span></div>}
        </>)}
        <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={timing == null} onClick={() => setStep("values")}>다음</button>
      </div>
    );
  }

  // ④ 결과
  if (step === "done") {
    return (
      <div className="card">
        <p className="sub" style={{ margin: "0 0 4px" }}>{whenText}</p>
        <p style={{ margin: "0 0 4px", fontWeight: 700 }}>{s}/{d} mmHg</p>
        {result && <BpResult r={result} onRemeasure={startRemeasure} />}
        {saved && <LiveBpResult r={saved} onEmergency={() => nav("/emergency")} />}
        {saved && timing === "NOW" && saved.safety_alert?.alert_type === "REMEASURE" && (
          <button className="ghost" style={{ width: "100%", marginTop: 8 }} onClick={startRemeasure}>다시 잰 값 넣기</button>
        )}
        <div className="grid2" style={{ marginTop: 12 }}>
          <button className="ghost" onClick={startNew}>새로 기록하기</button>
          <button className="ghost" onClick={() => nav("/records")}>기록으로</button>
        </div>
      </div>
    );
  }

  // ② 수치
  if (step === "values") {
    return (
      <div className="card">
        {emergencyNotice}
        {!remeasureMode && back("when")}
        {stepNo(2, remeasureMode ? "1~2분 쉬고 다시 잰 혈압을 넣어 주세요" : "혈압을 넣어 주세요")}
        <p className="sub" style={{ margin: "0 0 8px" }}>{whenText}</p>
        <div className="grid2">
          <label className="field">수축기압<input inputMode="numeric" value={sbp} onChange={(e) => { setSbp(e.target.value.replace(/\D/g, "")); changed(); }} placeholder="예: 128" /></label>
          <label className="field">이완기압<input inputMode="numeric" value={dbp} onChange={(e) => { setDbp(e.target.value.replace(/\D/g, "")); changed(); }} placeholder="예: 82" /></label>
        </div>
        {(sr === "INVALID" || dr === "INVALID") && <div className="notice warn"><span>!</span><span>0보다 큰 숫자(mmHg)로 넣어 주세요.</span></div>}
        {(sr === "REJECT" || dr === "REJECT") && (
          <div className="notice warn"><span>!</span><span>입력할 수 있는 범위를 벗어났어요 (수축기 50~300, 이완기 20~200). 숫자를 다시 확인해 주세요.</span></div>
        )}
        {swapped && <div className="notice warn"><span>!</span><span>수축기압이 이완기압보다 커야 해요. 칸이 바뀌었을 수 있어요.</span></div>}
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
        {lowPulse && <div className="notice"><span>ⓘ</span><span>수축기압과 이완기압 차이가 10 미만이에요. 한 번 더 확인해 주세요. 맞으면 그대로 저장할 수 있어요.</span></div>}
        {/* 지난 값은 기준 밖일 때만 지금 다시 재 보도록 (정상이면 안내 없음) */}
        {(timing === "TODAY" || timing === "DAYS_1_2") && band != null && band !== "NORMAL" && <p className="sub" style={{ margin: "6px 0 0" }}>기록은 남기고, 지금 상태는 다시 재서 '지금 쟀어요'로 넣어 주세요.</p>}
        {timing === "DAYS_3_PLUS" && band != null && band !== "NORMAL" && <p className="sub" style={{ margin: "6px 0 0" }}>지난 수치로는 지금 상태를 판단하지 않아요. 기록은 남기고, 지금 혈압을 다시 재 보세요. 걱정되면 의료진과 상담해 보세요.</p>}
        {needDetail
          ? <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={!canSave0} onClick={() => setStep("detail")}>다음</button>
          : <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={!canSave || req.busy} onClick={() => save()}>저장하기</button>}
        {!needDetail && serverNotices}
      </div>
    );
  }

  // ③ 처음/다시 잰 값 · 증상 (필요할 때만)
  return (
    <div className="card">
      {emergencyNotice}
      {back("values")}
      {stepNo(3, askKind ? "어떤 측정인가요?" : "지금 이런 증상이 있나요?")}
      <p className="sub" style={{ margin: "0 0 8px" }}>{whenText} · {s}/{d} mmHg</p>
      {askKind && (<>
        <Segmented<"FIRST" | "RE"> options={[{ value: "FIRST", label: "처음 잰 값" }, { value: "RE", label: "1~2분 쉬고 다시 잰 값" }]} value={kind} onChange={(v) => { setKind(v); setResult(null); }} />
        {kind === "RE" && <p className="sub" style={{ margin: "6px 0 0" }}>안내를 받고 다시 잰 값이에요. 처음 값과 같아도, 처음 값을 저장하지 않았어도 괜찮아요.</p>}
      </>)}
      {askHigh && (<>
        <p style={{ margin: "12px 0 4px", fontWeight: 700 }}>{mixedSevere && !recheck ? "수축기 혈압이 220 이상이에요" : "다시 잰 혈압이 매우 높아요"}. 지금 이런 증상이 있나요?</p>
        <SymptomChips items={HIGH_BP_SYMPTOMS} label="고혈압 관련 증상" />
        {yn(q1, setQ1)}
      </>)}
      {askLow && (<>
        <p style={{ margin: "12px 0 4px", fontWeight: 700 }}>다시 잰 혈압이 낮아요. 지금 이런 증상이 있나요?</p>
        <SymptomChips items={LOW_BP_SYMPTOMS} label="저혈압 관련 증상" />
        {yn(q2, setQ2)}
      </>)}
      {mixedStill && (<>
        <div className="notice warn" style={{ marginTop: 10 }}>
          <span>!</span>
          <span>다시 재도 수축기압과 이완기압이 높은 쪽과 낮은 쪽 기준에 함께 걸려서 이 값은 저장하지 않아요. 혈압계와 재는 자세를 확인해 보시고, 의료진 상담이나 진료를 받아 보세요.</span>
        </div>
        {/* 저장과 관계없이 그 값의 안전 안내는 그대로 보여 준다 (NFR-103 "입력·저장 제한과 안전 대응은 독립") */}
        {canSave0 && <BpResult r={{ band, timing: "NOW", released: false, emergencyHold: logs.bpHold?.reason === "EMERGENCY", recheck: true, held: !!logs.bpHold && logs.bpHold.reason !== "EMERGENCY", symptom: askHigh ? q1 : null }} />}
      </>)}
      <button className="primary" style={{ width: "100%", marginTop: 12 }} disabled={!canSave || req.busy} onClick={() => save()}>저장하기</button>
      {(askHigh || askLow) && !mixedStill && <p className="sub" style={{ margin: "6px 0 0" }}>증상 답과 관계없이 혈압은 기록할 수 있어요.</p>}
      {serverNotices}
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
          {r.warnings.includes("LOW_PULSE_PRESSURE") && " 수축기압과 이완기압 차이가 10 미만이에요."}
          {r.hold_released && " 다시 잰 혈압이 기준 안이라 몸을 움직이는 챌린지를 다시 할 수 있어요."}
          {r.safety_hold.held && !a && " 혈압 안전 제한은 아직 유지 중이에요."}
        </span>
      </div>
    </>
  );
}

/** 저장 뒤 안내 (SR-035 세부 구간표). 응급 제한 중이면 그 안내가 먼저다. */
function BpResult({ r, onRemeasure }: { r: BpResultState; onRemeasure?: () => void }) {
  const outOfRange = r.band != null && r.band !== "NORMAL";
  const released = r.released ? " 다시 잰 혈압이 매우 높거나 낮지 않아서 몸을 움직이는 챌린지를 다시 할 수 있어요." : "";
  if (r.timing === "DAYS_3_PLUS") {
    if (!outOfRange) return <div className="notice" style={{ marginTop: 10 }}><span>✓</span><span>기록했어요.</span></div>;
    return (
      <div className="notice" style={{ marginTop: 10 }}>
        <span>✓</span>
        <span>기록했어요. 지난 수치로는 지금 상태를 판단하지 않아요. 지금 다시 재 보고, 걱정되면 진료 상담을 받아 보세요.</span>
      </div>
    );
  }
  // 오늘·1~2일 전 값은 기록만 하고 제한하지 않는다. 기준 밖이면 지금 다시 잰 값으로 안내한다 (§3.5). 정상이면 "기록했어요."만
  if (r.timing !== "NOW") {
    if (!outOfRange) return <div className="notice" style={{ marginTop: 10 }}><span>✓</span><span>기록했어요.</span></div>;
    return (
      <div className={`notice ${outOfRange ? "warn" : ""}`} style={{ marginTop: 10 }}>
        <span>{outOfRange ? "⚠" : "✓"}</span>
        <span>
          기록했어요. 지금 다시 재서 '지금 쟀어요'로 넣어 주세요.
          {outOfRange && " 지금 잰 값을 보고 안내해 드릴게요."}
        </span>
      </div>
    );
  }
  // 재측정 타이머(#150)는 "1~2분 쉬고 다시 재 보세요" 안내에만 붙이고, 119 안내에는 붙이지 않는다.
  // 다시 재라고 할 때는 "다시 잰 값 넣기" 버튼도 붙인다 (재측정은 사용자가 명시적으로 고른다, #179)
  const again = onRemeasure && <button className="ghost" style={{ width: "100%", marginTop: 8 }} onClick={onRemeasure}>다시 잰 값 넣기</button>;
  const warn = (text: string, timer = false) => (<>
    <div className="notice warn" style={{ marginTop: 10 }}><span>⚠</span><span>{text}</span></div>
    {timer && <RemeasureTimer />}
    {timer && again}
  </>);
  // 처음 잰 값은 정상이어도 일시 제한을 풀지 않는다. 다시 잰 값으로 넣으면 다시 확인한다 (#179 비응급 제한 해제)
  const stillHeld = r.held && !r.recheck ? " 몸을 움직이는 챌린지는 아직 쉬고 있어요. 1~2분 쉬고 다시 재서 '다시 잰 값'으로 넣으면 다시 확인해요." : "";
  if (r.emergencyHold) {
    return warn("기록했어요. 응급 의심으로 몸을 움직이는 챌린지와 실천 독려를 멈췄어요. 의료진에게 다시 해도 된다고 안내받은 뒤 다시 시작해요.");
  }
  // 다시 잰 값이 매우 높은 혈압·저혈압: 증상 "없어요"와 답하지 않음을 나눠 안내한다 (#158 리뷰 3). 제한은 그대로다.
  const stillOut = (what: string) => r.symptom === "NO"
    ? warn(`다시 재도 혈압이 ${what}. 오늘 의료진 상담이나 진료를 받아 보세요. 몸을 움직이는 챌린지는 계속 쉬어요.`)
    : warn(`다시 재도 혈압이 ${what}. 위 증상이 하나라도 있으면 바로 119에 연락하세요. 없으면 오늘 의료진 상담이나 진료를 받아 보세요. 몸을 움직이는 챌린지는 계속 쉬어요.`);
  // 수축기 ≥220 동시 충족: 증상을 먼저 물었다. 증상이 없으면 다시 재기, 다시 재도 같으면 오늘 바로 의료진 평가 (#179)
  // 증상에 답하지 않으면 "없음"으로 보지 않는다: 제한 유지, 증상이 있거나 생기면 바로 119, 되도록 빨리 의료진 평가 (#179, #185 리뷰 4)
  if (r.band === "MIXED_EXTREME_HIGH") {
    if (r.symptom == null) {
      return warn(`${r.recheck ? "다시 재도 " : ""}수축기 혈압이 220 이상이에요. 증상에 답하지 않으셔서 증상이 없다고 보지 않아요. 위 증상이 지금 있거나 생기면 바로 119에 연락하고, 되도록 빨리 의료진 평가를 받아 보세요. 몸을 움직이는 챌린지는 계속 쉬어요.`);
    }
    return r.recheck
      ? warn("다시 재도 수축기 혈압이 220 이상이에요. 오늘 바로 의료진 평가를 받아 보세요. 위 증상이 생기면 바로 119에 연락하세요. 몸을 움직이는 챌린지는 계속 쉬어요.")
      : warn("수축기 혈압이 220 이상이에요. 1~2분 쉬고 다시 재 보세요. 위 증상이 생기면 바로 119에 연락하세요. 다시 잴 때까지 몸을 움직이는 챌린지는 쉬어요.", true);
  }
  // 일반 동시 충족: 입력값 확인·다시 재기, 다시 재도 같으면 진료 권고. 이 값으로 챌린지를 새로 멈추지 않는다 (#179)
  // 이미 쉬는 중이면 "새로 멈추지 않는다"만 보이지 않게 "계속 쉰다"를 붙인다 (#185 도엽님 리뷰)
  if (r.band === "MIXED") {
    const hold = r.held ? " 앞서 멈춘 몸을 움직이는 챌린지는 계속 쉬어요." : " 이 값으로 챌린지를 새로 멈추지는 않아요.";
    return r.recheck
      ? warn("다시 재도 수축기압과 이완기압이 높은 쪽과 낮은 쪽 기준에 함께 걸려요. 의료진 상담이나 진료를 받아 보세요." + hold)
      : warn("수축기압과 이완기압이 높은 쪽과 낮은 쪽 기준에 함께 걸려요. 숫자를 잘못 넣지 않았는지 확인하고, 1~2분 쉬고 다시 재 보세요." + hold, true);
  }
  if (r.band === "VERY_HIGH") {
    return r.recheck ? stillOut("매우 높아요")
      : warn("혈압이 매우 높아요. 1~2분 쉬고 다시 재 보세요. 다시 잴 때까지 몸을 움직이는 챌린지는 쉬어요.", true);
  }
  if (r.band === "LOW") {
    return r.recheck ? stillOut("낮아요")
      : warn("혈압이 낮아요. 1~2분 쉬고 다시 재 보세요. 다시 잴 때까지 몸을 움직이는 챌린지는 쉬어요.", true);
  }
  // 높은 혈압·일반 고혈압: 다시 잰 값이면 또 재라고 하지 않고 그 구간의 "다시 잰 뒤" 안내만 (#152, #158 리뷰 2)
  if (r.band === "HIGH") {
    return r.recheck
      ? warn("다시 잰 혈압이 높아요. 가까운 시일 안에 진료를 받아 보시고, 무리한 활동은 피하세요." + released)
      : warn("혈압이 높게 나왔어요. 1~2분 쉬고 다시 재 보세요. 다시 재도 높으면 가까운 시일 안에 진료를 받아 보시고, 무리한 활동은 피하세요." + stillHeld, true);
  }
  if (r.band === "ELEVATED") {
    return r.recheck
      ? warn("다시 잰 혈압이 조금 높아요. 무리한 활동은 피하세요." + released)
      : warn("혈압이 조금 높게 나왔어요. 1~2분 쉬고 다시 재 보세요. 다시 재도 같으면 무리한 활동은 피하세요." + stillHeld, true);
  }
  return (<>
    <div className="notice" style={{ marginTop: 10 }}>
      <span>✓</span>
      <span>
        혈압을 기록했어요.
        {r.released && " 다시 잰 혈압이 일반 범위라 몸을 움직이는 챌린지를 다시 할 수 있어요. 증상이 이어지면 쉬고 진료를 받아 보세요."}
        {stillHeld}
      </span>
    </div>
    {stillHeld && again}
  </>);
}

// 허리둘레(실측)·체중 일상 기록 (REQ-LOG-002, IN-063, §3.6).
// 키(IN-041)가 있으면 BMI 13 미만·50 초과, 허리둘레가 키의 80% 초과일 때 재확인한다. 키가 없으면 교차검증은 생략한다.
/** 허리둘레 또는 체중 하나만 넣는 카드. 서버는 POST /health-logs 한 건에 다른 칸은 비워서 보낸다 */
function BodyCard({ field, last }: { field: "waist" | "weight"; last: { date?: string | null; v: number; source?: string } | null }) {
  const { setLogs, assessment, live, sv } = useApp();
  const req = useAsync();
  const t = todayKey();
  const isWaist = field === "waist";
  const [day, setDay] = useState(t);
  const [val, setVal] = useState("");
  const [typoOk, setTypoOk] = useState(false);
  const [saved, setSaved] = useState(false);

  const rr = isWaist ? rangeCheck(val, [55, 130], [40, 200], true) : rangeCheck(val, [35, 150], [20, 300], true);
  const bad = rr === "INVALID" || rr === "REJECT";
  const h = assessment.height_cm ?? null;
  const n = Number(val);
  const bmi = !isWaist && h && rr !== "EMPTY" && !bad ? n / (h / 100) ** 2 : null;
  const crossOdd = isWaist ? h != null && rr !== "EMPTY" && !bad && n > h * 0.8 : bmi != null && (bmi < 13 || bmi > 50);
  const needTypo = !bad && (rr === "CONFIRM" || crossOdd);
  const dateOk = day >= addDays(t, -365) && day <= t;
  const canSave = rr !== "EMPTY" && !bad && (!needTypo || typoOk) && dateOk;

  const save = (confirm = typoOk) => {
    if (live) {
      // POST /health-logs (실측 허리둘레 또는 체중). 오타 재확인·키 교차검증은 서버 CONFIRM_REQUIRED로도 온다.
      req.run(async () => {
        try {
          await sv.addHealthLog({ log_date: day, waist_size: isWaist ? n : null, weight: isWaist ? null : n, confirm_extreme_value: confirm });
        } catch (e) {
          if (e instanceof ApiError && e.needsConfirm) setTypoOk(false);
          throw e;
        }
        setSaved(true); setVal(""); setTypoOk(false);
      });
      return;
    }
    setLogs((l) => (isWaist ? { ...l, waistLog: { ...(l.waistLog ?? {}), [day]: n } } : { ...l, weightLog: { ...(l.weightLog ?? {}), [day]: n } }));
    setSaved(true); setVal(""); setTypoOk(false);
  };
  const unit = isWaist ? "cm" : "kg";
  const lastText = last ? `${last.v}${unit}${last.date ? ` (${shortLabel(last.date)}${last.source === "checkup" ? " 검진" : ""})` : last.source === "checkup" ? " (검진)" : ""}` : "기록 없음";

  return (
    <div className="card">
      <p className="sub" style={{ margin: "0 0 8px" }}>
        최근 {isWaist ? "허리둘레" : "체중"}: {lastText}
        {isWaist && <><br />줄자로 잰 값만 넣어 주세요. 숨을 편히 내쉰 뒤 배꼽 높이에서 재요.</>}
      </p>
      <label className="field">{isWaist ? "허리둘레 (cm)" : "체중 (kg)"}
        <input inputMode="decimal" value={val} placeholder={isWaist ? "예: 82.5" : "예: 58.2"}
          onChange={(e) => { setVal(e.target.value.replace(/[^\d.]/g, "")); setSaved(false); setTypoOk(false); }} />
      </label>
      <label className="field">잰 날 (최근 1년)<input type="date" value={day} min={addDays(t, -365)} max={t} onChange={(e) => { setDay(e.target.value); setSaved(false); }} /></label>
      {bad && <div className="notice warn"><span>!</span><span>입력할 수 있는 범위를 벗어났어요 ({isWaist ? "40~200cm" : "20~300kg"}, 소수 첫째 자리까지).</span></div>}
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
