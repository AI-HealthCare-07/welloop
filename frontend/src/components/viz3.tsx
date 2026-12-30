// 시각화 3단계 (2026-12-10 인터페이스 개선). 글로 설명하던 규칙·흐름을 그림으로 보여 준다.
// 규칙·판정·저장은 각 화면의 기존 로직 그대로이고, 여기서는 받은 값만 그린다.
import type { ReactNode } from "react";
import { Ico, ICONS } from "./vizIcons";
import { useReveal } from "./motion";
import "./viz3.css";

const chart = <Ico><path d="M4 19h16" /><path d="M6 15l4-4 3 3 5-6" /><circle cx="18" cy="8" r="1.2" fill="currentColor" /></Ico>;
const pause = <Ico><circle cx="12" cy="12" r="9" /><path d="M10 9v6M14 9v6" /></Ico>;
const redo = <Ico><path d="M5 12a7 7 0 1 0 2-5" /><path d="M5 4v4h4" /><path d="M12 9v3l2 1.5" /></Ico>;
const doctor = <Ico><circle cx="12" cy="7" r="3.5" /><path d="M5 21v-2a7 7 0 0 1 14 0v2" /><path d="M12 14v4M10 16h4" /></Ico>;
const unlock = <Ico><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 7.5-2" /></Ico>;

function Flow({ steps, current = 0, label, note }: { steps: { icon: ReactNode; text: string }[]; current?: number; label: string; note?: string }) {
  const on = useReveal([]);
  return (
    <>
    <ol className={`v3-flow ${on ? "on" : ""}`} aria-label={label}>
      {steps.map((s, i) => (
        <li key={s.text} className={i === current ? "cur" : ""} style={{ transitionDelay: `${i * 90}ms` }}>
          <span className="v3-flow-ico">{s.icon}</span>
          <span className="v3-flow-text">{s.text}</span>
        </li>
      ))}
    </ol>
    {note && <p className="v3-flow-note">{note}</p>}
    </>
  );
}

/** 오늘 화면: 검사 결과를 넣으면 무엇을 볼 수 있는지 3단계 */
export function CheckupSteps() {
  return <Flow label="검사 결과 넣는 순서" steps={[
    { icon: ICONS.pdf, text: "결과지 사진·PDF 또는 직접 입력" },
    { icon: ICONS.type, text: "LDL 콜레스테롤과 검사일 확인" },
    { icon: chart, text: "내 검사 결과로 모아 보기" },
  ]} />;
}

/**
 * 챌린지 혈압 제한 카드: 어떻게 다시 열리는지 (SR-035 #148, ERD #149).
 * 비응급 제한은 다시 잰 값이 제한하는 구간(매우 높은 혈압·저혈압)을 벗어나면 풀린다 (챌린지 설계서 v0.3 4.3·8장, #152).
 * 일반 범위면 그냥 풀리고, 높은 혈압·일반 고혈압이면 풀리면서 무리한 활동 자제 안내가 붙는다. 의료진 확인은 응급 의심일 때의 재개 조건.
 * 실천 독려는 해제 다음 날부터 다시 온다.
 */
export function HoldFlow({ emergency }: { emergency: boolean }) {
  return <Flow label="다시 시작하는 방법" current={0} note="실천 독려 알림은 풀린 다음 날부터 다시 와요." steps={emergency ? [
    { icon: pause, text: "지금은 쉬는 중" },
    { icon: doctor, text: "의료진이 다시 해도 된다고 안내" },
    { icon: unlock, text: "아래 버튼으로 다시 시작" },
  ] : [
    { icon: pause, text: "지금은 쉬는 중" },
    { icon: redo, text: "1~2분 쉬고 '다시 잰 값'으로 기록" },
    { icon: unlock, text: "다시 잰 값이 매우 높은 혈압·저혈압을 벗어나면 다시 열려요" },
  ]} />;
}

function Ring({ value, max, label, sub }: { value: number; max: number; label: string; sub: string }) {
  const on = useReveal([value]);
  const r = 22, c = 2 * Math.PI * r;
  const frac = on ? Math.min(value / max, 1) : 0;
  return (
    <div className="v3-ring">
      <svg viewBox="0 0 56 56" width="56" height="56" aria-hidden="true">
        <circle cx="28" cy="28" r={r} fill="none" stroke="var(--line)" strokeWidth="6" />
        <circle cx="28" cy="28" r={r} fill="none" stroke="#c98a2b" strokeWidth="6" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - frac)} transform="rotate(-90 28 28)" className="v3-ring-arc" />
        <circle cx="28" cy="28" r="7" fill="#e8b25a" opacity=".9" />
      </svg>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontWeight: 700, fontSize: "var(--fs-xs)" }}>{label}</div>
        <div className="sub" style={{ margin: 0, fontSize: "var(--fs-xs)" }}>{sub}</div>
      </div>
    </div>
  );
}

/** 금연 출석부: 개근 5일·정근 100일마다 받는 호박색 구슬까지 남은 날 (규칙 문장은 화면에 그대로 둔다) */
export function NextMarble({ streak, total }: { streak: number; total: number }) {
  // 5·100의 배수에 막 닿은 날은 비어 보이지 않게 꽉 찬 고리로 "구슬 받았어요"를 보여 준다
  const s = streak % 5, t = total % 100;
  const sGot = streak > 0 && s === 0, tGot = total > 0 && t === 0;
  return (
    <div className="v3-rings" aria-label="다음 호박색 구슬까지">
      <Ring value={sGot ? 5 : s} max={5} label={sGot ? "개근 5/5" : `개근 ${s}/5`} sub={sGot ? "호박색 구슬 받았어요" : `다음 구슬까지 ${5 - s}일`} />
      <Ring value={tGot ? 100 : t} max={100} label={tGot ? "정근 100/100" : `정근 ${t}/100`} sub={tGot ? "호박색 구슬 받았어요" : `다음 구슬까지 ${100 - t}일`} />
    </div>
  );
}

/** 운동 직접 입력: ACT-11 유산소(WEEKLY_TOTAL)만 10분 이상이 주간 시간에 더해진다. 추가 운동을 재촉하지 않고 기준만 보여 준다. */
export function TenMinBar({ minutes }: { minutes: number }) {
  const max = 30, goal = 10;
  const ok = minutes >= goal;
  const pct = (Math.min(minutes, max) / max) * 100;
  return (
    <div className="v3-ten" aria-live="polite">
      <div className="v3-ten-track">
        <span className={`v3-ten-fill ${ok ? "ok" : ""}`} style={{ width: `${pct}%` }} />
        <span className="v3-ten-goal" style={{ left: `${(goal / max) * 100}%` }} />
      </div>
      <div className="v3-ten-label">
        <span style={{ left: `${(goal / max) * 100}%` }}>10분</span>
      </div>
      <p className="sub" style={{ margin: "2px 0 0", fontSize: "var(--fs-xs)" }}>
        {ok ? `✓ ${minutes}분 · 주간 운동 시간에 더해져요` : "10분 이상 한 유산소 운동이 주간 운동 시간에 더해져요"}
      </p>
    </div>
  );
}

/** 건강정보 동의 철회: 지워지는 것과 남는 것 */
export function LossKeep({ lost, kept }: { lost: string[]; kept: string[] }) {
  return (
    <div className="v3-lk">
      <div className="v3-lk-col lost">
        <b>🗑 바로 지워져요</b>
        <ul>{lost.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
      <div className="v3-lk-col kept">
        <b>✓ 그대로 남아요</b>
        <ul>{kept.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
    </div>
  );
}
