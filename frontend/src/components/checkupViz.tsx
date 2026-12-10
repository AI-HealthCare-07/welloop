// 검진 결과 입력 시각화 (2026-12-10 인터페이스 개선 2단계, REQ-ASMT-010·IN-032).
// - GuideStepper: 서비스별 접힌 글 목록 대신 서비스를 고르면 단계를 아이콘과 선으로 보여 준다. 단계 문구는 그대로다.
// - ResultSheetHint: 결과지에서 볼 다섯 칸(LDL·중성지방·허리둘레·혈압·검사일)을 이름 없는 가상 양식에 표시한다. 그림 속 숫자는 없다.
// - ReadScope·ChoiceSteps: 검진 입력 첫 화면의 읽는 범위와 방법별 순서를 칩·화살표로 보여 준다 (2026-12-10).
// - TgPath: 같은 검사의 중성지방 선택지가 각각 어떻게 이어지는지 보여 준다. 판정은 기존 분기 규칙(DR-021·DR-030) 그대로이고 여기서 정하지 않는다.
import { useState } from "react";
import type { TgStatus } from "../types";
import type { CheckupGuideItem } from "../screens/Checkup";
import { ICONS } from "./vizIcons";
import { useReveal } from "./motion";
import "./viz2.css";

export function GuideStepper({ guides }: { guides: CheckupGuideItem[] }) {
  const [i, setI] = useState(0);
  const g = guides[i];
  return (
    <div>
      <div className="pills" role="tablist" aria-label="결과지 조회 서비스" style={{ marginBottom: 6 }}>
        {guides.map((x, k) => (
          <button key={x.title} role="tab" aria-selected={k === i} className={`pill ${k === i ? "on" : ""}`} onClick={() => setI(k)}>{x.title.replace(/\s*\(.*\)$/, "")}</button>
        ))}
      </div>
      <p className="sub" style={{ margin: "0 0 8px", fontSize: 12 }}>{g.title} · {g.note}</p>
      <ol className="g-steps" key={g.title}>
        {g.steps.map((t, k) => (
          <li key={t} style={{ animationDelay: `${k * 90}ms` }}>
            <span className="g-dot">{ICONS[g.icons[k] ?? "menu"]}<i>{k + 1}</i></span>
            <span className="g-text">{t}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** 결과지에서 볼 칸: 이름 없는 가상 양식에 읽는 칸 5개만 강조하고, 무엇을 보면 되는지 칸 오른쪽에 적는다 (값은 없음). */
const HINT_ROWS: { label: string; look?: string }[] = [
  { label: "검진일", look: "검사일 (날짜)" },
  { label: "허리둘레", look: "cm" },
  { label: "혈압", look: "위/아래 두 숫자" },
  { label: "공복혈당" },
  { label: "총콜레스테롤" },
  { label: "중성지방", look: "400 미만인지" },
  { label: "LDL 콜레스테롤", look: "mg/dL 숫자" },
];

export function ResultSheetHint() {
  const on = useReveal([]);
  const top = 50, h = 24;
  return (
    <svg viewBox="0 0 320 236" className={`sample-sheet hint ${on ? "on" : ""}`} role="img"
      aria-label="결과지에서 볼 칸: 검사일, 허리둘레, 혈압 두 숫자, 중성지방 400 미만인지, LDL 콜레스테롤 숫자. 이름 칸은 보지 않아요.">
      <rect x="6" y="6" width="308" height="224" rx="10" fill="var(--card)" stroke="var(--line)" />
      <text x="20" y="30" fontSize="11" fill="var(--muted)">성명</text>
      <rect x="56" y="19" width="64" height="15" rx="3" fill="var(--line)" />
      <text x="88" y="30" fontSize="9" textAnchor="middle" fill="var(--muted)">안 봐도 돼요</text>
      {HINT_ROWS.map((r, i) => {
        const y = top + i * h;
        return (
          <g key={r.label} style={{ transitionDelay: `${i * 70}ms` }} className="row">
            {r.look && <rect className="read" x="14" y={y - 13} width="292" height="20" rx="4" />}
            <text x="22" y={y + 1} fontSize="11.5" fill={r.look ? "var(--ink)" : "var(--muted)"} fontWeight={r.look ? 700 : 400}>{r.label}</text>
            {r.look
              ? <text x="296" y={y + 1} fontSize="11" textAnchor="end" fill="var(--accent)">{r.look}</text>
              : <rect x="236" y={y - 6} width="60" height="6" rx="3" fill="var(--line)" />}
          </g>
        );
      })}
      <text x="20" y="220" fontSize="10" fill="var(--muted)">칸 이름은 기관마다 조금 달라요. 강조한 다섯 칸만 보면 돼요.</text>
    </svg>
  );
}

/** 검진 입력 첫 화면 맨 위: 읽는 것과 안 읽는 것 (결과지 처리 동의 문구와 같은 범위, REQ-ASMT-008) */
const READ = ["LDL 콜레스테롤", "중성지방", "허리둘레", "혈압", "검사일"];
const SKIP = ["이름", "주민번호", "주소", "병원 정보"];
export function ReadScope() {
  return (
    <div className="read-scope" role="group" aria-label="결과지에서 읽는 것과 읽지 않는 것">
      <div className="rs-row"><span className="rs-k">읽어요</span>
        <ul>{READ.map((t) => <li key={t} className="rs-chip on">{t}</li>)}</ul></div>
      <div className="rs-row"><span className="rs-k">안 읽어요</span>
        <ul>{SKIP.map((t) => <li key={t} className="rs-chip off">{t}</li>)}</ul></div>
    </div>
  );
}

/** 선택 카드 아래 작은 단계 흐름 (예: 올리기 → 자동 인식 → 확인) */
export function ChoiceSteps({ steps }: { steps: string[] }) {
  return (
    <span className="choice-steps" aria-label={`순서: ${steps.join(", ")}`}>
      {steps.map((t, i) => <span key={t} className="cs-step">{i > 0 && <i aria-hidden="true">→</i>}{t}</span>)}
    </span>
  );
}

const TG_PATH: { v: TgStatus; label: string; out: string }[] = [
  { v: "LT_400", label: "400 미만", out: "다른 조건도 맞으면 교육용 연구 계산에 써요" },
  { v: "GE_400", label: "400 이상", out: "연구 계산은 하지 않고, 진료 상담을 안내해요" },
  { v: "UNKNOWN", label: "미확인", out: "저장은 돼요. 연구 계산은 400 미만 확인 뒤에 해요" },
];

export function TgPath({ value }: { value: TgStatus }) {
  return (
    <div className="tg-path" aria-live="polite">
      <svg className="tg-fork" viewBox="0 0 300 18" preserveAspectRatio="none" aria-hidden="true">
        <path d="M150 0v6M50 18V12q0-6 6-6h188q6 0 6 6v6M150 6v12" fill="none" stroke="var(--line)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="tg-cols">
        {TG_PATH.map((x) => (
          <div key={x.v} className={`tg-col ${value === x.v ? "on" : ""}`}>
            <b>{x.label}</b>
            <span>{x.out}</span>
          </div>
        ))}
      </div>
      <p className="sub" style={{ margin: "6px 0 0", fontSize: 11.5 }}>어느 쪽이든 챌린지와 기록은 그대로 쓸 수 있어요.</p>
    </div>
  );
}
