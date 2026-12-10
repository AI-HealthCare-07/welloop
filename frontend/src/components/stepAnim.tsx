// 단계별 설명 애니메이션 (2026-12-10 인터페이스 개선). 긴 규칙 글 대신 장면 + 한 줄 설명을 차례로 보여 준다.
// - 장면은 SVG와 CSS 애니메이션만 쓴다(영상 파일·외부 서비스 없음). 문구가 바뀌면 여기서 바로 고친다.
// - 자동으로 넘어가고, 점을 눌러 원하는 장면으로 갈 수 있다. 일시정지 버튼이 있다.
// - 움직임 줄이기 설정이면 자동 넘김과 장면 움직임을 끄고, 버튼으로만 넘긴다.
import { useEffect, useState, type ReactNode } from "react";
import { prefersReducedMotion } from "./motion";

export interface Step { scene: ReactNode; caption: string }

export function StepAnim({ steps, label, ms = 3200 }: { steps: Step[]; label: string; ms?: number }) {
  const reduced = prefersReducedMotion();
  const [i, setI] = useState(0);
  const [playing, setPlaying] = useState(!reduced);
  useEffect(() => {
    if (!playing) return;
    const id = setTimeout(() => setI((n) => (n + 1) % steps.length), ms);
    return () => clearTimeout(id);
  }, [i, playing, ms, steps.length]);
  return (
    <div className="step-anim" role="group" aria-roledescription="단계별 설명" aria-label={label}>
      {/* key로 장면을 다시 붙여 CSS 애니메이션이 처음부터 돈다 */}
      <div className="step-scene" key={i} aria-hidden="true">{steps[i].scene}</div>
      <p className="step-cap" aria-live="polite"><b>{i + 1}/{steps.length}</b> {steps[i].caption}</p>
      <div className="step-ctl">
        {steps.map((s, n) => (
          <button key={n} type="button" className={`step-dot${n === i ? " on" : ""}`} aria-label={`${n + 1}번째 장면: ${s.caption}`} aria-current={n === i} onClick={() => { setI(n); setPlaying(false); }} />
        ))}
        <button type="button" className="link step-play" onClick={() => setPlaying(!playing)}>{playing ? "멈춤" : "재생"}</button>
      </div>
    </div>
  );
}
