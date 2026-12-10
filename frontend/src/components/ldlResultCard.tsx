// 내 검사 결과 카드 — 오늘 화면 맨 위, 모든 분기(A/B/C)·모든 나이·성별 공통.
// 실제 측정값을 진료지침 일반 기준과 비교한다(SR-012: 측정값·일반 기준 비교는 예측과 구분).
// 분류 이름(적정·경계·높음 등)은 쓰지 않고 기준선 숫자와 "기준보다 높게/범위 안"만 말한다(BAN-A04·A06).
// 같은 나이 비교는 국건영 표(모델 아님). 지금 표는 여성 40~59세만 있어 그 밖은 "준비 중"으로 둔다.
import { ldlPercentile, percentileDisplay, pctCitation } from "../logic/demoPredict";

const GUIDE_SRC = "한국지질·동맥경화학회 「이상지질혈증 진료지침」 제5판(2022)";
const SCALE = { min: 50, max: 220 };
const TICKS = [100, 130, 160, 190];

type Band = { text: string; action: "keep" | "challenge" | "consult" | "visit"; warn?: boolean };

function band(ldl: number): Band {
  if (ldl < 100) return { text: "진료지침 일반 기준(100 미만) 범위 안이에요. 지금 생활습관을 이어 가고, 정기검진은 계속 받아 보세요.", action: "keep" };
  if (ldl < 130) return { text: "일반 기준(100 미만)보다 조금 높게 나왔어요. 식습관·운동 챌린지로 함께 관리해 봐요.", action: "challenge" };
  if (ldl < 160) return { text: "일반 기준(100 미만)보다 높게 나왔어요. 식습관 챌린지부터 함께 해 봐요.", action: "challenge" };
  if (ldl < 190) return { text: "일반 기준보다 높게 나왔어요. 검사 결과는 의료진과 상의해 보세요. 생활습관 챌린지도 함께 할 수 있어요.", action: "consult", warn: true };
  return { text: "일반 기준보다 많이 높게 나왔어요. 가까운 시일 안에 진료를 받아 보세요.", action: "visit", warn: true };
}

const pos = (v: number) => `${((Math.min(Math.max(v, SCALE.min), SCALE.max) - SCALE.min) / (SCALE.max - SCALE.min)) * 100}%`;

export function LdlResultCard(props: {
  ldl: number;
  examDate: string | null;
  ageAtExam: number | null;
  female: boolean;
  tgOver400: boolean;
  expired: boolean;
  onChallenge: () => void;
  onReport: () => void;
  onEdit: () => void;
}) {
  const { ldl, examDate, ageAtExam, female, tgOver400, expired } = props;
  const b = band(ldl);
  const pct = female && ageAtExam != null ? ldlPercentile(ldl, ageAtExam) : null;
  const pd = pct ? percentileDisplay(pct.pct, pct.table) : null;

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2 style={{ margin: 0 }}>내 검사 결과</h2>
        {examDate && <span className="chip">{examDate} 검사</span>}
      </div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 6, marginTop: 8 }}>
        <span className="sub" style={{ margin: 0 }}>LDL 콜레스테롤</span>
        <span className="big-num" style={{ fontSize: 30, marginLeft: "auto" }}>{ldl}</span>
        <span className="sub" style={{ margin: 0 }}>mg/dL</span>
      </div>

      {/* 기준선 막대: 이름 없는 숫자 눈금 + 내 값 점 */}
      <div style={{ position: "relative", height: 34, margin: "10px 4px 4px" }} aria-label={`LDL ${ldl}, 기준선 100·130·160·190`}>
        <div style={{ position: "absolute", top: 10, left: 0, right: 0, height: 8, borderRadius: 4, background: "linear-gradient(90deg, var(--accent-soft), var(--accent))", opacity: 0.55 }} />
        {TICKS.map((t) => (
          <div key={t} style={{ position: "absolute", left: pos(t), top: 6, transform: "translateX(-50%)", textAlign: "center" }}>
            <div style={{ width: 1, height: 16, background: "var(--ink)", opacity: 0.35, margin: "0 auto" }} />
            <div style={{ fontSize: 10, color: "var(--ink)", opacity: 0.6 }}>{t}</div>
          </div>
        ))}
        <div style={{ position: "absolute", left: pos(ldl), top: 6, transform: "translateX(-50%)", width: 16, height: 16, borderRadius: 8, background: "var(--ink)", border: "3px solid #fff", boxShadow: "0 0 0 1px var(--ink)" }} />
      </div>

      <div className={`notice ${b.warn ? "warn" : ""}`} style={{ marginTop: 6 }}>
        <span>{b.warn ? "!" : "✓"}</span><span>{b.text}</span>
      </div>
      {tgOver400 && (
        <div className="notice warn"><span>!</span><span>같은 검사의 중성지방이 400 이상이라 LDL 값이 실제와 다를 수 있어요. 의료진 상담을 먼저 권해요.</span></div>
      )}
      {expired && (
        <div className="notice"><span>ⓘ</span><span>검사일로부터 2년이 지난 결과예요. 더 최근 결과가 있으면 등록해 주세요.</span></div>
      )}

      <p className="sub" style={{ margin: "4px 0 8px" }}>
        {pd ? <>{pd.label}이에요. <span style={{ opacity: 0.75 }}>({pctCitation} · 모델 아님)</span></>
          : "같은 나이 한국인과의 비교는 준비 중이에요. (지금은 여성 40~59세 표만 있어요)"}
      </p>

      <div style={{ display: "flex", gap: 8 }}>
        {b.action === "consult" || b.action === "visit" ? (
          <button className="primary" style={{ flex: 1 }} onClick={props.onReport}>상담할 때 쓸 리포트</button>
        ) : (
          <button className="primary" style={{ flex: 1 }} onClick={props.onChallenge}>{b.action === "keep" ? "습관 이어 가기 챌린지" : "맞춤 챌린지 보기"}</button>
        )}
        <button className="ghost" style={{ flex: "0 0 auto" }} onClick={props.onEdit}>결과 고치기</button>
      </div>
      <p className="sub" style={{ margin: "8px 0 0", fontSize: 11, opacity: 0.7 }}>기준: {GUIDE_SRC} LDL 콜레스테롤 기준. 진단이 아니고, 관리 목표는 의료진과 정해요.</p>
    </div>
  );
}
