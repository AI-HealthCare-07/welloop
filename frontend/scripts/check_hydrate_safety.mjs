// 다시 불러오기(hydrate)의 동의·혈압 안전 제한 규칙(src/logic/hydrateSafety.ts)을 확인한다.
// - 동의 조회 실패 ≠ 철회, 안전 제한 조회 실패 ≠ 제한 없음, 이전 상태는 같은 계정일 때만
// - 실제 철회 뒤에는 다시 불러오기가 실패해도 이전 동의·건강정보·제한이 되살아나지 않는다
// - 로그아웃·계정 전환·철회 뒤 끝난 이전 조회 결과는 반영하지 않는다
// state/AppState.tsx hydrate·setConsent가 마지막 확인 상태(known)를 고치는 순서를 그대로 따라 한다.
// 실행: cd frontend && node scripts/check_hydrate_safety.mjs
import { build } from "esbuild";

const out = await build({ entryPoints: ["src/logic/hydrateSafety.ts"], bundle: true, format: "esm", platform: "node", write: false });
const { decideConsent, decideHold, createSessionGuard, newlyWithdrawn, emergencyHoldFromRejection, keepPendingEmergency } = await import("data:text/javascript;base64," + Buffer.from(out.outputFiles[0].text).toString("base64"));

let bad = 0;
function check(name, cond, detail) {
  if (!cond) { bad++; console.log("실패:", name, detail === undefined ? "" : JSON.stringify(detail)); } else console.log("통과:", name);
}
const ok = (value) => ({ ok: true, value });
const fail = { ok: false };
const toBp = (h) => (h && h.held ? { reason: h.reason } : null);
const HELD = { held: true, reason: "HIGH" };
const FREE = { held: false, reason: null };

/** AppState hydrate의 known 갱신 순서를 흉내 낸 작은 상태 기계 */
function app() {
  const st = { knownConsent: null, knownHold: null, screen: null, guard: createSessionGuard(), userId: null };
  st.hydrate = (userId, consentRes, holdRes, superseded = false) => {
    if (st.userId != null && st.userId !== userId) { st.guard.bump(); st.knownConsent = null; st.knownHold = null; } // 계정 전환
    st.userId = userId;
    const cd = decideConsent(consentRes, st.knownConsent, userId);
    const hold = cd.fetchHold ? holdRes : null; // 철회가 확인되면 제한 조회를 하지 않는다
    const hd = decideHold(hold, st.knownHold, userId, toBp, superseded);
    if (newlyWithdrawn(cd, st.knownConsent, userId)) st.guard.bump(); // AppState hydrate와 같은 순서
    if (cd.status === "ok") st.knownConsent = { userId, health: cd.health };
    if (hd.status === "ok") st.knownHold = { userId, hold: hd.hold, bpHold: hd.bpHold };
    st.screen = { cd, hd };
    return st.screen;
  };
  /** AppState applyServerHold: 저장·정정·해제 응답의 safety_hold. alive가 false면(세션 바뀜) 반영 안 함 */
  st.applyServerHold = (dto, alive) => {
    if (!alive() || st.userId == null) return false;
    st.knownHold = { userId: st.userId, hold: dto, bpHold: toBp(dto) };
    st.guard.markHold();
    return true;
  };
  st.withdraw = (userId) => { // setConsent(HEALTH_DATA, false) 성공 직후
    st.guard.bump();
    st.knownConsent = { userId, health: false };
    st.knownHold = { userId, hold: null, bpHold: null };
  };
  st.logout = () => { st.guard.bump(); st.knownConsent = null; st.knownHold = null; st.userId = null; };
  return st;
}

// 1) 정상: 동의 + 제한 있음
{
  const a = app();
  const { cd, hd } = a.hydrate(1, ok(true), ok(HELD));
  check("정상 동의·제한 확인", cd.status === "ok" && cd.health && cd.fetchHealthData && hd.status === "ok" && hd.bpHold?.reason === "HIGH", { cd, hd });
}

// 2) 같은 계정: 동의 조회 실패 → 철회로 보지 않고 마지막 확인 상태, 제한은 서버에서 다시 조회
{
  const a = app();
  a.hydrate(1, ok(true), ok(HELD));
  const { cd, hd } = a.hydrate(1, fail, ok(HELD));
  check("동의 조회 실패: 마지막 확인 상태(stale)·건강정보 새 조회 안 함·제한은 서버 값", cd.status === "stale" && cd.health === true && !cd.fetchHealthData && cd.fetchHold && hd.status === "ok" && hd.bpHold?.reason === "HIGH", { cd, hd });
  const both = a.hydrate(1, fail, fail);
  check("동의·제한 둘 다 실패: 제한 유지(stale)", both.cd.status === "stale" && both.hd.status === "stale" && both.hd.bpHold?.reason === "HIGH", both);
}

// 3) 같은 계정: 동의는 확인, 제한 조회만 실패 → 제한 유지
{
  const a = app();
  a.hydrate(1, ok(true), ok(HELD));
  const { hd } = a.hydrate(1, ok(true), fail);
  check("제한 조회 실패: 제한 없음으로 바꾸지 않고 유지", hd.status === "stale" && hd.bpHold?.reason === "HIGH", hd);
}

// 4) 다른 계정: 이전 계정 상태를 쓰지 않는다
{
  const a = app();
  a.hydrate(1, ok(true), ok(HELD));
  a.logout();
  const { cd, hd } = a.hydrate(2, fail, fail);
  check("계정 전환 뒤 실패: 이전 계정 동의·제한 안 씀(unknown)", cd.status === "unknown" && cd.health === false && hd.status === "unknown" && hd.bpHold === null, { cd, hd });
  const b = app();
  b.hydrate(1, ok(true), ok(HELD));
  const r = b.hydrate(2, fail, fail); // 로그아웃 없이 다른 계정으로 바뀐 경우도 userId로 막는다
  check("로그아웃 없이 다른 계정: userId가 달라 이전 상태 안 씀", r.cd.status === "unknown" && r.hd.status === "unknown" && r.hd.bpHold === null, r);
}

// 5) 최초 접속: 동의 실패 + 제한 실패 → 제한 여부 미확인 (제한 없음·확인 완료 아님)
{
  const a = app();
  const { cd, hd } = a.hydrate(1, fail, fail);
  check("최초 접속 둘 다 실패: 동의 unknown·제한 unknown", cd.status === "unknown" && hd.status === "unknown", { cd, hd });
  check("최초 접속 실패는 다음 실패 때 '확인한 상태'로 쓰이지 않는다", a.knownHold === null && a.knownConsent === null);
  const c = app();
  const r = c.hydrate(1, fail, ok(HELD));
  check("최초 접속 동의만 실패: 제한은 서버에서 조회해 반영", r.cd.status === "unknown" && r.hd.status === "ok" && r.hd.bpHold?.reason === "HIGH", r);
}

// 6) 실제 미동의(응답으로 확인) → 건강정보·제한 비움 (파기 정책)
{
  const a = app();
  a.hydrate(1, ok(true), ok(HELD));
  const { cd, hd } = a.hydrate(1, ok(false), ok(HELD));
  check("서버가 미동의 응답: 건강정보 조회 안 함·제한 조회 안 함·제한 없음 확인", cd.status === "ok" && !cd.health && !cd.fetchHealthData && !cd.fetchHold && hd.status === "ok" && hd.bpHold === null, { cd, hd });
}

// 7) 철회 성공 직후 다시 불러오기 실패 → 이전 동의·제한이 되살아나지 않는다
{
  const a = app();
  a.hydrate(1, ok(true), ok(HELD));
  a.withdraw(1);
  const r1 = a.hydrate(1, fail, fail);
  check("철회 직후 동의·제한 조회 둘 다 실패: 동의 false·제한 없음 유지", r1.cd.health === false && !r1.cd.fetchHealthData && r1.hd.bpHold === null, r1);
  const r2 = a.hydrate(1, fail, ok(FREE));
  check("철회 직후 동의 조회만 실패: 서버 제한(파기됨) 반영", r2.cd.health === false && r2.hd.status === "ok" && r2.hd.bpHold === null, r2);
  const r3 = a.hydrate(1, fail, fail);
  check("그 뒤 다시 실패해도 철회 전 제한 안 돌아옴", r3.hd.bpHold === null && r3.cd.health === false, r3);
}

// 8) 비동기 결과 버리기
{
  const g = createSessionGuard();
  const load1 = g.beginLoad();
  g.bump(); // 로그아웃·계정 전환·동의 철회
  check("세션이 바뀌면 이전 불러오기 결과 무효", load1() === false);
  const load2 = g.beginLoad();
  const load3 = g.beginLoad();
  check("더 새 불러오기가 시작되면 이전 결과 무효, 새 결과 유효", load2() === false && load3() === true);
  const part = g.begin();
  const load4 = g.beginLoad();
  check("부분 조회는 세션만 본다", part() === true && load4() === true);
  g.bump();
  check("철회·로그아웃 뒤 부분 조회도 무효", part() === false && load4() === false);
}

// 9) 응답으로 받은 최신 제한 상태 뒤의 조회 실패·오래된 조회
{
  const a = app();
  a.hydrate(1, ok(true), ok(HELD));
  a.applyServerHold(FREE, a.guard.begin()); // 재측정 정상 → 해제 응답 (또는 resume-confirm)
  const r = a.hydrate(1, ok(true), fail);
  check("해제 응답 뒤 제한 조회 실패: 해제 전 제한으로 되돌아가지 않음", r.hd.bpHold === null && r.hd.status === "stale", r);
  const b = app();
  b.hydrate(1, ok(true), ok(FREE));
  b.applyServerHold(HELD, b.guard.begin()); // 저장 응답으로 새 제한
  const r2 = b.hydrate(1, ok(true), fail);
  check("새 제한 응답 뒤 제한 조회 실패: 새 제한 유지", r2.hd.bpHold?.reason === "HIGH", r2);
  // 응답보다 먼저 시작된 조회가 늦게 성공으로 끝나는 경우
  const c = app();
  c.hydrate(1, ok(true), ok(HELD));
  const ticket = c.guard.holdTicket(); // 조회 시작
  c.applyServerHold(FREE, c.guard.begin()); // 그사이 해제 응답
  const r3 = c.hydrate(1, ok(true), ok(HELD), ticket());
  check("해제 응답보다 먼저 시작된 조회(제한 있음)가 늦게 와도 해제 상태 유지", ticket() === true && r3.hd.bpHold === null && r3.hd.status === "ok", r3);
  const fresh = c.guard.holdTicket();
  const r4 = c.hydrate(1, ok(true), ok(HELD), fresh());
  check("응답 뒤에 새로 시작한 조회는 서버 값 그대로 반영", fresh() === false && r4.hd.bpHold?.reason === "HIGH", r4);
}

// 10) 동의 철회·계정 전환 뒤 늦게 온 응답
{
  const a = app();
  a.hydrate(1, ok(true), ok(FREE));
  const alive = a.guard.begin(); // 혈압 저장 요청 시작
  a.withdraw(1); // 그사이 철회 성공
  const applied = a.applyServerHold(HELD, alive); // 늦게 온 저장 응답
  const r = a.hydrate(1, fail, fail);
  check("철회 뒤 늦게 온 저장 응답은 반영 안 함, 철회 상태 유지", applied === false && r.hd.bpHold === null && r.cd.health === false, { applied, r });
  const load = a.guard.beginLoad();
  a.withdraw(1);
  check("철회 전에 시작된 불러오기 결과는 버림", load() === false);

  const b = app();
  b.hydrate(1, ok(true), ok(HELD));
  const alive1 = b.guard.begin();
  const load1 = b.guard.beginLoad();
  b.logout();
  b.hydrate(2, ok(true), ok(FREE));
  const late = b.applyServerHold(HELD, alive1);
  check("계정 전환 뒤 이전 계정의 늦은 응답·불러오기 반영 안 함", late === false && load1() === false && b.knownHold.userId === 2 && b.knownHold.bpHold === null, { late, known: b.knownHold });
  const c = app();
  c.hydrate(1, ok(true), ok(HELD));
  const alive2 = c.guard.begin();
  const r2 = c.hydrate(2, fail, fail); // 로그아웃 없이 다른 계정
  check("로그아웃 없는 계정 전환: 이전 계정 응답 무효·이전 제한 안 씀", alive2() === false && r2.hd.status === "unknown" && r2.hd.bpHold === null, r2);
}

// 11) 서버 응답으로 미동의가 새로 확인됨(다른 기기에서 철회 등) → 그 전에 시작된 요청 결과는 반영 안 함
{
  const a = app();
  a.hydrate(1, ok(true), ok(FREE));
  const alive = a.guard.begin(); // 수면 저장·혈압 저장·대시보드 등 요청 시작
  const r = a.hydrate(1, ok(false), ok(HELD)); // 서버: 미동의
  const late = a.applyServerHold(HELD, alive);
  check("서버 미동의 확인 뒤 이전 요청의 늦은 응답 반영 안 함", alive() === false && late === false && r.hd.bpHold === null && a.knownHold.bpHold === null, { late, r });
  const alive2 = a.guard.begin();
  a.hydrate(1, ok(false), ok(FREE)); // 계속 미동의: 매번 끊지는 않는다
  check("이미 미동의로 알던 상태면 다시 끊지 않음", alive2() === true);
  const b = app();
  const alive3 = b.guard.begin();
  b.hydrate(1, ok(false), ok(FREE)); // 첫 불러오기에서 미동의
  check("이전 상태 없이 미동의 확인: 그 전 요청은 무효", alive3() === false);
  check("조회 실패(stale)는 철회로 보지 않아 끊지 않음", newlyWithdrawn({ status: "stale", health: true, fetchHealthData: false, fetchHold: true }, { userId: 1, health: true }, 1) === false);
}

// 12) 혈압 저장 거부 응답의 응급 안내 → 이후 제한 조회가 실패해도 "제한 없음"으로 남지 않음
{
  const NOW = "2026-12-22T09:00:00+09:00";
  const dto = emergencyHoldFromRejection({ alert_type: "EMERGENCY_119", restricts_challenge: true }, { held: false, reason: null, since: null, hold_physical_challenges: false, hold_all_challenges: false }, NOW);
  check("거부 응답 EMERGENCY_119 → 응급 제한(모든 챌린지)", dto?.held === true && dto.reason === "EMERGENCY" && dto.hold_all_challenges && dto.hold_physical_challenges && dto.since === NOW, dto);
  const keep = emergencyHoldFromRejection({ alert_type: "EMERGENCY_119" }, { held: true, reason: "EMERGENCY", since: "2026-12-01T10:00:00+09:00", hold_physical_challenges: true, hold_all_challenges: true }, NOW);
  check("이미 응급 제한이면 시작 시각 유지", keep?.since === "2026-12-01T10:00:00+09:00", keep);
  check("응급 안내가 아니면 제한 상태를 바꾸지 않음", emergencyHoldFromRejection({ alert_type: "REMEASURE", restricts_challenge: true }, null, NOW) === null && emergencyHoldFromRejection(null, null, NOW) === null);
  check("서버가 제한하지 않는다고 명시하면 바꾸지 않음", emergencyHoldFromRejection({ alert_type: "EMERGENCY_119", restricts_challenge: false }, null, NOW) === null);
  const toBpE = (h) => (h && h.held ? { reason: h.reason } : null);
  const a = app();
  a.hydrate(1, ok(true), ok(FREE)); // 제한 없음 확인
  a.applyServerHold(dto, a.guard.begin()); // 거부 응답 처리 (AppState applyRejectedEmergency)
  const r = a.hydrate(1, ok(true), fail);
  check("거부 응답 뒤 제한 조회 실패: 이전 '제한 없음'이 아니라 응급 제한 유지", toBpE(dto)?.reason === "EMERGENCY" && r.hd.bpHold?.reason === "EMERGENCY" && r.hd.status === "stale", r);
  const r2 = a.hydrate(1, fail, fail);
  check("동의·제한 둘 다 실패해도 응급 제한 유지", r2.hd.bpHold?.reason === "EMERGENCY", r2);
}

// 13) 서버에 보내지 못한 응급 제한은 서버가 "제한 없음"이라고 답해도 유지 (#286 시윤 리뷰)
{
  const P = { source: "BP_LOG", since: "2026-12-22T09:00:00+09:00" };
  const e = keepPendingEmergency(FREE, P);
  check("못 보낸 응급 + 서버 제한 없음 → 응급 제한 유지", e.held && e.reason === "EMERGENCY" && e.since === P.since, e);
  check("못 보낸 응급 + 더 약한 제한 → 응급 제한", keepPendingEmergency(HELD, P).reason === "EMERGENCY");
  check("못 보낸 응급 + 제한 조회 실패 → 응급 제한", keepPendingEmergency(null, P).reason === "EMERGENCY");
  const S = { held: true, reason: "EMERGENCY", since: "2026-12-01T10:00:00+09:00" };
  check("서버가 이미 응급 제한이면 서버 값 그대로", keepPendingEmergency(S, P) === S);
  check("못 보낸 것이 없으면 서버 값 그대로", keepPendingEmergency(FREE, null) === FREE && keepPendingEmergency(null, null) === null);
}

console.log(bad ? `실패 ${bad}건` : "모두 통과");
process.exit(bad ? 1 : 0);
