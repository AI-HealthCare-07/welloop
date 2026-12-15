// 휴대폰 움직임 센서로 집 운동 횟수를 센다 (챌린지 설계서 v0.3 5.2.2).
// - 제자리 걷기(ACT-11)·의자에 앉았다 일어나기(ACT-12)는 바지 주머니, 앉아서 팔 들기(ACT-13)는 손에 쥔 휴대폰(한 손이나 두 손).
// - 시작할 때 잡은 자세 하나를 기준으로 쓰지 않는다. 휴대폰이 주머니 안에서 돌아가면 기준이 틀어진다
//   (아이폰 실측 2026-12-14: 고정 기준은 10회 중 1회만 셈).
// - 대신 "직전 쉬는 자세"(rest: 서 있음·발 내림·팔 내림)에서 얼마나 기울었다가 얼마나 되돌아왔는지로 센다.
// - 센 횟수는 화면 재미용이다. 달성은 1분 타이머로만 정한다 (REQ-CHAL-005).

export type Vec3 = [number, number, number];
export type MotionCode = "ACT-11" | "ACT-12" | "ACT-13";

const SHARED = {
  /** 기운 만큼의 이 비율 넘게 되돌아오면 1회 */
  backRatio: 0.6,
  /** 되돌아옴 최소 각도(°) */
  backMinDeg: 10,
  /** 최근 센 동작 중 가장 큰 값의 이 비율보다 작으면 안 센다 (앉기 전 몸 숙이기 등) */
  smallRatio: 0.5,
  /** 안 센 작은 움직임이 나올 때마다 위 기준을 이만큼 낮춘다 (지쳐서 동작이 작아져도 다시 세도록) */
  smallDecay: 0.85,
  /** 중력 성분을 거르는 저역 통과 비율 */
  smoothing: 0.15,
} as const;

export type MotionRule = typeof SHARED & {
  /** 직전 쉬는 자세에서 이만큼(°) 넘게 기울면 동작 시작 */
  riseDeg: number;
  /** 이보다 짧은 흔들림은 무시 (ms) */
  minDownMs: number;
};

/** 동작마다 다른 값 (아이폰 실측 2026-12-14·15, 설계서 5.2.2 표) */
export const MOTION_RULES: Record<MotionCode, MotionRule> = {
  // 주머니 쪽 다리를 들 때마다. 다리를 낮게 들면 21–29°라 20°. 걸음이 빨라 짧은 동작도 센다
  "ACT-11": { ...SHARED, riseDeg: 20, minDownMs: 250 },
  // 앉을 때 49–63°
  "ACT-12": { ...SHARED, riseDeg: 30, minDownMs: 500 },
  // 무릎 위 → 어깨 높이에서 107–176°
  "ACT-13": { ...SHARED, riseDeg: 40, minDownMs: 500 },
};

export type CounterEvent =
  | { kind: "rep"; peakDeg: number }
  | { kind: "small"; peakDeg: number };

export function angleDeg(a: Vec3, b: Vec3): number {
  const dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const n = Math.hypot(...a) * Math.hypot(...b) || 1;
  return (Math.acos(Math.max(-1, Math.min(1, dot / n))) * 180) / Math.PI;
}

/** 센서 값(accelerationIncludingGravity)을 하나씩 넣으면 1회를 셀 때 이벤트를 돌려준다 */
export function createMotionCounter(rule: MotionRule) {
  let g: Vec3 | null = null;
  let rest: Vec3 | null = null;
  let far: Vec3 | null = null; // 동작 중 가장 멀리 간 자세
  let moving = false;
  let movedAt = 0;
  let peak = 0;
  let recent: number[] = [];

  const minRise = () => Math.max(rule.riseDeg, recent.length ? Math.max(...recent) * rule.smallRatio : 0);

  return {
    /** 지금 자세를 "쉬는 자세"로 잡는다 (5초 준비가 끝날 때 호출) */
    resetRest() {
      rest = g ? [...g] as Vec3 : null;
      far = null; moving = false; peak = 0; recent = [];
    },
    push(raw: Vec3, now: number): CounterEvent | null {
      g = g ? (g.map((x, i) => x * (1 - rule.smoothing) + raw[i] * rule.smoothing) as Vec3) : [...raw];
      if (!rest) { rest = [...g] as Vec3; return null; }
      const tilt = angleDeg(g, rest);
      if (!moving) {
        // 지난 동작 자세에서 더 멀어지는 쪽(= 더 확실히 쉬는 쪽)으로 가면 쉬는 자세를 따라간다
        if (far && angleDeg(g, far) > angleDeg(rest, far)) rest = [...g] as Vec3;
        if (tilt >= rule.riseDeg) { moving = true; movedAt = now; far = [...g] as Vec3; peak = tilt; }
        return null;
      }
      if (tilt > peak) { peak = tilt; far = [...g] as Vec3; }
      const back = angleDeg(g, far!);
      if (back < Math.max(rule.backMinDeg, peak * rule.backRatio)) return null;
      moving = false;
      rest = [...g] as Vec3;
      if (now - movedAt <= rule.minDownMs) return null;
      if (peak < minRise()) {
        recent = recent.map((x) => x * rule.smallDecay);
        return { kind: "small", peakDeg: Math.round(peak) };
      }
      recent = [...recent, peak].slice(-3);
      return { kind: "rep", peakDeg: Math.round(peak) };
    },
  };
}
