// 검진 입력 화면 — 50·60대가 보기 쉽게 (2026-12-10 멘토링: 글자 크게, 그림 크게, 단계는 움직임으로).
// - 방법 고르기: 큰 그림 + 큰 제목 + 짧은 한 줄 + 순서대로 켜지는 단계 표시(움직임 줄이기 설정이면 멈춤).
// - 맨 위 3단계 막대: 방법 고르기 → 값 확인 → 저장. 지금 어디쯤인지 보여 준다.
// 흐름·검증·저장 로직은 Checkup.tsx 그대로이고, 여기서는 보이는 모양만 맡는다.
import type { KeyboardEvent, ReactNode } from "react";
import "./checkupBig.css";

const S = { fill: "none", stroke: "currentColor", strokeWidth: 2.4, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };

export const ART: Record<"photo" | "pdf" | "type" | "sample", ReactNode> = {
  photo: (
    <svg viewBox="0 0 64 64" aria-hidden="true">
      <rect x="18" y="6" width="28" height="52" rx="5" {...S} />
      <rect x="23" y="16" width="18" height="22" rx="2" className="ck-art-fill" />
      <path d="M26 22h12M26 27h12M26 32h8" {...S} strokeWidth={1.8} />
      <circle cx="32" cy="48" r="4" {...S} />
      <path className="ck-art-flash" d="M50 12l4-4M52 20h5M50 28l4 4" {...S} strokeWidth={2} />
    </svg>
  ),
  pdf: (
    <svg viewBox="0 0 64 64" aria-hidden="true">
      <path d="M16 6h22l12 12v40H16z" {...S} />
      <path d="M38 6v12h12" {...S} />
      <rect x="20" y="28" width="26" height="12" rx="2" className="ck-art-fill" />
      <text x="33" y="37.5" textAnchor="middle" fontSize="9" fontWeight="800" fill="currentColor">PDF</text>
      <path className="ck-art-up" d="M33 54V45M29 49l4-4 4 4" {...S} strokeWidth={2} />
    </svg>
  ),
  type: (
    <svg viewBox="0 0 64 64" aria-hidden="true">
      <rect x="6" y="18" width="52" height="30" rx="5" {...S} />
      {[0, 1, 2, 3, 4].map((i) => <rect key={i} x={12 + i * 9} y="24" width="6" height="6" rx="1.5" className="ck-art-fill" />)}
      {[0, 1, 2, 3, 4].map((i) => <rect key={`b${i}`} x={12 + i * 9} y="33" width="6" height="6" rx="1.5" className="ck-art-fill" />)}
      <path d="M22 43h20" {...S} />
      <path className="ck-art-cursor" d="M32 6v8" {...S} />
    </svg>
  ),
  sample: (
    <svg viewBox="0 0 64 64" aria-hidden="true">
      <path d="M12 6h28l10 10v42H12z" {...S} />
      <path d="M18 20h16M18 27h22M18 34h14" {...S} strokeWidth={1.8} />
      <circle cx="40" cy="42" r="9" className="ck-art-fill" />
      <circle cx="40" cy="42" r="9" {...S} />
      <path d="M47 49l7 7" {...S} strokeWidth={3} />
    </svg>
  ),
};

/** 순서대로 하나씩 켜지는 단계 (예: 찍기 → 자동 인식 → 확인) */
export function LoopSteps({ steps }: { steps: string[] }) {
  const per = 1.1; // 단계당 초
  return (
    <ol className="ck-steps" aria-label={`순서: ${steps.join(", ")}`}>
      {steps.map((t, i) => (
        <li key={t} style={{ animationName: `ck-step-${Math.min(Math.max(steps.length, 2), 4)}`, animationDuration: `${per * steps.length}s`, animationDelay: `${per * i}s` }}>
          <b>{i + 1}</b><span>{t}</span>
        </li>
      ))}
    </ol>
  );
}

/** 방법 카드 본문. 감싸는 요소(button·label)는 화면이 정한다 (파일 올리기는 label+input) */

/** 파일 올리기 카드(label+숨긴 input)를 키보드로도 고를 수 있게: Tab으로 오고 Enter·Space로 파일 고르기를 연다 */
export const fileCardKeys = {
  tabIndex: 0,
  role: "button",
  onKeyDown: (e: KeyboardEvent<HTMLLabelElement>) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.querySelector("input")?.click(); }
  },
};
export function MethodBody({ art, title, desc, steps, badge }: { art: ReactNode; title: string; desc: string; steps: string[]; badge?: string }) {
  return (
    <>
      <span className="ck-art">{art}</span>
      <span className="ck-main">
        <span className="ck-title">{title}{badge && <em>{badge}</em>}</span>
        <span className="ck-desc">{desc}</span>
        <LoopSteps steps={steps} />
      </span>
      <span className="ck-go" aria-hidden="true">›</span>
    </>
  );
}

const STAGES = ["방법 고르기", "값 확인", "저장"];
/** 맨 위 3단계 막대. at=3이면 저장까지 마친 상태(세 칸 모두 ✓) */
export function StageBar({ at }: { at: 0 | 1 | 2 | 3 }) {
  return (
    <ol className="ck-stage" aria-label={at > 2 ? "검진 결과 넣기를 모두 마쳤어요" : `검진 결과 넣기 ${STAGES.length}단계 중 ${at + 1}단계: ${STAGES[at]}`}>
      {STAGES.map((t, i) => (
        <li key={t} className={i < at ? "done" : i === at ? "cur" : ""}>
          <b>{i < at ? "✓" : i + 1}</b><span>{t}</span>
        </li>
      ))}
    </ol>
  );
}
