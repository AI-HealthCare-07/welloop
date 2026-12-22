// 오늘 화면 시각화 (2026-12-10 인터페이스 개선, 오늘 화면).
// - PercentileBar: "같은 나이 100명 중 N번째" 문장을 가로 막대 하나로 (12/22 점 100개에서 바꿈). 중립색, 판단 기준이 아님은 문장으로 그대로 둔다.
// - ExamWindow: 검사일+2년(연구 계산에 쓰는 기간 끝, IN-033 2년 합의)을 날짜·남은 기간 한 줄로 (12/22 막대에서 바꿈). 재검사 권유가 아니다.
// - CalcChecklist: 연구 계산을 안 하는 이유를 조건 목록(✓ 맞음 / ✕ 해당 안 됨 / ? 확인 필요)으로. 사유 문구는 judgeUser 그대로.
import type { ReactNode } from "react";
import { useReveal } from "./motion";
import { fromKey, todayKey, toKey } from "../logic/dates";
import type { UserReasonCode } from "../logic/judgeUser";
import "./todayViz.css";

/**
 * 같은 나이 100명 중 내 자리 (2026-12-22 명석님 의견: 점 100개가 잘 안 와닿음 → 가로 막대 하나).
 * 왼쪽이 LDL-C 낮은 쪽. 내 자리에 "나"(LDL 흐름 그래프와 같은 주황 공), 아래에 나보다 낮은·높은 사람 수. 막대는 중립색 (판단 기준 아님).
 * rank: 5~95(5 단위) 또는 "<5" / ">95"
 */
export function PercentileBar({ rank }: { rank: number | "<5" | ">95" }) {
  const on = useReveal([rank]);
  const at = rank === "<5" ? 2.5 : rank === ">95" ? 97.5 : rank - 0.5; // 막대 위 위치(%)
  // 순위가 5단위 반올림 값이라 사람 수도 5단위로 (위 문장 "○번째쯤"과 같은 숫자, #294 도엽님 리뷰)
  const below = rank === "<5" ? "5명이 안 돼요" : rank === ">95" ? "95명 넘게" : `약 ${rank}명`;
  const above = rank === "<5" ? "95명 넘게" : rank === ">95" ? "5명이 안 돼요" : `약 ${100 - rank}명`;
  return (
    <div className={`pct-bar ${on ? "on" : ""}`} role="img"
      aria-label={`같은 나이 한국 여성 100명 중 나보다 LDL-C가 낮은 사람 ${below}, 높은 사람 ${above}`}>
      <div className="pb-track">
        <div className="pb-below" style={{ width: on ? `${at}%` : 0 }} />
        <span className="pb-me" style={{ left: `${on ? Math.min(Math.max(at, 4), 96) : 4}%` }}><i>나</i></span>
      </div>
      <div className="pb-counts">
        <span>나보다 낮은 사람<b>{below}</b></span>
        <span>나보다 높은 사람<b>{above}</b></span>
      </div>
      <div className="pb-axis"><span>← LDL-C 낮은 쪽</span><span>높은 쪽 →</span></div>
    </div>
  );
}

function addYears(k: string, n: number): string {
  const d = fromKey(k);
  d.setFullYear(d.getFullYear() + n);
  return toKey(d);
}

/** 오늘부터 end까지 남은 기간 (개월 단위로 짧게) */
function leftText(end: string): string {
  const a = fromKey(todayKey()), b = fromKey(end);
  const months = (b.getFullYear() - a.getFullYear()) * 12 + (b.getMonth() - a.getMonth()) - (b.getDate() < a.getDate() ? 1 : 0);
  if (months < 1) return "한 달이 안 남았어요";
  if (months < 12) return `약 ${months}개월 남았어요`;
  const y = Math.floor(months / 12), m = months % 12;
  return m ? `약 ${y}년 ${m}개월 남았어요` : `약 ${y}년 남았어요`;
}

const dateText = (k: string) => k.replace(/^(\d{4})-(\d{2})-(\d{2})$/, (_, y, m, d) => `${y}년 ${Number(m)}월 ${Number(d)}일`);

/**
 * 검사일부터 2년(IN-033 연구 계산에 쓰는 기간)을 한 줄로 (2026-12-22 명석님 의견: 막대가 비어 보이고 "활용 기한"이 어려움).
 * 재검사 권유가 아니다.
 */
export function ExamWindow({ examDate }: { examDate: string }) {
  const end = addYears(examDate, 2);
  const over = fromKey(todayKey()).getTime() > fromKey(end).getTime();
  return (
    <div className="exam-win">
      <p className="ew-line">
        {over
          ? <>검사일부터 2년이 지나서 이 검사 결과는 교육용 AI 예측에 쓰지 않아요.</>
          : <>이 검사 결과는 <b>{dateText(end)}</b>까지 교육용 AI 예측에 사용할 수 있어요. <span className="ew-left">{leftText(end)}</span></>}
      </p>
      <p className="ew-note">재검사 권고 시점이 아니에요. 검사 주기는 의료진 안내를 따라요.</p>
    </div>
  );
}

type RowState = "ok" | "no" | "unknown";
type RowKey = "who" | "dxmed" | "ldl" | "tg" | "stage" | "window";
type Row = { key: RowKey; label: string; codes: UserReasonCode[]; unknownCodes?: UserReasonCode[] };
const ROWS: Row[] = [
  { key: "who", label: "여성 · 검사 당시 만 42~56세", codes: ["SEX_NOT_FEMALE", "AGE_OUT_OF_RANGE"] },
  { key: "dxmed", label: "고LDL 진단·콜레스테롤 약 복용 없음", codes: ["DIAGNOSED", "MEDICATED"], unknownCodes: ["DX_OR_MED_UNKNOWN"] },
  { key: "ldl", label: "LDL 콜레스테롤 25 mg/dL 이상 160 mg/dL 미만", codes: ["LDL_GE_160", "LDL_OUT_OF_RANGE"] },
  { key: "tg", label: "같은 검사의 중성지방 400 mg/dL 미만", codes: ["LDL_TG_OVER_400"], unknownCodes: ["TG_UNKNOWN"] },
  { key: "stage", label: "폐경 단계 확인", codes: [], unknownCodes: ["MENSTRUAL_CONFOUNDER", "STAGE_UNKNOWN"] },
  { key: "window", label: "검사일부터 2년 안", codes: [] },
];
const MARK: Record<RowState, { sym: string; word: string }> = {
  ok: { sym: "✓", word: "맞아요" },
  no: { sym: "✕", word: "해당 안 됨" },
  unknown: { sym: "?", word: "확인 필요" },
};
/** 사유 코드에 없는 상태를 나타내는 화면용 코드. text·action 콜백에 그대로 넘긴다 */
export type CheckPseudoCode = "NO_CHECKUP" | "OLD_CHECKUP";
const PSEUDO_TEXT: Record<CheckPseudoCode, string> = {
  NO_CHECKUP: "검진 결과가 없어 아직 확인할 수 없어요.",
  OLD_CHECKUP: "검사일로부터 2년이 지난 검사라 이 값은 보지 않아요.",
};

/**
 * reasons: 이번에 계산하지 않는 사유 코드(judgeUser C 분기). text·action: 코드별 사유 문구·고치기 버튼.
 * ldl: 유효한 LDL 검사 유무. C 분기 사유에는 LDL 없음·만료가 들어가지 않아(#166 리뷰) 따로 받는다.
 *   - "missing": LDL·중성지방·2년 줄은 "? 확인 필요"(NO_CHECKUP)
 *   - "expired": 2년 줄은 "✕"(LDL_EXPIRED 문구), LDL·중성지방 줄은 "? 확인 필요"(OLD_CHECKUP)
 * ageBasis: 유효한 검사가 없으면 현재 나이로 보므로 "검사 당시"를 뺀다.
 * 남성(SEX_NOT_FEMALE)은 첫 줄만 보여 준다(폐경 단계 등은 묻지 않음).
 */
export function CalcChecklist({ reasons, ldl, ageBasis, text, action }: {
  reasons: string[];
  ldl: "valid" | "missing" | "expired";
  ageBasis: "exam" | "current";
  text: (code: string) => string;
  action?: (code: string) => ReactNode;
}) {
  const on = useReveal([reasons.join(","), ldl]);
  const male = reasons.includes("SEX_NOT_FEMALE");
  const rows = male ? ROWS.filter((r) => r.key === "who") : ROWS;
  const shown = new Set<string>(); // 같은 버튼(예: 검진 결과 넣기)은 처음 나온 줄에만
  return (
    <ul className={`calc-check ${on ? "on" : ""}`} aria-label="연구 계산 조건">
      {rows.map((r, i) => {
        const hitNo = r.codes.find((c) => reasons.includes(c));
        const hitUnknown = r.unknownCodes?.find((c) => reasons.includes(c));
        let state: RowState = hitNo ? "no" : hitUnknown ? "unknown" : "ok";
        let code: string | undefined = hitNo ?? hitUnknown;
        if (r.key === "ldl" || r.key === "tg") {
          if (ldl === "missing") { state = "unknown"; code = "NO_CHECKUP"; }
          else if (ldl === "expired") { state = "unknown"; code = "OLD_CHECKUP"; }
        }
        if (r.key === "window") {
          if (ldl === "missing") { state = "unknown"; code = "NO_CHECKUP"; }
          else if (ldl === "expired") { state = "no"; code = "LDL_EXPIRED"; }
        }
        const label = r.key === "who" && ageBasis === "current" ? "여성 · 만 42~56세" : r.label;
        const why = code ? (code in PSEUDO_TEXT ? PSEUDO_TEXT[code as CheckPseudoCode] : text(code)) : null;
        return (
          <li key={r.key} className={state} style={{ transitionDelay: `${i * 60}ms` }}>
            <span className="cc-mark" aria-hidden="true">{MARK[state].sym}</span>
            <span className="cc-body">
              <span className="cc-label">{label} <span className="cc-word">· {MARK[state].word}</span></span>
              {why && <span className="cc-why">{why}</span>}
              {code && !shown.has(code) && (shown.add(code), action?.(code))}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
