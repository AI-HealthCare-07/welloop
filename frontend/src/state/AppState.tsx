import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Assessment, BpHold, Challenge, Checkup, PracticeLogs, Profile, Sex, YesNoUnknown } from "../types";
import { defaultAssessment, defaultProfile, seededLogs } from "../mocks/data";
import { ApiError, USE_MOCK, getToken, setOnAuthLost, setOnRestricted } from "../api/client";
import * as authApi from "../api/auth";
import * as asmtApi from "../api/assessment";
import * as logApi from "../api/healthLogs";
import * as chApi from "../api/challenges";
import * as engApi from "../api/engagement";
import type {
  ActiveList, ActivityLogRequest, ActivityLogResponse, BpHoldDto, BpLogRequest, BpLogSaved, CheckupItem, CheckupSaveResponse,
  ConsentList, ConsentType, Dashboard, Determination, GamificationSummary, HealthLog, Marbles, NotificationList,
  NotificationSetting, Questionnaire, QuestionnaireRequest, Recommendations, SleepLogRequest, TransitionList, UserInfo,
} from "../api/types";
import { addDays, ageOn, todayKey } from "../logic/dates";
import { applyFontScale, codeFromScale, DEFAULT_FONT_SCALE, scaleFromCode, type FontScale } from "../logic/fontScale";
import { clearPendingEmergency, getPendingEmergency, markPendingEmergency, type EmergencySource } from "../logic/pendingEmergency";
import { createSessionGuard, decideConsent, decideHold, emergencyHoldFromRejection, keepPendingEmergency, newlyWithdrawn, type CheckStatus, type KnownConsent, type KnownHold } from "../logic/hydrateSafety";

// 앱 상태.
// - 기본(VITE_USE_MOCK 미설정): 백엔드 없이 이 브라우저의 localStorage에만 저장하는 프로토타입 가짜 데이터.
// - VITE_USE_MOCK=false: 로그인 뒤 서버에서 불러와(hydrate) 같은 모양(Persisted)으로 바꿔 화면에 준다.
//   localStorage에는 access token과 안내 확인 여부만 남기고, 화면 값은 서버가 기준이다. 서버 원본은 server에 따로 둔다.
type Code = Challenge["code"];

export interface NotificationSettings { challenge: boolean; record: boolean; checkup: boolean; weekly: boolean }

interface Persisted {
  auth: { email: string | null; provider: "EMAIL" | "KAKAO" | "NAVER" | "GOOGLE" | null };
  onboarded: boolean;
  profile: Profile;
  assessment: Assessment;
  selectedChallenges: Code[];
  logs: PracticeLogs;
  jar: { moved: number; balance: number }; // 항아리 (P2). moved는 주머니에서 옮긴 총수
  readNotifications: number[];
  notificationSettings: NotificationSettings;
  challengeNoticeSeen?: boolean; // REQ-CHAL-009 챌린지 첫 시작 안내를 확인함
}

/** 서버 원본 (VITE_USE_MOCK=false 일 때만 채운다) */
export interface ServerState {
  booting: boolean;
  user: UserInfo | null;
  consents: ConsentList | null;
  questionnaire: Questionnaire | null;
  checkupItems: CheckupItem[];
  determination: Determination | null;
  recommendations: Recommendations | null;
  /** 추천 조회가 404(마친 초기 평가 없음)였는지. 연결 실패로 못 받은 것과 구분한다 */
  needsAssessment: boolean;
  active: ActiveList | null;
  marbles: Marbles | null;
  gamification: GamificationSummary | null;
  transition: TransitionList | null;
  notifications: NotificationList | null;
  ntfSettings: NotificationSetting[];
  hold: BpHoldDto | null;
  /**
   * 마지막 다시 불러오기에서 건강정보 동의(GET /consents)를 확인했는지 (logic/hydrateSafety.ts).
   * stale: 확인 못 해 같은 계정의 마지막 확인 상태를 보여 주는 중(새 수집·이용 권한 아님). unknown: 확인 못 했고 이전 상태도 없음.
   */
  consentStatus: CheckStatus;
  /**
   * 마지막 다시 불러오기에서 혈압 안전 제한(GET /safety/hold)을 확인했는지.
   * stale: 같은 계정의 마지막 확인 제한을 유지 중. unknown: 제한 여부 미확인 — 제한 없음으로 보지 않는다 (SR-035).
   */
  holdStatus: CheckStatus;
  /** 응급 제한을 서버에 보내지 못했다. 기기에서는 계속 잠겨 있고, 다시 보내기를 안내한다 (SR-035) */
  emergencyUnsent: boolean;
  dashboard: Dashboard | null;
  /** 마지막으로 받은 403 USER_RESTRICTED 서버 문구 (제한 안내 화면에 그대로 보여 준다) */
  restrictedMsg: string | null;
}

/** 서버 호출 동작. 실패하면 ApiError를 던지고, 화면은 detail(한국어)을 안내 문구로 보여 준다. */
export interface ServerActions {
  signIn: (email: string, password: string) => Promise<{ onboarded: boolean }>;
  signUp: (email: string, password: string, profile: Profile) => Promise<void>;
  /** 카카오·네이버에서 돌아온 처음 사용자: 가입 토큰 + 성별·생년월일로 계정을 만들고 로그인 (API 4-3) */
  socialSignUp: (provider: authApi.SocialProvider, token: string, profile: Profile) => Promise<void>;
  /** 카카오·네이버에서 돌아온 인가 코드로 로그인. 처음이면 pending(가입 토큰) */
  socialSignIn: (provider: authApi.SocialProvider, code: string, state: string) => Promise<{ pending: string | null; onboarded: boolean }>;
  saveConsents: (privacy: boolean, health: boolean) => Promise<void>;
  setConsent: (type: ConsentType, agreed: boolean) => Promise<void>;
  submitAssessment: (a: Assessment, confirm: boolean) => Promise<void>;
  /** 작성 중인 초기 평가 불러오기. 없으면 null (REQ-ASMT-007) */
  loadDraft: () => Promise<Questionnaire | null>;
  /** 초기 평가 중간 저장. 앞선 저장이 끝난 뒤 차례로 보낸다 */
  saveDraft: (body: QuestionnaireRequest) => Promise<void>;
  saveCheckup: (c: Checkup, confirm: boolean, source?: "DIRECT" | "OCR_CONFIRMED") => Promise<CheckupSaveResponse>;
  deleteCheckup: (recordId: number) => Promise<void>;
  setMedication: (v: YesNoUnknown) => Promise<void>;
  addBp: (body: BpLogRequest) => Promise<BpLogSaved>;
  /** 혈압 기록 정정 (PATCH). 응답의 safety_hold를 제한 상태에 반영한다 */
  updateBp: (id: number, body: Parameters<typeof logApi.updateBpLog>[1]) => Promise<BpLogSaved>;
  addHealthLog: (body: { log_date: string; weight?: number | null; waist_size?: number | null; confirm_extreme_value?: boolean }) => Promise<HealthLog>;
  /** 수면·기상 시간 저장 (28-5). 응답 줄로 기록 탭 수면 카드를 바로 바꾼다 */
  saveSleep: (body: SleepLogRequest) => Promise<void>;
  deleteSleep: (logDate: string) => Promise<void>;
  resumeHold: () => Promise<void>;
  /** 응급 의심 증상을 고른 즉시: 화면 제한을 먼저 걸고 서버에 남긴다 (SR-035) */
  reportEmergency: (source: EmergencySource) => Promise<void>;
  /** 아직 서버에 남기지 못한 응급 제한을 다시 보낸다 */
  retryEmergency: () => Promise<void>;
  commitChallenges: (codes: Code[]) => Promise<void>;
  startSmoking: (quitIntent: boolean, startedOn: string) => Promise<void>;
  logActivity: (body: ActivityLogRequest) => Promise<ActivityLogResponse>;
  decideTransition: (userChallengeId: number, accept: boolean) => Promise<void>;
  readNotification: (id: number) => Promise<void>;
  saveNotificationSettings: (s: NotificationSettings) => Promise<void>;
  /** PATCH /users/me. 초기 평가 다시 하기(성별·생년월일)와 계정 화면(생년월일)이 같이 쓴다 */
  updateProfile: (body: { birth_date?: string; sex?: Sex }) => Promise<void>;
  /** 설정 > 글자 크기: 바로 적용하고 계정에 저장한다 (PATCH /users/me font_size). 실패하면 원래 크기로 되돌리고 오류를 던진다 */
  updateFontSize: (v: FontScale) => Promise<void>;
  /** 회원 탈퇴 (DELETE /users/me). 성공하면 세션·화면 상태를 비운다 */
  withdrawAccount: (password: string | null) => Promise<void>;
  loadDashboard: () => Promise<void>;
  /** 진행·구슬·생활통지표만 다시 불러오기 (실천 기록 뒤) */
  reloadProgress: () => Promise<void>;
  /** 전부 다시 불러오기 */
  reload: () => Promise<void>;
}

interface AppState extends Persisted {
  /** 실제 서버 연결 모드 (VITE_USE_MOCK=false) */
  live: boolean;
  /**
   * 생년월일 정정으로 만 19세 미만이 확인된 제한 계정 (REQ-AUTH-004).
   * 서버: users/me status === "RESTRICTED". 가짜 데이터: 수정한 생년월일 기준 만 19세 미만.
   * 개인 기능은 막고, 본인 기록 열람·삭제·동의 철회·탈퇴·로그아웃은 계속 허용한다 (SR-037).
   */
  restricted: boolean;
  server: ServerState;
  sv: ServerActions;
  login: (email: string, provider: Persisted["auth"]["provider"]) => void;
  logout: () => void;
  finishOnboarding: () => void;
  setProfile: (p: Profile) => void;
  setAssessment: (a: Assessment) => void;
  update: <K extends keyof Assessment>(key: K, value: Assessment[K]) => void;
  toggleChallenge: (code: Code) => void;
  setSelected: (codes: Code[]) => void;
  setLogs: (fn: (l: PracticeLogs) => PracticeLogs) => void;
  setJar: (j: Persisted["jar"]) => void;
  markRead: (id: number) => void;
  setNotificationSettings: (s: NotificationSettings) => void;
  /** 프로토타입: 처음 상태로. blank면 가짜 기록·검진 값 없이 빈 새 사용자로 (시연에서 가입부터 보여 줄 때) */
  resetAll: (opts?: { blank?: boolean }) => void;
  markChallengeNotice: () => void;
}

const KEY = "welloop-proto-v2";
const LIVE_UI_KEY = "welloop-live-ui"; // 서버 모드에서도 기기에만 두는 화면 설정
/** 챌린지 첫 시작 안내(REQ-CHAL-009)를 확인한 계정 번호들. 같은 기기의 다른 계정에는 다시 보여 준다 */
function noticeSeenBy(): number[] {
  try {
    const ids = JSON.parse(localStorage.getItem(LIVE_UI_KEY) ?? "{}").challengeNoticeSeenBy;
    return Array.isArray(ids) ? ids : [];
  } catch { return []; }
}
function saveNoticeSeen(userId: number) {
  try { localStorage.setItem(LIVE_UI_KEY, JSON.stringify({ challengeNoticeSeenBy: [...new Set([...noticeSeenBy(), userId])] })); } catch { /* 무시 */ }
}

const emptyLogs = (): PracticeLogs => ({ rounds: {}, manualExercise: {}, diet: {}, fish: {}, smoking: {} });
/** 서버 모드 초기값: 가짜 기록 없이 빈 상태. 초기 평가 답은 화면에서 고르기 전 기본값만 둔다. */
const emptyAssessment = (): Assessment => ({ ...defaultAssessment, consent_health_data: false, smoking: false, quit_intent: null, checkup: null, checkup_history: [] });

const initial = (): Persisted => ({
  auth: { email: null, provider: null },
  onboarded: false,
  profile: defaultProfile,
  assessment: USE_MOCK ? defaultAssessment : emptyAssessment(),
  selectedChallenges: USE_MOCK ? ["DIT-10"] : [],
  logs: USE_MOCK ? seededLogs : emptyLogs(),
  jar: { moved: 0, balance: 0 },
  readNotifications: [],
  notificationSettings: { challenge: true, record: true, checkup: true, weekly: true },
});

const emptyServer = (booting = false): ServerState => ({
  booting, user: null, consents: null, questionnaire: null, checkupItems: [], determination: null, recommendations: null, needsAssessment: false,
  active: null, marbles: null, gamification: null, transition: null, notifications: null, ntfSettings: [], hold: null, consentStatus: "ok", holdStatus: "ok", emergencyUnsent: false, dashboard: null,
  restrictedMsg: null,
});

function load(): Persisted {
  if (!USE_MOCK) return initial();
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) return { ...initial(), ...JSON.parse(raw) };
  } catch { /* 저장소를 못 쓰면 기본값 */ }
  return initial();
}

/** 실패해도 화면이 멈추지 않게 null로 (404 = 아직 없음) */
const opt = <T,>(p: Promise<T>): Promise<T | null> => p.catch(() => null);

const Ctx = createContext<AppState | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Persisted>(load);
  const [server, setServer] = useState<ServerState>(() => emptyServer(!USE_MOCK && !!getToken()));
  const sRef = useRef(s);
  sRef.current = s;
  const serverRef = useRef(server);
  serverRef.current = server;

  useEffect(() => {
    if (!USE_MOCK) return;
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* 무시 */ }
  }, [s]);

  const patch = (p: Partial<Persisted>) => setS((cur) => ({ ...cur, ...p }));

  // 로그아웃·계정 전환·동의 철회 뒤에 끝난 이전 조회 결과는 반영하지 않는다 (계정 간 데이터 분리).
  // 세션이 바뀌거나 철회로 건강정보를 비울 때 bump. 더 새 불러오기가 시작되면 이전 불러오기 결과도 버린다 (logic/hydrateSafety.ts)
  const guard = useRef(createSessionGuard()).current;
  // 작성 중인 초기 평가의 번호와 저장 순서. 첫 저장이 끝나기 전에 다음 단계로 넘어가도 초안이 두 개 생기지 않게 차례로 보낸다
  const draft = useRef<{ id: number | null; queue: Promise<void> }>({ id: null, queue: Promise.resolve() }).current;
  /** 같은 계정에서 마지막으로 서버에서 확인한 동의·안전 제한. 조회가 실패했을 때만 쓴다 */
  const knownConsent = useRef<KnownConsent | null>(null);
  const knownHold = useRef<KnownHold<BpHoldDto, BpHold> | null>(null);
  const sameSession = guard.begin;

  /**
   * 혈압 저장·정정·제한 해제 응답의 안전 제한(서버 확인값)을 화면과 마지막 확인 상태에 함께 반영한다.
   * 그보다 먼저 시작된 제한 조회 결과로는 되돌아가지 않는다(guard.markHold). 세션이 바뀌었으면 반영하지 않는다.
   */
  const applyServerHold = (res: BpHoldDto, alive: () => boolean, extra?: Partial<PracticeLogs>) => {
    const uid = serverRef.current.user?.id;
    if (!alive() || uid == null) return;
    const dto = keepPendingEmergency(res, getPendingEmergency(uid)) ?? res;
    const bpHold = logApi.holdFromDto(dto);
    knownHold.current = { userId: uid, hold: dto, bpHold };
    guard.markHold();
    setS((cur) => ({ ...cur, logs: { ...cur.logs, ...extra, bpHold } }));
    setServer((x) => ({ ...x, hold: dto, holdStatus: "ok" }));
  };

  /**
   * 혈압 저장·정정 거부 응답에 응급 안내(EMERGENCY_119)가 있으면 서버가 응급 제한을 남긴 것이다.
   * 거부 응답에는 safety_hold가 없으므로 서버 규칙대로 응급 제한을 반영해, 뒤이은 제한 조회가 실패해도 이전의 "제한 없음"으로 남지 않게 한다.
   */
  const applyRejectedEmergency = (alert: Parameters<typeof emergencyHoldFromRejection>[0], alive: () => boolean) => {
    const dto = emergencyHoldFromRejection(alert, knownHold.current?.hold ?? serverRef.current.hold, new Date().toISOString());
    if (dto) applyServerHold(dto, alive);
  };

  const clearSession = useCallback(() => {
    guard.bump();
    knownConsent.current = null;
    knownHold.current = null;
    draft.id = null;
    authApi.logout();
    setServer(emptyServer());
    setS(initial());
    applyFontScale(DEFAULT_FONT_SCALE); // 글자 크기는 계정 값이라 로그아웃하면 로그인 전 기본 '크게'로
  }, []);

  // ── 서버에서 불러오기 (hydrate) ──
  // 동의·안전 제한 조회 실패는 철회·제한 없음이 아니다 (logic/hydrateSafety.ts). 이전 상태는 같은 계정일 때만 쓴다.
  const hydrate = useCallback(async (): Promise<Persisted> => {
    let current = guard.beginLoad();
    const user = await authApi.getMe();
    if (!current()) return sRef.current;
    applyFontScale(scaleFromCode(user.font_size)); // 계정에 저장된 글자 크기 (어느 기기에서 로그인해도 같게)
    // 다른 계정으로 바뀌었으면(로그아웃 없이 다시 로그인) 이전 계정의 조회·확인 상태·화면 값을 하나도 이어 쓰지 않는다
    const switched = serverRef.current.user != null && serverRef.current.user.id !== user.id;
    if (switched) {
      guard.bump();
      knownConsent.current = null;
      knownHold.current = null;
      current = guard.beginLoad();
    }
    const holdSuperseded = guard.holdTicket();
    const consentsRes = await asmtApi.getConsents().then((value) => ({ ok: true as const, value }), () => ({ ok: false as const }));
    const consents = consentsRes.ok ? consentsRes.value : null;
    const cd = decideConsent(
      consentsRes.ok ? { ok: true, value: !!consentsRes.value.items.find((c) => c.consent_type === "HEALTH_DATA")?.agreed } : { ok: false },
      knownConsent.current, user.id,
    );
    // 건강정보 목록은 서버에서 동의가 확인될 때만 새로 받는다 (마지막 확인 상태를 새 이용 권한으로 쓰지 않는다)
    const health = cd.fetchHealthData;
    let needsAssessment = false;
    const [questionnaire, checkups, determination, bp, hl, sleep, holdRes, rec, active, marbles, gamification, transition, notifications, settings] = await Promise.all([
      health ? opt(asmtApi.getLatestQuestionnaire()) : null,
      health ? opt(asmtApi.listCheckups()) : null,
      health ? opt(asmtApi.getLatestDetermination()) : null,
      // 가정혈압은 내 건강 그래프 최대 기간(1년)만큼, 체중·허리둘레는 드물게 재서 전체를 받는다 (최근값이 1년 넘었어도 보이게)
      health ? opt(logApi.listBpLogs(addDays(todayKey(), -366))) : null,
      health ? opt(logApi.listHealthLogs()) : null,
      health ? opt(logApi.listSleepLogs()) : null,
      // 안전 제한은 본인 것만 돌려주는 서버 값을 따른다. 철회가 확인된 경우만 건너뛴다(서버가 경보까지 파기)
      cd.fetchHold ? logApi.getHold().then((value) => ({ ok: true as const, value }), () => ({ ok: false as const })) : null,
      health ? opt(chApi.getRecommendations().catch((e) => { needsAssessment = e instanceof ApiError && e.status === 404; throw e; })) : null,
      opt(chApi.getActive()),
      opt(chApi.getMarbles()),
      opt(chApi.getGamification()),
      opt(chApi.getTransition()),
      opt(engApi.listNotifications()),
      opt(engApi.getNotificationSettings()),
    ]);
    // 그사이 로그아웃·계정 전환·동의 철회가 있었거나 더 새 불러오기가 시작됐으면 이 결과는 버린다
    if (!current()) return sRef.current;
    // 그사이 저장·정정·해제 응답으로 더 새 제한 상태를 받았으면 이 조회 결과로 되돌리지 않는다
    const hd0 = decideHold(holdRes, knownHold.current, user.id, (h: BpHoldDto) => logApi.holdFromDto(h), holdSuperseded());
    // 건강정보 철회가 확인되면 서버가 경보까지 파기하므로 못 보낸 응급 제한도 지운다. 아니면 서버가 받을 때까지 잠가 둔다
    if (cd.status === "ok" && !cd.health) clearPendingEmergency(user.id);
    const pendingEmergency = getPendingEmergency(user.id);
    const hold = keepPendingEmergency(hd0.hold, pendingEmergency);
    const hd = pendingEmergency ? { hold, bpHold: logApi.holdFromDto(hold), status: "ok" as const } : hd0;
    // 서버가 새로 미동의라고 답했으면(다른 기기에서 철회 등) 그 전에 시작된 요청 결과로 건강정보가 되살아나지 않게 끊는다
    if (newlyWithdrawn(cd, knownConsent.current, user.id)) guard.bump();
    if (cd.status === "ok") knownConsent.current = { userId: user.id, health: cd.health };
    if (hd.status === "ok") knownHold.current = { userId: user.id, hold: hd.hold, bpHold: hd.bpHold };
    // 동의를 확인하지 못했고 같은 계정이면(stale) 건강정보 화면 값도 마지막으로 받은 그대로 둔다(새로 받지 않음)
    const keepHealth = cd.status === "stale";
    // 서버가 미동의라고 답하면 동의 철회(setConsent) 때와 같이 건강정보·파생 상태를 비운다 (REQ-AUTH-005)
    const noHealth = cd.status === "ok" && !cd.health;
    const smk = active?.items.find((i) => i.code === "SMK-10" && i.status !== "ENDED");
    const cur0 = switched ? initial() : sRef.current;
    const cur = noHealth ? { ...cur0, logs: emptyLogs(), jar: { moved: 0, balance: 0 } } : cur0;
    const quitIntent = smk ? smk.quit_intention !== "NO" : null;
    const assessment = keepHealth
      ? cur.assessment
      : asmtApi.assessmentFromServer({ base: emptyAssessment(), consents, questionnaire, checkups: checkups?.items ?? [], quitIntent });
    const activeCodes = (active?.items ?? []).filter((i) => i.status !== "ENDED").map((i) => i.code);
    // SMK-10은 금연 의향을 받는 시작 화면에서 배정하므로, 골랐지만 아직 시작 전이면 기기 선택에 남겨 둔다
    const pendingSmk = cur.selectedChallenges.includes("SMK-10") && !smk && assessment.smoking ? (["SMK-10"] as Code[]) : [];
    // 금연 출석은 서버가 준 최근 7일을 그대로 쓴다. 현황을 못 받았으면 화면에 있던 값을 둔다
    const smoking: PracticeLogs["smoking"] = smk?.recent_days
      ? Object.fromEntries(smk.recent_days.map((d) => [d.log_date, d.is_done ? "NO_SMOKE" : "SMOKED"]))
      : cur.logs.smoking;
    const healthLogs = keepHealth
      ? { homeBp: cur.logs.homeBp, homeBpAll: cur.logs.homeBpAll, bpTiming: cur.logs.bpTiming, waistLog: cur.logs.waistLog, weightLog: cur.logs.weightLog, sleepLog: cur.logs.sleepLog }
      : { ...logApi.logsFromServer(bp?.items ?? [], hl?.items ?? []), sleepLog: logApi.sleepFromServer(sleep?.items ?? []) };
    const logs: PracticeLogs = {
      ...emptyLogs(),
      ...healthLogs,
      smoking,
      smokingStartedOn: cur.logs.smokingStartedOn,
      bpHold: hd.bpHold,
    };
    const next: Persisted = {
      ...cur,
      auth: { email: user.email, provider: authApi.providerOfEmail(user.email) },
      // 동의를 확인하지 못했으면 가입 절차로 보내지 않는다 (미동의로 보고 동의를 다시 받지 않게)
      onboarded: cd.status !== "ok" || !!questionnaire || !!consents?.items.find((c) => c.consent_type === "PRIVACY_GENERAL")?.agreed,
      profile: authApi.profileFromUser(user),
      assessment,
      selectedChallenges: [...new Set([...activeCodes, ...pendingSmk])],
      challengeNoticeSeen: cur.challengeNoticeSeen || noticeSeenBy().includes(user.id),
      logs,
      readNotifications: (notifications?.items ?? []).filter((n) => n.is_read).map((n) => n.notification_id),
      notificationSettings: settings ? engApi.settingsFromDto(settings.items) : cur.notificationSettings,
    };
    setServer((x0) => {
      const x = switched ? emptyServer() : x0;
      return {
        ...x, booting: false, user,
        dashboard: noHealth ? null : x.dashboard,
        consents: keepHealth ? x.consents : consents,
        questionnaire: keepHealth ? x.questionnaire : questionnaire,
        checkupItems: keepHealth ? x.checkupItems : checkups?.items ?? [],
        determination: keepHealth ? x.determination : determination,
        recommendations: keepHealth ? x.recommendations : rec,
        needsAssessment: keepHealth ? x.needsAssessment : needsAssessment,
        active, marbles, gamification, transition, notifications, ntfSettings: settings?.items ?? [],
        hold: hd.hold, consentStatus: cd.status, holdStatus: hd.status,
      };
    });
    setS(next);
    if (pendingEmergency) void sendPendingEmergency(user.id);
    return next;
  }, []);

  /**
   * 서버에 남기지 못한 응급 제한을 보낸다. 성공하면 기기 표시를 지우고, 모두 실패하면 잠근 채로 안내를 띄운다(components/syncStatusNotice.tsx).
   * 서버는 이미 응급 제한 중이면 새로 쌓지 않아 여러 번 보내도 된다.
   */
  const sending = useRef<(() => boolean) | null>(null);
  const sendPendingEmergency = async (uid: number, waits: number[] = [0]) => {
    if (sending.current?.()) return; // 이 세션에서 이미 보내는 중
    const alive = sameSession();
    sending.current = alive;
    try {
      for (const wait of waits) {
        if (wait) await new Promise((r) => setTimeout(r, wait));
        const pending = getPendingEmergency(uid);
        if (!alive() || !pending) return;
        try {
          const hold = await logApi.reportEmergencySymptom(pending.source);
          clearPendingEmergency(uid);
          if (!alive()) return;
          applyServerHold(hold, alive);
          setServer((x) => ({ ...x, emergencyUnsent: false }));
          await hydrate().catch(() => undefined);
          return;
        } catch (e) {
          if (e instanceof ApiError && e.status >= 400 && e.status < 500) break; // 곧바로 다시 보내도 같은 결과
        }
      }
      if (alive()) setServer((x) => ({ ...x, emergencyUnsent: true }));
    } finally {
      if (sending.current === alive) sending.current = null;
    }
  };
  // 연결이 돌아오면 바로 다시 보낸다
  useEffect(() => {
    if (USE_MOCK) return;
    const online = () => {
      const uid = serverRef.current.user?.id;
      if (uid != null && getPendingEmergency(uid)) void sendPendingEmergency(uid);
    };
    window.addEventListener("online", online);
    return () => window.removeEventListener("online", online);
  }, []);

  useEffect(() => {
    if (USE_MOCK) return;
    setOnAuthLost(() => clearSession());
    if (getToken()) hydrate().catch(() => clearSession());
    return () => setOnAuthLost(null);
  }, [hydrate, clearSession]);

  // 403 USER_RESTRICTED (REQ-AUTH-004): 서버 문구를 남기고 users/me를 다시 불러와 제한 화면으로 바꾼다.
  // hydrate 중 여러 요청이 한꺼번에 403을 받아도 users/me는 한 번만 부른다.
  const meInflight = useRef<Promise<void> | null>(null);
  useEffect(() => {
    if (USE_MOCK) return;
    setOnRestricted((e) => {
      setServer((x) => ({ ...x, restrictedMsg: e.detail }));
      if (serverRef.current.user?.status === "RESTRICTED" || meInflight.current) return;
      const alive = sameSession();
      meInflight.current = authApi.getMe()
        .then((user) => {
          if (!alive()) return; // 그사이 로그아웃·계정 전환
          setServer((x) => ({ ...x, user }));
          setS((cur) => ({ ...cur, profile: authApi.profileFromUser(user) }));
        })
        .catch(() => undefined)
        .finally(() => { meInflight.current = null; });
    });
    return () => setOnRestricted(null);
  }, []);

  const reloadProgress = useCallback(async () => {
    const alive = sameSession();
    const [active, marbles, gamification] = await Promise.all([opt(chApi.getActive()), opt(chApi.getMarbles()), opt(chApi.getGamification())]);
    if (!alive()) return;
    setServer((x) => ({ ...x, active: active ?? x.active, marbles: marbles ?? x.marbles, gamification: gamification ?? x.gamification }));
  }, []);

  const reload = useCallback(async () => { await hydrate(); }, [hydrate]);

  const sv: ServerActions = {
    signIn: async (email, password) => {
      await authApi.login(email, password);
      const next = await hydrate();
      return { onboarded: next.onboarded };
    },
    signUp: async (email, password, profile) => {
      await authApi.signup({ email, password, sex: profile.sex, birth_date: profile.birth_date });
      await authApi.login(email, password);
      await hydrate();
    },
    socialSignUp: async (provider, token, profile) => {
      await authApi.socialSignup(provider, token, profile.sex, profile.birth_date);
      await hydrate();
    },
    socialSignIn: async (provider, code, state) => {
      const r = await authApi.socialLogin(provider, code, state);
      if (r.kind === "pending") return { pending: r.token, onboarded: false };
      const next = await hydrate();
      return { pending: null, onboarded: next.onboarded };
    },
    saveConsents: async (privacy, health) => {
      const alive = sameSession();
      await asmtApi.postConsents([{ type: "PRIVACY_GENERAL", agreed: privacy }, { type: "HEALTH_DATA", agreed: health }]);
      const consents = await asmtApi.getConsents();
      if (!alive()) return;
      const uid = serverRef.current.user?.id;
      if (uid != null) knownConsent.current = { userId: uid, health };
      setServer((x) => ({ ...x, consents }));
      setS((cur) => ({ ...cur, assessment: { ...cur.assessment, consent_health_data: health } }));
    },
    setConsent: async (type, agreed) => {
      const alive = sameSession();
      await asmtApi.postConsents([{ type, agreed }]);
      if (!alive()) return; // 그사이 로그아웃·계정 전환: 새 세션 상태를 건드리지 않는다
      // 건강정보 철회면 서버가 건강정보·파생정보(안전 경보 포함)를 즉시 파기한다 → 기기 상태도 비우고 다시 불러온다.
      // 철회 전에 시작된 불러오기 결과는 버리고(guard.bump), 마지막 확인 상태도 철회로 바꿔
      // 철회 직후 다시 불러오기가 실패해도 이전 동의·건강정보·안전 제한이 되살아나지 않게 한다.
      if (type === "HEALTH_DATA" && !agreed) {
        guard.bump();
        const uid = serverRef.current.user?.id;
        if (uid != null) clearPendingEmergency(uid);
        knownConsent.current = uid != null ? { userId: uid, health: false } : null;
        knownHold.current = uid != null ? { userId: uid, hold: null, bpHold: null } : null;
        setS((cur) => ({ ...cur, assessment: emptyAssessment(), logs: emptyLogs(), selectedChallenges: [], jar: { moved: 0, balance: 0 } }));
        setServer((x) => ({ ...x, consents: null, questionnaire: null, checkupItems: [], determination: null, recommendations: null, needsAssessment: false, hold: null, emergencyUnsent: false, dashboard: null }));
      }
      await hydrate();
    },
    submitAssessment: async (a, confirm) => {
      const alive = sameSession();
      await draft.queue; // 늦게 끝난 중간 저장이 완료 뒤에 초안으로 남지 않게
      // 초안 번호 없이 새로 제출하면 서버가 남은 초안을 모두 지운다. 다른 기기에서 초안이 지워졌어도 제출이 막히지 않는다
      await asmtApi.postQuestionnaire(asmtApi.questionnaireFromAssessment(a, confirm));
      draft.id = null;
      if (alive()) await hydrate();
    },
    loadDraft: async () => {
      const alive = sameSession();
      const q = await asmtApi.getDraftQuestionnaire();
      if (!alive()) return null;
      draft.id = q?.questionnaire_id ?? null;
      return q;
    },
    saveDraft: (body) => {
      const alive = sameSession();
      const save = async () => {
        if (!alive()) return; // 그사이 로그아웃·계정 전환: 다른 계정에 저장하지 않는다
        let r;
        try {
          r = await asmtApi.postQuestionnaire({ ...body, questionnaire_id: draft.id });
        } catch (e) {
          // 다른 기기에서 평가를 마쳐 초안이 없어졌으면 새 초안으로 저장한다
          if (!(e instanceof ApiError && e.status === 404 && draft.id != null) || !alive()) throw e;
          r = await asmtApi.postQuestionnaire({ ...body, questionnaire_id: null });
        }
        if (alive()) draft.id = r.questionnaire_id;
      };
      const p = draft.queue.then(save);
      draft.queue = p.catch(() => undefined);
      return p;
    },
    saveCheckup: async (c, confirm, source) => {
      // 같은 검사일 기록이 있으면 고치고(PATCH), 새 검사일이면 쌓는다(POST, REQ-LOG-003)
      const alive = sameSession();
      const same = serverRef.current.checkupItems.find((r) => r.checkup_date === c.exam_date);
      const r = same ? await asmtApi.updateCheckup(same.record_id, c, confirm) : await asmtApi.createCheckup(c, confirm, source);
      if (alive()) await hydrate();
      return r;
    },
    deleteCheckup: async (id) => { const alive = sameSession(); await asmtApi.deleteCheckup(id); if (alive()) await hydrate(); },
    setMedication: async (v) => {
      const alive = sameSession();
      const prev = sRef.current.assessment.lipid_med;
      setS((cur) => ({ ...cur, assessment: { ...cur.assessment, lipid_med: v } })); // 낙관적 반영, 실패하면 되돌린다
      try {
        await asmtApi.patchMedication(v);
      } catch (e) {
        if (alive()) setS((cur) => ({ ...cur, assessment: { ...cur.assessment, lipid_med: prev } }));
        throw e;
      }
      if (alive()) await hydrate(); // 복약이 바뀌면 서버가 판정을 다시 한다
    },
    addBp: async (body) => {
      // SR-035: 저장 응답의 safety_alert(119·재측정 안내)를 화면이 바로 보여 주도록 응답을 먼저 돌려주고,
      // 기록·제한 상태 다시 불러오기(hydrate)는 뒤에서 한다. 400이어도 응급 안내가 있으면 제한 상태가 바뀌었으니 다시 불러온다.
      const alive = sameSession();
      let r: BpLogSaved;
      try {
        r = await logApi.createBpLog(body);
      } catch (e) {
        if (e instanceof ApiError && e.safetyAlert && alive()) {
          applyRejectedEmergency(e.safetyAlert, alive);
          hydrate().catch(() => undefined);
        }
        throw e;
      }
      // 응답의 safety_hold(제한·해제 결과)를 바로 반영한다. 뒤이은 조회가 실패해도 이 상태로 남는다
      if (r.safety_hold) applyServerHold(r.safety_hold, alive);
      if (alive()) hydrate().catch(() => undefined);
      return r;
    },
    updateBp: async (id, body) => {
      // 정정 응답의 safety_hold도 바로 반영한다 (정정만으로는 제한이 바뀌지 않지만 응급 증상 답이 있으면 바뀔 수 있다)
      const alive = sameSession();
      let r: BpLogSaved;
      try {
        r = await logApi.updateBpLog(id, body);
      } catch (e) {
        if (e instanceof ApiError && e.safetyAlert && alive()) {
          applyRejectedEmergency(e.safetyAlert, alive);
          hydrate().catch(() => undefined);
        }
        throw e;
      }
      if (r.safety_hold) applyServerHold(r.safety_hold, alive);
      return r;
    },
    addHealthLog: async (body) => {
      const alive = sameSession();
      const r = await logApi.createHealthLog(body);
      if (alive()) await hydrate();
      return r;
    },
    saveSleep: async (body) => {
      const alive = sameSession();
      const r = await logApi.saveSleepLog(body);
      if (!alive()) return;
      setS((cur) => ({ ...cur, logs: { ...cur.logs, sleepLog: { ...(cur.logs.sleepLog ?? {}), [r.log_date]: logApi.sleepEntryFromDto(r) } } }));
    },
    deleteSleep: async (logDate) => {
      const alive = sameSession();
      await logApi.deleteSleepLog(logDate);
      if (!alive()) return;
      setS((cur) => {
        const { [logDate]: _gone, ...rest } = cur.logs.sleepLog ?? {};
        return { ...cur, logs: { ...cur.logs, sleepLog: rest } };
      });
    },
    reportEmergency: async (source) => {
      const uid = serverRef.current.user?.id;
      if (uid == null) return;
      const alive = sameSession();
      markPendingEmergency(uid, source, new Date().toISOString()); // 서버가 받을 때까지 기기에 남긴다
      applyRejectedEmergency({ alert_type: "EMERGENCY_119" }, alive); // 응답을 기다리지 않고 바로 잠근다
      await sendPendingEmergency(uid, [0, 3000, 10000]); // 연결이 잠깐 끊긴 것이면 몇 번 더 보낸다
    },
    retryEmergency: async () => {
      const uid = serverRef.current.user?.id;
      if (uid != null) await sendPendingEmergency(uid);
    },
    resumeHold: async () => {
      const alive = sameSession();
      const uid = serverRef.current.user?.id; // 기다리는 동안 계정이 바뀌어도 이 계정 표시만 지운다
      const h = await logApi.resumeConfirm();
      if (uid != null) clearPendingEmergency(uid); // 의료진 확인으로 풀었으니 못 보낸 제한도 다시 걸지 않는다
      if (alive()) setServer((x) => ({ ...x, emergencyUnsent: false }));
      // 해제 응답(서버 확인값)을 마지막 확인 상태에도 반영해, 뒤이은 조회가 실패해도 이전 제한으로 되돌아가지 않게 한다
      applyServerHold(h, alive, { bpResumeConfirmedOn: todayKey() });
      if (alive()) await hydrate();
    },
    commitChallenges: async (codes) => {
      const alive = sameSession();
      const sv0 = serverRef.current;
      const live = (sv0.active?.items ?? []).filter((i) => i.status !== "ENDED");
      // SMK-10은 시작 화면(금연 의향·시작일)에서 배정한다
      const toAdd = codes.filter((c) => c !== "SMK-10" && !live.some((i) => i.code === c));
      const toStop = live.filter((i) => !codes.includes(i.code));
      const sel = toAdd
        .map((c) => ({ challenge_id: chApi.challengeIdOf(sv0.recommendations, c), level: 1 }))
        .filter((x): x is { challenge_id: number; level: number } => x.challenge_id != null);
      if (sel.length) await chApi.assign(sel);
      for (const i of toStop) await chApi.modify(i.user_challenge_id, { action: "STOP" });
      if (!alive()) return;
      setS((cur) => ({ ...cur, selectedChallenges: codes }));
      await hydrate();
    },
    startSmoking: async (quitIntent, startedOn) => {
      const alive = sameSession();
      const id = chApi.challengeIdOf(serverRef.current.recommendations, "SMK-10");
      if (id == null) throw new Error("SMK-10 not recommended");
      await chApi.assign([{ challenge_id: id, quit_intention: quitIntent ? "YES" : "NO", started_on: startedOn }]);
      if (!alive()) return;
      setS((cur) => ({ ...cur, logs: { ...cur.logs, smokingStartedOn: startedOn } }));
      await hydrate();
    },
    logActivity: async (body) => {
      // 응답(구슬·safety_alert)을 먼저 돌려주고 진행 상태는 뒤에서 다시 불러온다 (SR-035 안전 안내 즉시 표시)
      const alive = sameSession();
      const r = await chApi.postActivity(body);
      if (!alive()) return r;
      reloadProgress().catch(() => undefined);
      if (r.safety_alert) hydrate().catch(() => undefined); // 응급 안내면 신체활동 챌린지 SAFETY_HOLD로 바뀜
      return r;
    },
    decideTransition: async (userChallengeId, accept) => {
      const alive = sameSession();
      const item = serverRef.current.transition?.items.find((i) => i.user_challenge_id === userChallengeId);
      await chApi.postTransition([{ user_challenge_id: userChallengeId, status: accept ? "ACCEPTED" : "DECLINED", suggestion_id: item?.suggestion_id, suggestion_type: item?.suggestion_type }]);
      const transition = await opt(chApi.getTransition());
      if (!alive()) return;
      setServer((x) => ({ ...x, transition }));
    },
    readNotification: async (id) => {
      const alive = sameSession();
      setS((cur) => ({ ...cur, readNotifications: [...new Set([...cur.readNotifications, id])] }));
      await engApi.readNotification(id);
      const notifications = await opt(engApi.listNotifications());
      if (notifications && alive()) setServer((x) => ({ ...x, notifications }));
    },
    saveNotificationSettings: async (ns) => {
      const alive = sameSession();
      const prev = sRef.current.notificationSettings;
      setS((cur) => ({ ...cur, notificationSettings: ns }));
      try {
        await engApi.putNotificationSettings(engApi.settingsToDto(serverRef.current.ntfSettings, ns));
        const st = await engApi.getNotificationSettings();
        if (alive()) setServer((x) => ({ ...x, ntfSettings: st.items }));
      } catch (e) {
        if (alive()) setS((cur) => ({ ...cur, notificationSettings: prev }));
        throw e;
      }
    },
    updateProfile: async (body) => {
      const alive = sameSession();
      const u = await authApi.updateMe(body);
      if (!alive()) return;
      setS((cur) => ({ ...cur, profile: authApi.profileFromUser(u) }));
      // RESTRICTED로 바뀌었으면 바로 제한 화면으로 (REQ-AUTH-004). 서버 안내 문구(restriction_notice)도 함께 보여 준다
      setServer((x) => ({ ...x, user: u, restrictedMsg: u.status === "RESTRICTED" ? (u.restriction_notice ?? x.restrictedMsg) : null }));
      await hydrate(); // 나이가 바뀌면 판정이 바뀔 수 있다
    },
    updateFontSize: async (v) => {
      const alive = sameSession();
      const prev = scaleFromCode(serverRef.current.user?.font_size);
      applyFontScale(v);
      try {
        const u = await authApi.updateMe({ font_size: codeFromScale(v) });
        if (alive()) setServer((x) => ({ ...x, user: u }));
      } catch (e) {
        if (alive()) applyFontScale(prev);
        throw e;
      }
    },
    withdrawAccount: async (password) => {
      const uid = serverRef.current.user?.id;
      await authApi.deleteMe(password);
      if (uid != null) clearPendingEmergency(uid);
      clearSession(); // 서버가 계정·건강정보를 파기했으니 기기에 남은 토큰·화면 상태도 비운다
    },
    loadDashboard: async () => {
      const alive = sameSession();
      const dashboard = await engApi.getDashboard("3m");
      if (!alive()) return;
      setServer((x) => ({ ...x, dashboard }));
    },
    reloadProgress,
    reload,
  };

  const value: AppState = {
    ...s,
    live: !USE_MOCK,
    restricted: USE_MOCK ? !!s.profile.birth_date && ageOn(s.profile.birth_date) < 19 : server.user?.status === "RESTRICTED",
    server,
    sv,
    login: (email, provider) => patch({ auth: { email, provider } }),
    logout: () => { if (USE_MOCK) patch({ auth: { email: null, provider: null } }); else clearSession(); },
    finishOnboarding: () => patch({ onboarded: true }),
    setProfile: (profile) => patch({ profile }),
    setAssessment: (assessment) => patch({ assessment }),
    update: (key, v) => setS((cur) => ({ ...cur, assessment: { ...cur.assessment, [key]: v } })),
    toggleChallenge: (code) =>
      setS((cur) => ({
        ...cur,
        selectedChallenges: cur.selectedChallenges.includes(code)
          ? cur.selectedChallenges.filter((c) => c !== code)
          : [...cur.selectedChallenges, code],
      })),
    setSelected: (selectedChallenges) => patch({ selectedChallenges }),
    setLogs: (fn) => setS((cur) => ({ ...cur, logs: fn(cur.logs) })),
    setJar: (jar) => patch({ jar }),
    markRead: (id) => {
      if (!USE_MOCK) { sv.readNotification(id).catch(() => { /* 읽음 표시는 실패해도 이동은 한다 */ }); return; }
      setS((cur) => ({ ...cur, readNotifications: [...new Set([...cur.readNotifications, id])] }));
    },
    setNotificationSettings: (notificationSettings) => patch({ notificationSettings }),
    resetAll: (opts) => {
      if (!USE_MOCK) { clearSession(); return; }
      setS(opts?.blank ? { ...initial(), assessment: emptyAssessment(), selectedChallenges: [], logs: emptyLogs() } : initial());
    },
    markChallengeNotice: () => {
      const uid = serverRef.current.user?.id;
      if (!USE_MOCK && uid != null) saveNoticeSeen(uid);
      patch({ challengeNoticeSeen: true });
    },
  };

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp() {
  const v = useContext(Ctx);
  if (!v) throw new Error("AppStateProvider 밖에서 useApp 호출");
  return v;
}
