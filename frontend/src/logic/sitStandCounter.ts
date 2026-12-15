// 주머니 속 휴대폰 움직임 센서로 "의자에 앉았다 일어나기" 횟수를 센다 (챌린지 설계서 v0.3 5.2.2, ACT-12).
// - 시작할 때 잡은 자세 하나를 기준으로 쓰지 않는다. 휴대폰이 주머니 안에서 돌아가면 기준이 틀어진다
//   (아이폰 실측 2026-12-14: 고정 기준은 10회 중 1회만 셈).
// - 대신 "직전에 서 있던 자세"(stand)에서 얼마나 기울었다가 얼마나 되돌아왔는지로 센다.
// - 센 횟수는 화면 재미용이다. 달성은 1분 타이머로만 정한다 (REQ-CHAL-005).

export type Vec3 = [number, number, number];

export const SIT_STAND_RULE = {
  /** 직전 서 있던 자세에서 이만큼(°) 넘게 기울면 "앉음" (실측 49–63°에 여유를 둔 값) */
  riseDeg: 30,
  /** 기운 만큼의 이 비율 넘게 되돌아오면 "일어남" */
  backRatio: 0.6,
  /** 되돌아옴 최소 각도(°) */
  backMinDeg: 10,
  /** 최근 센 동작 중 가장 큰 값의 이 비율보다 작으면 안 센다 (앉기 전 몸 숙이기 등) */
  smallRatio: 0.5,
  /** 안 센 작은 움직임이 나올 때마다 위 기준을 이만큼 낮춘다 (지쳐서 얕게 앉아도 다시 세도록) */
  smallDecay: 0.85,
  /** 이보다 짧게 앉았다 일어난 흔들림은 무시 (ms) */
  minDownMs: 500,
  /** 중력 성분을 거르는 저역 통과 비율 */
  smoothing: 0.15,
} as const;

export type CounterEvent =
  | { kind: "rep"; peakDeg: number }
  | { kind: "small"; peakDeg: number };

export function angleDeg(a: Vec3, b: Vec3): number {
  const dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const n = Math.hypot(...a) * Math.hypot(...b) || 1;
  return (Math.acos(Math.max(-1, Math.min(1, dot / n))) * 180) / Math.PI;
}

/** 센서 값(accelerationIncludingGravity)을 하나씩 넣으면 1회를 셀 때 이벤트를 돌려준다 */
export function createSitStandCounter(rule = SIT_STAND_RULE) {
  let g: Vec3 | null = null;
  let stand: Vec3 | null = null;
  let sit: Vec3 | null = null;
  let down = false;
  let downAt = 0;
  let peak = 0;
  let recent: number[] = [];

  const minRise = () => Math.max(rule.riseDeg, recent.length ? Math.max(...recent) * rule.smallRatio : 0);

  return {
    /** 지금 자세를 "서 있음"으로 잡는다 (주머니에 넣고 선 뒤 호출) */
    resetStanding() {
      stand = g ? [...g] as Vec3 : null;
      sit = null; down = false; peak = 0; recent = [];
    },
    push(raw: Vec3, now: number): CounterEvent | null {
      g = g ? (g.map((x, i) => x * (1 - rule.smoothing) + raw[i] * rule.smoothing) as Vec3) : [...raw];
      if (!stand) { stand = [...g] as Vec3; return null; }
      const tilt = angleDeg(g, stand);
      if (!down) {
        // 앉은 자세에서 더 멀어지는 쪽(= 더 똑바로 선 쪽)으로 가면 서 있는 자세를 따라간다
        if (sit && angleDeg(g, sit) > angleDeg(stand, sit)) stand = [...g] as Vec3;
        if (tilt >= rule.riseDeg) { down = true; downAt = now; sit = [...g] as Vec3; peak = tilt; }
        return null;
      }
      if (tilt > peak) { peak = tilt; sit = [...g] as Vec3; }
      const back = angleDeg(g, sit!);
      if (back < Math.max(rule.backMinDeg, peak * rule.backRatio)) return null;
      down = false;
      stand = [...g] as Vec3;
      if (now - downAt <= rule.minDownMs) return null;
      if (peak < minRise()) {
        recent = recent.map((x) => x * rule.smallDecay);
        return { kind: "small", peakDeg: Math.round(peak) };
      }
      recent = [...recent, peak].slice(-3);
      return { kind: "rep", peakDeg: Math.round(peak) };
    },
  };
}
