// 오늘 화면 시각화 (2026-12-10 인터페이스 개선, 오늘 화면).
// - PercentileDots: "같은 나이 100명 중 N번째" 문장을 10×10 점으로. 중립색, 내 자리만 진하게. 판단 기준이 아님은 문장으로 그대로 둔다.
// - ExamWindow: 검사일 → 오늘 → 검사일+2년(연구 계산에 쓰는 기간 끝, IN-033 2년 합의)을 막대로. 재검사 권유가 아니다.
// - CalcChecklist: 연구 계산을 안 하는 이유를 조건 목록(✓ 맞음 / ✕ 해당 안 됨 / ? 확인 필요)으로. 사유 문구는 judgeUser 그대로.
import type { ReactNode } from "react";
import { useReveal } from "./motion";
import { fromKey, todayKey, toKey } from "../logic/dates";
import type { UserReasonCode } from "../logic/judgeUser";
import "./todayViz.css";

/** rank: 5~95(5 단위) 또는 "<5" / ">95" */
export function PercentileDots({ rank }: { rank: number | "<5" | ">95" }) {
  const on = useReveal([rank]);
  const isMe = (i: number) => (rank === "<5" ? i < 5 : rank === ">95" ? i >= 95 : i === rank - 1);
  return (
    <div className={`pct-dots ${on ? "on" : ""}`} aria-hidden="true">
      <div className="pd-grid">
        {Array.from({ length: 100 }, (_, i) => (
          <span key={i} className={isMe(i) ? "me" : ""} style={{ transitionDelay: `${Math.floor(i / 5) * 20}ms` }} />
        ))}
      </div>
      <div className="pd-axis"><span>LDL-C 낮은 쪽</span><span>높은 쪽</span></div>
    </div>
  );
}

function addYears(k: string, n: number): string {
  const d = fromKey(k);
  d.setFullYear(d.getFullYear() + n);
  return toKey(d);
}

export function ExamWindow({ examDate }: { examDate: string }) {
  const end = addYears(examDate, 2);
  const t0 = fromKey(examDate).getTime(), t1 = fromKey(end).getTime(), now = fromKey(todayKey()).getTime();
  const frac = Math.min(Math.max((now - t0) / (t1 - t0), 0), 1);
  const over = now > t1;
  const on = useReveal([examDate]);
  return (
    <div className="exam-win" role="img"
      aria-label={over ? `검사일 ${examDate}부터 2년이 지났어요 (${end})` : `검사일 ${examDate}, 오늘, 연구 계산에 쓰는 기간은 ${end}까지`}>
      <div className="ew-bar">
        <div className="ew-fill" style={{ width: on ? `${frac * 100}%` : 0 }} />
        <span className="ew-today" style={{ left: on ? `${frac * 100}%` : 0 }}><i>오늘</i></span>
      </div>
      <div className="ew-ends"><span>검사일 {examDate.slice(2).split("-").join(".")}</span><span>{over ? "2년 지남" : `${end.slice(2).split("-").join(".")}까지 계산에 써요`}</span></div>
    </div>
  );
}

type RowState = "ok" | "no" | "unknown";
type Row = { label: string; codes: UserReasonCode[]; unknownCodes?: UserReasonCode[] };
const ROWS: Row[] = [
  { label: "여성 · 검사 당시 만 42~56세", codes: ["SEX_NOT_FEMALE", "AGE_OUT_OF_RANGE"] },
  { label: "고LDL 진단·콜레스테롤 약 복용 없음", codes: ["DIAGNOSED", "MEDICATED"], unknownCodes: ["DX_OR_MED_UNKNOWN"] },
  { label: "LDL 콜레스테롤 25 이상 160 미만", codes: ["LDL_GE_160", "LDL_OUT_OF_RANGE", "LDL_MISSING"] },
  { label: "같은 검사의 중성지방 400 미만", codes: ["LDL_TG_OVER_400"], unknownCodes: ["TG_UNKNOWN"] },
  { label: "폐경 단계 확인", codes: [], unknownCodes: ["MENSTRUAL_CONFOUNDER", "STAGE_UNKNOWN"] },
  { label: "검사일부터 2년 안", codes: ["LDL_EXPIRED"] },
];
const MARK: Record<RowState, { sym: string; word: string }> = {
  ok: { sym: "✓", word: "맞아요" },
  no: { sym: "✕", word: "해당 안 됨" },
  unknown: { sym: "?", word: "확인 필요" },
};

/** reasons: 이번에 계산하지 않는 사유 코드. text: 코드별 사유 문구. action: 코드별 고치기 버튼(있을 때만) */
export function CalcChecklist({ reasons, text, action }: {
  reasons: string[];
  text: (code: string) => string;
  action?: (code: string) => ReactNode;
}) {
  const on = useReveal([reasons.join(",")]);
  return (
    <ul className={`calc-check ${on ? "on" : ""}`} aria-label="연구 계산 조건">
      {ROWS.map((r, i) => {
        const hitNo = r.codes.find((c) => reasons.includes(c));
        const hitUnknown = r.unknownCodes?.find((c) => reasons.includes(c));
        const state: RowState = hitNo ? "no" : hitUnknown ? "unknown" : "ok";
        const code = hitNo ?? hitUnknown;
        return (
          <li key={r.label} className={state} style={{ transitionDelay: `${i * 60}ms` }}>
            <span className="cc-mark" aria-hidden="true">{MARK[state].sym}</span>
            <span className="cc-body">
              <span className="cc-label">{r.label} <span className="cc-word">· {MARK[state].word}</span></span>
              {code && <span className="cc-why">{text(code)}</span>}
              {code && action?.(code)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
