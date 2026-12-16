// 내 검사 결과 카드 — 오늘 화면 맨 위, 모든 분기(A/B/C) 공통. 실제 측정값만 보여 준다(SR-012: 측정값 표시는 예측과 구분).
// - 검사값은 몇 년 전 값일 수 있어 검사일·경과 기간을 함께 보여 주고, 지금 상태로 단정하지 않는다(#142 리뷰).
// - 안내 문구는 기존 정책 그대로: LDL-C 160·190 이상 상담·진료 안내, TG 400 이상 상담 안내만(챌린지 설계서 4.2, SR-014).
//   160 미만 구간별 안내·챌린지 권유는 하지 않는다. 분류 이름(경계·높음)도 쓰지 않는다(BAN-A06).
// - 같은 나이 비교는 국건영 표(모델 아님)가 있는 여성 40~59세만 보여 준다(서비스 핵심 대상 범위 유지, #142 리뷰).
import { ldlPercentile, percentileDisplay, pctCitation } from "../logic/demoPredict";
import { fromKey, todayKey } from "../logic/dates";
import type { ReactNode } from "react";
import { ExamWindow, PercentileDots } from "./todayViz";
import { useCountUp } from "./motion";

const GUIDE_SRC = "한국지질·동맥경화학회 「이상지질혈증 진료지침」 제5판(2022)";
const SCALE = { min: 50, max: 220 };
const TICKS = [160, 190]; // 기존 상담·진료 안내 기준선만 표시

function consultText(ldl: number): string | null {
  if (ldl >= 190) return "가까운 시일 안에 진료를 받아 보세요.";
  if (ldl >= 160) return "검사 결과는 의료진과 상의해 보세요.";
  return null;
}

export function elapsed(examDate: string): string {
  const a = fromKey(examDate), b = fromKey(todayKey());
  const months = (b.getFullYear() - a.getFullYear()) * 12 + (b.getMonth() - a.getMonth()) - (b.getDate() < a.getDate() ? 1 : 0);
  if (months < 1) return "이번 달";
  if (months < 12) return `약 ${months}개월 전`;
  const y = Math.floor(months / 12), m = months % 12;
  return m ? `약 ${y}년 ${m}개월 전` : `약 ${y}년 전`;
}

const pos = (v: number) => `${((Math.min(Math.max(v, SCALE.min), SCALE.max) - SCALE.min) / (SCALE.max - SCALE.min)) * 100}%`;

export function LdlResultCard(props: {
  ldl: number;
  examDate: string | null;
  ageAtExam: number | null;
  female: boolean;
  tgOver400: boolean;
  expired: boolean;
  /** 2년 막대를 보여 줄지. 연구 계산을 하는 사용자(B)나 2년이 지난 검사일 때만 (#166 리뷰) */
  showWindow: boolean;
  /** 같은 나이 그래프(LdlTrajectory). 주면 값 막대·점 100개 대신 이 그래프를 보여 준다 (같은 위치를 두 번 그리지 않음) */
  chart?: ReactNode;
  onReport: () => void;
  onEdit: () => void;
}) {
  const { ldl, examDate, ageAtExam, female, tgOver400, expired, showWindow, chart } = props;
  const compact = !!chart;
  const shown = Math.round(useCountUp(ldl, 900));
  const consult = consultText(ldl);
  const pct = female && ageAtExam != null ? ldlPercentile(ldl, ageAtExam) : null;
  const pd = pct ? percentileDisplay(pct.pct, pct.table) : null;

  return (
    <div className="card lr-card">
      {/* 2026-12-10 사용자 의견: 어른들이 보기 쉽게 큼직하게. 검사일·"검사 당시 값"을 먼저, 숫자는 천천히 올라오게 */}
      <h2 className="lr-title">내 검사 결과</h2>
      {examDate && (
        <div className="lr-date">
          <span className="lr-k">검사일</span>
          <b>{examDate.replace(/^(\d{4})-(\d{2})-(\d{2})$/, (_, y, m, d) => `${y}년 ${Number(m)}월 ${Number(d)}일`)}</b>
          <span className="lr-ago">{elapsed(examDate)}</span>
        </div>
      )}
      {/* 2026-12-16: 경고 상자 문장 → 짧은 꼬리표 (뜻은 그대로, #142 리뷰) */}
      <p className="lr-then">검사 당시 값 · 지금과 다를 수 있어요</p>
      <div className="lr-num" aria-label={`LDL 콜레스테롤 ${ldl} mg/dL`}>
        <span className="lr-k">LDL 콜레스테롤</span>
        <span className="lr-val"><b>{shown}</b><span>mg/dL</span></span>
      </div>
      {chart}

      {/* 값 위치 막대: 중립 색, 눈금은 기존 상담·진료 안내 기준(160·190)만 */}
      {!compact && <div style={{ position: "relative", height: 34, margin: "10px 4px 4px" }} aria-label={`LDL ${ldl}, 상담 안내 기준선 160·190`}>
        <div style={{ position: "absolute", top: 10, left: 0, right: 0, height: 8, borderRadius: 4, background: "var(--accent-soft)" }} />
        {TICKS.map((t) => (
          <div key={t} style={{ position: "absolute", left: pos(t), top: 6, transform: "translateX(-50%)", textAlign: "center" }}>
            <div style={{ width: 1, height: 16, background: "var(--ink)", opacity: 0.35, margin: "0 auto" }} />
            <div style={{ fontSize: 10, color: "var(--ink)", opacity: 0.6 }}>{t}</div>
          </div>
        ))}
        <div style={{ position: "absolute", left: pos(ldl), top: 6, transform: "translateX(-50%)", width: 16, height: 16, borderRadius: 8, background: "var(--ink)", border: "3px solid #fff", boxShadow: "0 0 0 1px var(--ink)" }} />
      </div>}

      {consult && <div className="notice warn" style={{ marginTop: 6 }}><span>!</span><span>{consult}</span></div>}
      {tgOver400 && <div className="notice warn"><span>!</span><span>중성지방이 400 이상이라 의료진 상담을 먼저 권해요.</span></div>}
      {expired && <div className="notice"><span>ⓘ</span><span>등록한 검사가 검사일로부터 2년이 지났어요. 새 검사 결과가 있으면 등록해 주세요.</span></div>}

      {pd && (
        <>
        {/* 2026-12-10: 100명 문장을 점 100개로 (중립색, 판단 기준 아님은 아래 문장 그대로) */}
        {!compact && <PercentileDots rank={pd.rank} />}
        <p className="lr-pct">{pd.label}이에요 <span style={{ opacity: 0.75 }}>· 판단 기준 아님</span></p>
        </>
      )}

      {/* 검사일부터 2년(연구 계산용 검사 활용 기한, IN-033) 중 지금 어디쯤인지. 계산하는 사용자(B)나 2년이 지난 경우에만 (#166 리뷰) */}
      {examDate && showWindow && <ExamWindow examDate={examDate} />}
      <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
        {consult && <button className="primary" style={{ flex: 1 }} onClick={props.onReport}>상담할 때 쓸 리포트</button>}
        <button className="ghost" style={{ flex: consult ? "0 0 auto" : 1 }} onClick={props.onEdit}>검진 결과 고치기·새로 넣기</button>
      </div>
      {/* 2026-12-16: 출처·해설 문장은 접어 둔다 */}
      <details className="lr-src">
        <summary>근거</summary>
        <p>상담·진료 안내 기준(160·190): {GUIDE_SRC}. 진단이 아니고, 관리 목표는 의료진과 정해요.</p>
        {pd && <p>같은 나이 비교: {pctCitation} · 모델 아님. 정상·비정상을 판단하는 기준이 아니에요.</p>}
      </details>
    </div>
  );
}
