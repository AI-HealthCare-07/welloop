// 검진 결과 입력 시각화 (2026-12-10 인터페이스 개선 2단계, REQ-ASMT-010·IN-032).
// - GuideStepper: 서비스별 접힌 글 목록 대신 서비스를 고르면 단계를 아이콘과 선으로 보여 준다. 단계 문구는 그대로다.
// - ResultSheetHint: 결과지에서 볼 세 가지(LDL·중성지방·검사일)를 가짜 결과지 그림에 표시한다. 그림 속 숫자는 없다.
// - TgPath: 같은 검사의 중성지방 선택지가 각각 어떻게 이어지는지 보여 준다. 판정은 기존 분기 규칙(DR-021·DR-030) 그대로이고 여기서 정하지 않는다.
import { useState } from "react";
import type { TgStatus } from "../types";
import type { CheckupGuideItem } from "../screens/Checkup";
import { ICONS, type IconKey } from "./vizIcons";
import "./viz2.css";

function stepIcons(g: CheckupGuideItem): IconKey[] {
  // PDF를 받을 수 없는 서비스는 "확인 → 직접 입력"으로 끝난다
  return g.note.includes("PDF 받기 가능") ? ["login", "menu", "pdf", "upload"] : ["login", "menu", "look", "type"];
}

export function GuideStepper({ guides }: { guides: CheckupGuideItem[] }) {
  const [i, setI] = useState(0);
  const g = guides[i];
  const icons = stepIcons(g);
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
            <span className="g-dot">{ICONS[icons[k] ?? "menu"]}<i>{k + 1}</i></span>
            <span className="g-text">{t}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function ResultSheetHint() {
  return (
    <div className="sheet-hint">
      <svg viewBox="0 0 120 92" width="120" height="92" aria-hidden="true">
        <rect x="4" y="2" width="84" height="88" rx="4" fill="var(--card)" stroke="var(--line)" />
        <rect x="12" y="10" width="40" height="5" rx="2" fill="var(--line)" />
        {[24, 34, 44, 54, 64, 74].map((y) => <rect key={y} x="12" y={y} width="68" height="4" rx="2" fill="var(--line)" opacity=".6" />)}
        <rect x="9" y="20" width="74" height="12" rx="3" fill="none" stroke="var(--accent)" strokeWidth="1.6" />
        <rect x="9" y="40" width="74" height="12" rx="3" fill="none" stroke="var(--accent)" strokeWidth="1.6" />
        <rect x="9" y="60" width="74" height="12" rx="3" fill="none" stroke="var(--accent)" strokeWidth="1.6" />
        <path d="M83 26h10M83 46h10M83 66h10" stroke="var(--accent)" strokeWidth="1.2" />
        <circle cx="100" cy="26" r="7" fill="var(--accent-soft)" /><text x="100" y="29" textAnchor="middle" fontSize="8" fill="var(--accent)">1</text>
        <circle cx="100" cy="46" r="7" fill="var(--accent-soft)" /><text x="100" y="49" textAnchor="middle" fontSize="8" fill="var(--accent)">2</text>
        <circle cx="100" cy="66" r="7" fill="var(--accent-soft)" /><text x="100" y="69" textAnchor="middle" fontSize="8" fill="var(--accent)">3</text>
      </svg>
      <ol className="sheet-list">
        <li><b>LDL 콜레스테롤</b> · mg/dL 단위 숫자</li>
        <li><b>같은 검사의 중성지방</b> · 400 미만인지</li>
        <li><b>검사일</b></li>
      </ol>
    </div>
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
