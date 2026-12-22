// 서버 상태 다시 불러오기(hydrate)에서 건강정보 동의·혈압 안전 제한을 정하는 규칙 (SR-035, SR-036, REQ-AUTH-005).
// - 동의 조회 실패는 동의 철회가 아니다. 같은 계정이면 마지막으로 확인한 동의 상태를 "확인 못 함(stale)"으로 보여 준다.
//   이 값은 화면 표시용일 뿐 새 건강정보 수집·이용 권한이 아니다: 동의를 모르는 동안 건강정보 조회를 새로 하지 않고,
//   저장·조회 허용은 서버가 정한다.
// - 안전 제한 조회 실패는 제한 없음이 아니다. 같은 계정이면 마지막으로 확인한 제한을 유지(stale)하고,
//   이전 상태가 없으면 "미확인(unknown)"으로 둔다.
// - 이전 상태는 같은 계정(userId)일 때만 쓴다. 실제 동의 철회가 확인되면 마지막 확인 상태도 철회(제한 없음)로 바꾼다.
// 확인: node scripts/check_hydrate_safety.mjs

/** ok: 이번에 서버에서 확인. stale: 확인 못 해 같은 계정의 마지막 확인 상태. unknown: 확인 못 했고 이전 상태도 없음 */
export type CheckStatus = "ok" | "stale" | "unknown";

export type Fetched<T> = { ok: true; value: T } | { ok: false };

export type KnownConsent = { userId: number; health: boolean };
export type KnownHold<H, B> = { userId: number; hold: H | null; bpHold: B | null };

export type ConsentDecision = {
  /** 화면에 보여 줄 건강정보 동의 여부 */
  health: boolean;
  status: CheckStatus;
  /** 건강정보 목록(문진·검진·판정·기록)을 이번에 서버에서 새로 받을지 — 서버에서 동의가 확인될 때만 */
  fetchHealthData: boolean;
  /** 안전 제한을 조회할지 — 철회가 확인된 경우(서버가 경보까지 파기)만 건너뛴다 */
  fetchHold: boolean;
};

export function decideConsent(fetched: Fetched<boolean>, known: KnownConsent | null, userId: number): ConsentDecision {
  if (fetched.ok) return { health: fetched.value, status: "ok", fetchHealthData: fetched.value, fetchHold: fetched.value };
  if (known && known.userId === userId) return { health: known.health, status: "stale", fetchHealthData: false, fetchHold: true };
  return { health: false, status: "unknown", fetchHealthData: false, fetchHold: true };
}

export type HoldDecision<H, B> = { hold: H | null; bpHold: B | null; status: CheckStatus };

/**
 * fetched: 안전 제한 조회 결과. null이면 조회하지 않음(동의 철회 확인 → 서버가 제한까지 파기, 제한 없음 확인).
 * toBpHold: 서버 응답 → 화면 제한 상태.
 * superseded: 이 조회를 시작한 뒤 혈압 저장·정정·제한 해제 응답으로 더 새 제한 상태를 받았는지.
 *   그러면 먼저 시작한 조회 결과(성공이든 실패든)로 되돌리지 않고 그 최신 상태(known)를 쓴다.
 */
export function decideHold<H, B>(fetched: Fetched<H> | null, known: KnownHold<H, B> | null, userId: number, toBpHold: (h: H) => B | null, superseded = false): HoldDecision<H, B> {
  if (fetched === null) return { hold: null, bpHold: null, status: "ok" };
  if (superseded && known && known.userId === userId) return { hold: known.hold, bpHold: known.bpHold, status: "ok" };
  if (fetched.ok) return { hold: fetched.value, bpHold: toBpHold(fetched.value), status: "ok" };
  if (known && known.userId === userId) return { hold: known.hold, bpHold: known.bpHold, status: "stale" };
  return { hold: null, bpHold: null, status: "unknown" };
}

/**
 * 비동기 조회 결과를 반영해도 되는지 판단한다 (로그아웃·계정 전환·동의 철회 뒤 이전 결과 버리기).
 * - bump(): 세션이 바뀌거나 철회로 건강정보를 비울 때. 그 전에 시작된 조회는 모두 무효.
 * - beginLoad(): 전체 불러오기 시작. 더 새 불러오기가 시작되면 이전 불러오기는 무효.
 * - begin(): 부분 조회 시작(세션만 본다).
 * - markHold(): 저장·정정·제한 해제 응답으로 최신 제한 상태를 받았을 때. holdTicket()으로 시작한 제한 조회는 그보다 오래된 것.
 */
export function createSessionGuard() {
  let gen = 0;
  let seq = 0;
  let holdVer = 0;
  return {
    bump() { gen++; },
    begin() { const g = gen; return () => g === gen; },
    beginLoad() { const g = gen; const s = ++seq; return () => g === gen && s === seq; },
    markHold() { holdVer++; },
    /** 반환 함수가 true면 그사이 더 새 제한 상태를 받았다 */
    holdTicket() { const v = holdVer; return () => v !== holdVer; },
  };
}

/**
 * 서버 응답으로 건강정보 미동의가 확인됐는데, 이 기기가 알던 마지막 상태는 미동의가 아니었는지
 * (다른 기기에서 철회 등). 그러면 그 전에 시작된 요청 결과로 건강정보가 되살아나지 않게 세션을 끊는다(guard.bump).
 */
export function newlyWithdrawn(cd: ConsentDecision, prev: KnownConsent | null, userId: number): boolean {
  if (cd.status !== "ok" || cd.health) return false;
  return !(prev && prev.userId === userId && !prev.health);
}

type RejectedAlert = { alert_type: string; restricts_challenge?: boolean } | null | undefined;
type HoldDtoLike = { held: boolean; reason: "HIGH" | "LOW" | "EMERGENCY" | null; since: string | null; hold_physical_challenges: boolean; hold_all_challenges: boolean };

/**
 * 혈압 저장·정정이 거부됐지만 서버가 응급 안내(EMERGENCY_119)를 남긴 경우의 제한 상태.
 * 거부 응답에는 safety_hold가 없으므로, 서버 규칙(EMERGENCY_119 → EMERGENCY 제한, 모든 챌린지 멈춤)대로 만든다.
 * 이미 응급 제한이면 그 시작 시각을 유지한다. 응급 안내가 아니면 null(제한 상태를 바꾸지 않음).
 */
export function emergencyHoldFromRejection<H extends HoldDtoLike>(alert: RejectedAlert, prev: H | null, nowIso: string): HoldDtoLike | null {
  // 서버 규칙: EMERGENCY_119는 출처와 상관없이 응급 제한. 서버가 제한하지 않는다고 명시한 경우만 제외
  if (!alert || alert.alert_type !== "EMERGENCY_119" || alert.restricts_challenge === false) return null;
  const since = prev?.held && prev.reason === "EMERGENCY" && prev.since ? prev.since : nowIso;
  return { held: true, reason: "EMERGENCY", since, hold_physical_challenges: true, hold_all_challenges: true };
}

/**
 * 서버에 아직 남기지 못한 응급 제한(logic/pendingEmergency.ts)이 있으면, 서버가 "제한 없음"이나 더 약한 제한이라고 답해도 응급 제한을 유지한다.
 * 서버는 그 증상을 모르기 때문이다. 서버가 이미 응급 제한이면 서버 값을 그대로 쓴다.
 */
export function keepPendingEmergency<H extends HoldDtoLike>(hold: H | null, pending: { since: string } | null): H | HoldDtoLike | null {
  if (!pending || (hold?.held && hold.reason === "EMERGENCY")) return hold;
  return { held: true, reason: "EMERGENCY", since: pending.since, hold_physical_challenges: true, hold_all_challenges: true };
}
