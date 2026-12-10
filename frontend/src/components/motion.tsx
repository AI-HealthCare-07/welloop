// 시각화용 작은 움직임 도우미 (2026-12-10 인터페이스 개선 1단계).
// 원칙: 처음 보일 때와 값이 바뀔 때 한 번만 움직인다. 반복 애니메이션은 쓰지 않는다.
// 기기에서 '움직임 줄이기'(prefers-reduced-motion)를 켜면 바로 최종 모습을 보여 준다.
import { useEffect, useState } from "react";

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

/** 처음엔 false, 다음 프레임에 true. CSS transition으로 0 → 최종값을 그리게 한다. deps가 바뀌면 다시 0부터. */
export function useReveal(deps: unknown[] = []): boolean {
  const [on, setOn] = useState(prefersReducedMotion());
  useEffect(() => {
    if (prefersReducedMotion()) { setOn(true); return; }
    setOn(false);
    // 두 프레임 뒤에 켜야 브라우저가 0 상태를 한 번 그린다
    let id2 = 0;
    const id1 = requestAnimationFrame(() => { id2 = requestAnimationFrame(() => setOn(true)); });
    return () => { cancelAnimationFrame(id1); cancelAnimationFrame(id2); };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return on;
}

/** 0에서 target까지 숫자를 올린다(ease-out). 화면 표시용이며 값 자체는 바꾸지 않는다. */
export function useCountUp(target: number, ms = 800): number {
  const [v, setV] = useState(prefersReducedMotion() ? target : 0);
  useEffect(() => {
    if (prefersReducedMotion()) { setV(target); return; }
    const start = performance.now();
    let id = 0;
    const tick = (now: number) => {
      const k = Math.min(1, (now - start) / ms);
      setV(target * (1 - Math.pow(1 - k, 3)));
      if (k < 1) id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [target, ms]);
  return v;
}
