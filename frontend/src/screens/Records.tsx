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
import { TIMING_TO_DTO, measuredAt } from "../api/healthLogs";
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
      {/* 입력은 눌러서 들어간 화면에서 한다 (혈압 · 허리둘레 · 체중 따로). 위 요약은 그대로 */}
      <div className="card entry-list">
        <EntryRow ico="♥" t="혈압 기록하기" to="/records/bp" />
        <EntryRow ico="📏" t="허리둘레 기록하기" to="/records/waist" />
        <EntryRow ico="⚖" t="체중 기록하기" to="/records/weight" d={weight ? `최근 ${weight.v}kg (${shortLabel(weight.date)})` : "기록 없음"} />
        {/* 복약·수면도 누르면 바로 저장되던 칸이라, 화면을 스치다 잘못 눌리지 않게 들어가서 바꾼다 */}
        <EntryRow ico="💊" t="콜레스테롤 약" to="/records/med" d={MED_LABEL[assessment.lipid_med] ?? "기록 없음"} />
        <EntryRow ico="🕒" t="수면·기상 시간" to="/records/sleep" d={sleepStatusText(logs.sleepLog, true)} />
      </div>
      <button className="ghost" style={{ width: "100%", marginBottom: 12 }} onClick={() => nav("/checkup")}>🩺 검진 결과 넣기 (사진·PDF·직접)</button>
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

/** 기록 탭 항목 한 줄: 아이콘 · 이름 · 마지막 값 · › (누르면 입력 화면). to가 없으면 누를 수 없는 줄 */
function EntryRow({ ico, t, d, v, u = "", when = "", to }: { ico: string; t: string; d?: string; v?: string | null; u?: string; when?: string; to?: string }) {
  const nav = useNavigate();
  const body = (
    <>
      <div className="ico">{ico}</div>
      <div className="et"><div className="t">{t}</div>{d && <div className="d">{d}</div>}</div>
      {v !== undefined && <div className="ev">
        {v == null ? <span className="none">기록 없음</span> : !u ? <span className="none">{v}</span> : <><b>{v}</b><span className="u">{u}</span></>}
        {when && <div className="w">{when}</div>}
      </div>}
      {to && <span className="chev" aria-hidden="true">›</span>}
    </>
  );
  return to
    ? <button type="button" className="entry-row" onClick={() => nav(to)} aria-label={v === undefined ? `${t}${d ? `, ${d}` : ""}` : `${t} ${v ?? "기록 없음"}${v != null && u ? ` ${u}` : ""}${when ? ` ${when}` : ""}, 기록하러 가기`}>{body}</button>
    : <div className="entry-row">{body}</div>;
}

/** 기록 입력 화면 (기록 탭에서 항목을 눌러 들어온다): 혈압 · 허리둘레 · 체중을 따로 넣는다 */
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

const timingLabel: Record<BpTiming, string> = { NOW: "방금", TODAY: "오늘", DAYS_1_2: "1~2일 전", DAYS_3_PLUS: "3일 이상 전" };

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

// 가정혈압 입력 + 측정 시점 + 현재 증상 확인 (§3.5, SR-035 세부, IN-064).
// - 오타 확인(NFR-103)과 응급 안내(SR-035)는 서로 독립이다. 증상 답과 관계없이 기록은 저장할 수 있다.
// - "방금" 잰 극심한 값(수축기 ≥220, <80)은 증상을 묻지 않고 바로 119를 먼저 보여 준다(오타 확인보다 먼저).
// - "방금" 잰 매우 높은 혈압·저혈압은 저장을 기다리지 않고 값을 넣는 즉시 일시 제한을 건다(#158 리뷰 1).
// - 다시 잰 값: "방금"을 고르면 "처음 잰 값 / 1~2분 쉬고 다시 잰 값"을 사용자가 직접 고른다(#179 재측정 판단, #185 리뷰).
//   같은 날 이상 기록이나 입력 시간으로 추측하지 않고, 처음 값을 저장했는지·같은 값인지와 관계없이 다시 잰 값으로 받는다.
//   다시 잰 값은 바뀐 구간의 "다시 잰 뒤" 대응을 적용하고 또 재라고 하지 않는다(#152, #158 리뷰 2).
// - 다시 재도 고·저혈압 동시 충족이면 저장하지 않고 진료를 권한다(NFR-103). 안전 안내·제한은 저장과 관계없이 적용한다.
// - 증상은 다시 잰 값이 매우 높은 혈압·저혈압일 때만 묻는다. 하나라도 있으면 119. 추가 문진은 두지 않는다.
//   답하지 않고 저장하면 "없어요"와 다르게 안내한다(#158 리뷰 3).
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
  const [params] = useSearchParams();
  // 혈압 쉼 카드의 "혈압 다시 재서 기록하기"로 오면 '방금'을 미리 골라 "다시 잰 값" 선택지가 바로 보이게 한다.
  const [timing, setTiming] = useState<BpTiming | null>(() => (params.get("remeasure") === "1" ? "NOW" : null));
  const [pastDay, setPastDay] = useState<"1" | "2">("1");
  const [oldDate, setOldDate] = useState(addDays(t, -3));
  const [q1, setQ1] = useState<"YES" | "NO" | null>(null); // 고혈압 관련 증상
  const [q2, setQ2] = useState<"YES" | "NO" | null>(null); // 저혈압 관련 증상
  // 처음 잰 값인지, 1~2분 쉬고 다시 잰 값인지. 사용자가 고른다 (혈압 쉼 카드의 "혈압 다시 재서 기록하기"로 오면 다시 잰 값)
  const [kind, setKind] = useState<"FIRST" | "RE">(() => (params.get("remeasure") === "1" ? "RE" : "FIRST"));
  // 앱이 다시 재라고 안내한 뒤 들어온 경우 (혈압 쉼 카드의 링크, 저장 뒤 "다시 잰 값 넣기")
  const [remeasureMode, setRemeasureMode] = useState(() => params.get("remeasure") === "1");
  const [result, setResult] = useState<BpResultState | null>(null);

  const sr = rangeCheck(sbp, [70, 250], [50, 300], false);
  const dr = rangeCheck(dbp, [30, 170], [20, 200], false);
  const s = Number(sbp), d = Number(dbp);
  const bothNumbers = (sr === "OK" || sr === "CONFIRM") && (dr === "OK" || dr === "CONFIRM");
  const swapped = bothNumbers && s <= d;
  const needTypo = !swapped && (sr === "CONFIRM" || dr === "CONFIRM");
  const lowPulse = bothNumbers && !swapped && s - d < 10;
  const dateOk = timing !== "DAYS_3_PLUS" || (oldDate >= addDays(t, -365) && oldDate <= addDays(t, -3));
  const canSave0 = bothNumbers && !swapped && (!needTypo || typoOk) && timing != null && dateOk;

  // 응급 판단에는 입력 범위 밖 수치도 쓴다 (검증 통과가 응급 안내의 선행 조건이 아님, §3.5)
  const rawS = /^\d+$/.test(sbp) ? s : null, rawD = /^\d+$/.test(dbp) ? d : null;
  // 갑작스러운 흉통·마비 같은 공통 응급 증상은 혈압과 무관하므로 오늘 화면의 상시 119 안내로 분리했다.
  const bothRaw = rawS != null && rawD != null;
  // 수축기가 이완기보다 클 때만 안전 판단에 쓴다. 한 칸을 고치는 중(예: 145를 치다 "14")에 119가 잘못 뜨지 않게 한다.
  const band = bothRaw && rawS! > rawD! ? bpBand(rawS, rawD) : null;
  // 극심한 값: 측정 시점을 고르기 전에도 119 안내를 먼저(조건부 문구로) 보여 주고, "방금"이면 응급 제한을 건다. 지난 값이면 보여 주지 않는다.
  const extremeShown = bpBandExtreme(band) && (timing == null || timing === "NOW");
  const extremeNow = bpBandExtreme(band) && timing === "NOW";
  // "어떤 측정인가요?"는 다시 재는 게 의미 있을 때만 묻는다 (#275 후속 ③).
  // - 넣은 '방금' 값이 기준 밖이거나, 다시 잰 값으로 풀 수 있는 제한이 걸려 있거나, 앱 안내로 다시 재러 온 경우
  // - 정상 값을 한 번 재는 대부분은 묻지 않고 처음 잰 값으로 저장한다. 극심한 값은 다시 재도 응급 대응이라 묻지 않는다.
  // 재측정 여부는 같은 날 이전 기록이나 시간으로 추정하지 않고, 물었을 때 사용자가 고른 것만 본다 (§3.5 재측정 판단, #179).
  const releasableHold = !!logs.bpHold && logs.bpHold.reason !== "EMERGENCY";
  const askKind = timing === "NOW" && band != null && !bpBandExtreme(band) && (band !== "NORMAL" || releasableHold || remeasureMode);
  const recheck = askKind && kind === "RE";
  // 다시 재도 고·저혈압 동시 충족(수축기 ≥220·매우 높은 혈압이 섞인 값 포함): 저장하지 않는다 (NFR-103).
  // 안전 안내·제한은 따로 적용한다. 서버도 같은 값을 400으로 거부하면서 안전 판정을 safety_alert로 붙인다 (#279).
  const mixedStill = recheck && bothNumbers && bpMixed(s, d);
  // 수축기 ≥220 동시 충족(이완기 <60)은 처음 잰 값부터 고혈압 증상을 먼저 묻는다 (#179, 바로 119 아님)
  const mixedSevere = timing === "NOW" && band === "MIXED_EXTREME_HIGH";
  const askHigh = (recheck && band === "VERY_HIGH") || mixedSevere;
  const askLow = recheck && band === "LOW";
  const symptomYes = (askHigh && q1 === "YES") || (askLow && q2 === "YES");
  const emergency = extremeNow || symptomYes;
  // 매우 높은 혈압·저혈압 "방금" 값 (입력 범위 안의 두 값). 극심한 값은 위 응급 제한.
  const restrictNow = timing === "NOW" && bothNumbers && !swapped && !bpBandExtreme(band) ? bpBandSide(band) : null;
  const canSave = canSave0 && !mixedStill;

  // 묻는 구간이 바뀌면 이전 답은 지운다 (다른 구간 답이 판정에 섞이지 않게)
  useEffect(() => { if (!askHigh) setQ1(null); }, [askHigh]);
  useEffect(() => { if (!askLow) setQ2(null); }, [askLow]);

  // 응급 의심 증상에 "있어요"라고 답하면 관련 챌린지·독려를 멈춘다 (SR-035). 저장 여부와 관계없고, 답을 바꿔도 풀지 않는다.
  useEffect(() => {
    if (symptomYes && logs.bpHold?.reason !== "EMERGENCY") setLogs((l) => ({ ...l, bpHold: { reason: "EMERGENCY", since: todayKey() } }));
  }, [symptomYes]); // eslint-disable-line react-hooks/exhaustive-deps
  // 수치로 거는 제한: 극심한 값은 응급 제한, 매우 높은 혈압·저혈압은 일시 제한. 저장과 관계없이 값을 넣는 즉시 건다 (SR-035 "최초 측정부터", #158 리뷰 1).
  // 이 카드가 건 제한은 기억해 두고, 저장 전에 값이 바뀌어 더 이상 그 구간이 아니면 걸기 전 상태(base)로 되돌린다.
  // 칸을 고치는 중의 중간 값(185 → 85/80, 165 → 65/50)으로 걸린 제한이 남지 않게 한다 (#158 리뷰). 다른 곳에서 건 제한은 건드리지 않는다.
  const auto = useRef<{ hold: BpHold; base: BpHold | null } | null>(null);
  const autoWant: BpHold["reason"] | null = extremeNow ? "EMERGENCY" : restrictNow;
  // "다시 잰 값"으로 바꾸면, 저장하지 않은 처음 값으로 건 제한도 실제 측정으로 건 진짜 제한이 된다(되돌리지 않음). 풀지는 저장할 때 정한다.
  useEffect(() => { if (kind === "RE") auto.current = null; }, [kind]);
  useEffect(() => {
    const cur = logs.bpHold ?? null;
    if (auto.current && cur !== auto.current.hold) auto.current = null; // 저장했거나 다른 곳에서 바뀌었으면 더는 이 카드가 건 제한이 아니다
    const mine = auto.current;
    let next: BpHold | null | undefined; // undefined면 그대로 둔다
    if (autoWant) {
      if (mine) { if (mine.hold.reason !== autoWant) next = { reason: autoWant, since: todayKey() }; }
      else if (!cur || (autoWant === "EMERGENCY" && cur.reason !== "EMERGENCY")) next = { reason: autoWant, since: todayKey() };
    } else if (mine) next = mine.base;
    if (next === undefined) return;
    auto.current = autoWant && next ? { hold: next, base: mine ? mine.base : cur } : null;
    setLogs((l) => ({ ...l, bpHold: next }));
  }, [autoWant, kind, logs.bpHold, s, d]); // eslint-disable-line react-hooks/exhaustive-deps

  const changed = () => { setResult(null); setSaved(null); setTypoOk(false); };
  // 저장 뒤 "다시 재서 넣기": 칸을 비우고 다시 잰 값으로 받는다
  const startRemeasure = () => { setSbp(""); setDbp(""); setTiming("NOW"); setKind("RE"); setRemeasureMode(true); changed(); };

  const save = (confirm = typoOk) => {
    if (!timing) return;
    // 저장하면 이 카드가 건 제한은 확정된 제한이 된다. 다음 값은 다시 "처음 잰 값"부터 (다시 잰 값이면 사용자가 고른다)
    auto.current = null;
    setKind("FIRST");
    setRemeasureMode(false);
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
          is_remeasure: recheck, // 사용자가 고른 재측정 여부 (ERD 정합 7, #179)
          confirm_extreme_value: confirm,
          // 극심한 수치는 서버가 수치로 판정한다. 여기서는 사용자가 답한 증상만 보낸다.
          // 추가 문진(acute)은 SR-035 개정으로 없앴다. 서버도 '방금' 값은 acute 없이 판정한다 (bp_safety.py, 2026-12-22).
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
      });
      return;
    }
    const at = timing === "NOW" ? new Date().toTimeString().slice(0, 5) : "";
    const b = bpBand(s, d);
    // 응급 의심 증상 답은 저장 전에 이미 응급 제한을 걸었다(아래 useEffect). 여기서는 수치에 따른 제한만 계산한다.
    const cur = symptomYes ? { reason: "EMERGENCY" as const, since: t } : logs.bpHold;
    const { released, hold } = nextHold(cur, b, timing, day, recheck);
    setLogs((l: PracticeLogs) => ({
      ...l,
      homeBp: { ...(l.homeBp ?? {}), [day]: { sbp: s, dbp: d, at } },
      // 같은 날 여러 번 잰 값은 모두 남긴다 (그래프·주간 평균, #275 후속). 안전·알림은 그날 마지막 값(homeBp)
      homeBpAll: { ...(l.homeBpAll ?? {}), [day]: [...(l.homeBpAll?.[day] ?? (l.homeBp?.[day] ? [l.homeBp[day]] : [])), { sbp: s, dbp: d, at, remeasure: recheck }] },
      bpTiming: { ...(l.bpTiming ?? {}), [day]: timing },
      bpHold: hold,
    }));
    setResult({ band: b, timing, released, emergencyHold: hold?.reason === "EMERGENCY", recheck, held: !!hold && hold.reason !== "EMERGENCY", symptom: askHigh ? q1 : askLow ? q2 : null });
  };

  const yn = (v: "YES" | "NO" | null, set: (v: "YES" | "NO") => void, labels = ["있어요", "없어요"]) => (
    <Segmented<"YES" | "NO" | ""> options={[{ value: "YES", label: labels[0] }, { value: "NO", label: labels[1] }]} value={v ?? ""} onChange={(x) => { if (x) set(x); }} />
  );

  return (
    <div className="card">
      {(emergency || extremeShown) && (
        <div className="notice warn" style={{ marginBottom: 10 }}>
          <span>⚠</span>
          <span>
            {extremeShown && timing == null ? (
              // 측정 시점을 고르기 전: 지난 기록일 수도 있어 조건부로 안내한다 (#158 리뷰 4)
              <><b>지금 잰 혈압이라면 응급상황일 수 있어요. 바로 119에 연락하세요.</b> 지난 기록이면 아래에서 측정 시점을 골라 주세요.</>
            ) : (
              <><b>응급상황이 의심돼요. 즉시 119에 연락하세요.</b>{" "}
              {extremeShown ? "119에 먼저 연락하고, 기다리는 동안 다시 재 봐도 돼요." : "다시 재거나 기다리지 않아도 돼요."} 몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요.</>
            )}
            <button className="ghost danger" style={{ width: "100%", marginTop: 8 }} onClick={() => nav("/emergency")}>119 안내 보기</button>
          </span>
        </div>
      )}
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

      <p style={{ margin: "10px 0 6px", fontWeight: 700 }}>언제 잰 혈압인가요?</p>
      <Segmented<BpTiming | ""> options={(Object.keys(timingLabel) as BpTiming[]).map((k) => ({ value: k, label: timingLabel[k] }))} value={timing ?? ""} onChange={(v) => { if (v) { setTiming(v); setResult(null); } }} />
      {askKind && (<>
        <p style={{ margin: "10px 0 6px", fontWeight: 700 }}>어떤 측정인가요?</p>
        <Segmented<"FIRST" | "RE"> options={[{ value: "FIRST", label: "처음 잰 값" }, { value: "RE", label: "1~2분 쉬고 다시 잰 값" }]} value={kind} onChange={(v) => { setKind(v); setResult(null); }} />
        {kind === "RE" && <p className="sub" style={{ margin: "6px 0 0" }}>안내를 받고 다시 잰 값이에요. 처음 값과 같아도, 처음 값을 저장하지 않았어도 괜찮아요.</p>}
      </>)}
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
      {timing === "DAYS_3_PLUS" && <p className="sub" style={{ margin: "6px 0 0" }}>지난 수치로는 지금 상태를 판단하지 않아요. 기록은 남기고, 지금 혈압을 다시 재 보세요. 걱정되면 의료진과 상담해 보세요.</p>}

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
      {/* 다시 재도 동시 충족이면 저장하지 않으니 "기록할 수 있어요"는 숨긴다 (#279 리뷰) */}
      {(askHigh || askLow) && !mixedStill && <p className="sub" style={{ margin: "6px 0 0" }}>증상 답과 관계없이 혈압은 기록할 수 있어요.</p>}

      {result && <BpResult r={result} onRemeasure={startRemeasure} />}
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
    return (
      <div className="notice" style={{ marginTop: 10 }}>
        <span>✓</span>
        <span>기록했어요. 지난 수치로는 지금 상태를 판단하지 않아요. 지금 다시 재 보고, 걱정되면 진료 상담을 받아 보세요.</span>
      </div>
    );
  }
  // 오늘·1~2일 전 값은 기록만 하고 제한하지 않는다. 지금 다시 잰 값으로 안내한다 (§3.5)
  if (r.timing !== "NOW") {
    return (
      <div className={`notice ${outOfRange ? "warn" : ""}`} style={{ marginTop: 10 }}>
        <span>{outOfRange ? "⚠" : "✓"}</span>
        <span>
          기록했어요. 지금 다시 재서 '방금'으로 넣어 주세요.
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
