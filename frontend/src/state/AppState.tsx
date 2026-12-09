import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Assessment, Challenge, Checkup, PracticeLogs, Profile, YesNoUnknown } from "../types";
import { defaultAssessment, defaultProfile, seededLogs } from "../mocks/data";
import { USE_MOCK, getToken, setOnAuthLost } from "../api/client";
import * as authApi from "../api/auth";
import * as asmtApi from "../api/assessment";
import * as logApi from "../api/healthLogs";
import * as chApi from "../api/challenges";
import * as engApi from "../api/engagement";
import type {
  ActiveList, ActivityLogRequest, ActivityLogResponse, BpHoldDto, BpLogRequest, BpLogSaved, CheckupItem, CheckupSaveResponse,
  ConsentList, ConsentType, Dashboard, Determination, GamificationSummary, HealthLog, Marbles, NotificationList,
  NotificationSetting, Questionnaire, Recommendations, TransitionList, UserInfo,
} from "../api/types";
import { todayKey } from "../logic/dates";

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
  cameraNoticeSeen: boolean;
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
  active: ActiveList | null;
  marbles: Marbles | null;
  gamification: GamificationSummary | null;
  transition: TransitionList | null;
  notifications: NotificationList | null;
  ntfSettings: NotificationSetting[];
  hold: BpHoldDto | null;
  dashboard: Dashboard | null;
}

/** 서버 호출 동작. 실패하면 ApiError를 던지고, 화면은 detail(한국어)을 안내 문구로 보여 준다. */
export interface ServerActions {
  signIn: (email: string, password: string) => Promise<{ onboarded: boolean }>;
  signUp: (email: string, password: string, profile: Profile) => Promise<void>;
  saveConsents: (privacy: boolean, health: boolean) => Promise<void>;
  setConsent: (type: ConsentType, agreed: boolean) => Promise<void>;
  submitAssessment: (a: Assessment, confirm: boolean) => Promise<void>;
  saveCheckup: (c: Checkup, confirm: boolean) => Promise<CheckupSaveResponse>;
  deleteCheckup: (recordId: number) => Promise<void>;
  setMedication: (v: YesNoUnknown) => Promise<void>;
  addBp: (body: BpLogRequest) => Promise<BpLogSaved>;
  addHealthLog: (body: { log_date: string; weight?: number | null; waist_size?: number | null; confirm_extreme_value?: boolean }) => Promise<HealthLog>;
  resumeHold: () => Promise<void>;
  commitChallenges: (codes: Code[]) => Promise<void>;
  startSmoking: (quitIntent: boolean, startedOn: string) => Promise<void>;
  logActivity: (body: ActivityLogRequest) => Promise<ActivityLogResponse>;
  decideTransition: (userChallengeId: number, accept: boolean) => Promise<void>;
  readNotification: (id: number) => Promise<void>;
  saveNotificationSettings: (s: NotificationSettings) => Promise<void>;
  updateBirth: (birth: string) => Promise<void>;
  loadDashboard: () => Promise<void>;
  /** 진행·구슬·생활통지표만 다시 불러오기 (실천 기록 뒤) */
  reloadProgress: () => Promise<void>;
  /** 전부 다시 불러오기 */
  reload: () => Promise<void>;
}

interface AppState extends Persisted {
  /** 실제 서버 연결 모드 (VITE_USE_MOCK=false) */
  live: boolean;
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
  markCameraNotice: () => void;
  markRead: (id: number) => void;
  setNotificationSettings: (s: NotificationSettings) => void;
  resetAll: () => void;
  markChallengeNotice: () => void;
}

const KEY = "welloop-proto-v2";
const LIVE_UI_KEY = "welloop-live-ui"; // 서버 모드에서도 기기에만 두는 화면 설정(안내 확인 여부)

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
  cameraNoticeSeen: false,
  readNotifications: [],
  notificationSettings: { challenge: true, record: true, checkup: true, weekly: true },
});

const emptyServer = (booting = false): ServerState => ({
  booting, user: null, consents: null, questionnaire: null, checkupItems: [], determination: null, recommendations: null,
  active: null, marbles: null, gamification: null, transition: null, notifications: null, ntfSettings: [], hold: null, dashboard: null,
});

function load(): Persisted {
  if (!USE_MOCK) {
    try {
      const ui = JSON.parse(localStorage.getItem(LIVE_UI_KEY) ?? "{}");
      return { ...initial(), cameraNoticeSeen: !!ui.cameraNoticeSeen, challengeNoticeSeen: !!ui.challengeNoticeSeen };
    } catch { return initial(); }
  }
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
    try {
      if (USE_MOCK) localStorage.setItem(KEY, JSON.stringify(s));
      else localStorage.setItem(LIVE_UI_KEY, JSON.stringify({ cameraNoticeSeen: s.cameraNoticeSeen, challengeNoticeSeen: s.challengeNoticeSeen }));
    } catch { /* 무시 */ }
  }, [s]);

  const patch = (p: Partial<Persisted>) => setS((cur) => ({ ...cur, ...p }));

  const clearSession = useCallback(() => {
    authApi.logout();
    setServer(emptyServer());
    setS((cur) => ({ ...initial(), cameraNoticeSeen: cur.cameraNoticeSeen, challengeNoticeSeen: cur.challengeNoticeSeen }));
  }, []);

  // ── 서버에서 불러오기 (hydrate) ──
  const hydrate = useCallback(async (): Promise<Persisted> => {
    const user = await authApi.getMe();
    const consents = await opt(asmtApi.getConsents());
    const health = !!consents?.items.find((c) => c.consent_type === "HEALTH_DATA")?.agreed;
    const [questionnaire, checkups, determination, bp, hl, hold, rec, active, marbles, gamification, transition, notifications, settings] = await Promise.all([
      health ? opt(asmtApi.getLatestQuestionnaire()) : null,
      health ? opt(asmtApi.listCheckups()) : null,
      health ? opt(asmtApi.getLatestDetermination()) : null,
      health ? opt(logApi.listBpLogs()) : null,
      health ? opt(logApi.listHealthLogs()) : null,
      health ? opt(logApi.getHold()) : null,
      health ? opt(chApi.getRecommendations()) : null,
      opt(chApi.getActive()),
      opt(chApi.getMarbles()),
      opt(chApi.getGamification()),
      opt(chApi.getTransition()),
      opt(engApi.listNotifications()),
      opt(engApi.getNotificationSettings()),
    ]);
    const smk = active?.items.find((i) => i.code === "SMK-10" && i.status !== "ENDED");
    const cur = sRef.current;
    const quitIntent = smk ? smk.quit_intention !== "NO" : null;
    const assessment = asmtApi.assessmentFromServer({ base: emptyAssessment(), consents, questionnaire, checkups: checkups?.items ?? [], quitIntent });
    const activeCodes = (active?.items ?? []).filter((i) => i.status !== "ENDED").map((i) => i.code);
    // SMK-10은 금연 의향을 받는 시작 화면에서 배정하므로, 골랐지만 아직 시작 전이면 기기 선택에 남겨 둔다
    const pendingSmk = cur.selectedChallenges.includes("SMK-10") && !smk && assessment.smoking ? (["SMK-10"] as Code[]) : [];
    const t = todayKey();
    const smoking = { ...cur.logs.smoking };
    if (smk?.today_is_done != null) smoking[t] = smk.today_is_done ? "NO_SMOKE" : "SMOKED";
    const logs: PracticeLogs = {
      ...emptyLogs(),
      ...logApi.logsFromServer(bp?.items ?? [], hl?.items ?? []),
      smoking,
      smokingStartedOn: cur.logs.smokingStartedOn,
      bpHold: logApi.holdFromDto(hold),
    };
    const next: Persisted = {
      ...cur,
      auth: { email: user.email, provider: "EMAIL" },
      onboarded: !!questionnaire || !!consents?.items.find((c) => c.consent_type === "PRIVACY_GENERAL")?.agreed,
      profile: authApi.profileFromUser(user),
      assessment,
      selectedChallenges: [...new Set([...activeCodes, ...pendingSmk])],
      logs,
      readNotifications: (notifications?.items ?? []).filter((n) => n.is_read).map((n) => n.notification_id),
      notificationSettings: settings ? engApi.settingsFromDto(settings.items) : cur.notificationSettings,
    };
    setServer((x) => ({
      ...x, booting: false, user, consents, questionnaire, checkupItems: checkups?.items ?? [], determination, recommendations: rec,
      active, marbles, gamification, transition, notifications, ntfSettings: settings?.items ?? [], hold,
    }));
    setS(next);
    return next;
  }, []);

  useEffect(() => {
    if (USE_MOCK) return;
    setOnAuthLost(() => clearSession());
    if (getToken()) hydrate().catch(() => clearSession());
    return () => setOnAuthLost(null);
  }, [hydrate, clearSession]);

  const reloadProgress = useCallback(async () => {
    const [active, marbles, gamification] = await Promise.all([opt(chApi.getActive()), opt(chApi.getMarbles()), opt(chApi.getGamification())]);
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
    saveConsents: async (privacy, health) => {
      await asmtApi.postConsents([{ type: "PRIVACY_GENERAL", agreed: privacy }, { type: "HEALTH_DATA", agreed: health }]);
      const consents = await asmtApi.getConsents();
      setServer((x) => ({ ...x, consents }));
      setS((cur) => ({ ...cur, assessment: { ...cur.assessment, consent_health_data: health } }));
    },
    setConsent: async (type, agreed) => {
      await asmtApi.postConsents([{ type, agreed }]);
      // 건강정보 철회면 서버가 건강정보·파생정보를 즉시 파기한다 → 기기 상태도 비우고 다시 불러온다
      if (type === "HEALTH_DATA" && !agreed) setS((cur) => ({ ...cur, assessment: emptyAssessment(), logs: emptyLogs(), selectedChallenges: [], jar: { moved: 0, balance: 0 } }));
      await hydrate();
    },
    submitAssessment: async (a, confirm) => {
      await asmtApi.postQuestionnaire(asmtApi.questionnaireFromAssessment(a, confirm));
      await hydrate();
    },
    saveCheckup: async (c, confirm) => {
      // 같은 검사일 기록이 있으면 고치고(PATCH), 새 검사일이면 쌓는다(POST, REQ-LOG-003)
      const same = serverRef.current.checkupItems.find((r) => r.checkup_date === c.exam_date);
      const r = same ? await asmtApi.updateCheckup(same.record_id, c, confirm) : await asmtApi.createCheckup(c, confirm);
      await hydrate();
      return r;
    },
    deleteCheckup: async (id) => { await asmtApi.deleteCheckup(id); await hydrate(); },
    setMedication: async (v) => {
      const prev = sRef.current.assessment.lipid_med;
      setS((cur) => ({ ...cur, assessment: { ...cur.assessment, lipid_med: v } })); // 낙관적 반영, 실패하면 되돌린다
      try {
        await asmtApi.patchMedication(v);
      } catch (e) {
        setS((cur) => ({ ...cur, assessment: { ...cur.assessment, lipid_med: prev } }));
        throw e;
      }
      await hydrate(); // 복약이 바뀌면 서버가 판정을 다시 한다
    },
    addBp: async (body) => {
      const r = await logApi.createBpLog(body);
      await hydrate();
      return r;
    },
    addHealthLog: async (body) => {
      const r = await logApi.createHealthLog(body);
      await hydrate();
      return r;
    },
    resumeHold: async () => {
      const h = await logApi.resumeConfirm();
      setS((cur) => ({ ...cur, logs: { ...cur.logs, bpHold: null, bpResumeConfirmedOn: todayKey() } }));
      setServer((x) => ({ ...x, hold: h }));
      await hydrate();
    },
    commitChallenges: async (codes) => {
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
      setS((cur) => ({ ...cur, selectedChallenges: codes }));
      await hydrate();
    },
    startSmoking: async (quitIntent, startedOn) => {
      const id = chApi.challengeIdOf(serverRef.current.recommendations, "SMK-10");
      if (id == null) throw new Error("SMK-10 not recommended");
      await chApi.assign([{ challenge_id: id, quit_intention: quitIntent ? "YES" : "NO", started_on: startedOn }]);
      setS((cur) => ({ ...cur, logs: { ...cur.logs, smokingStartedOn: startedOn } }));
      await hydrate();
    },
    logActivity: async (body) => {
      const r = await chApi.postActivity(body);
      await reloadProgress();
      return r;
    },
    decideTransition: async (userChallengeId, accept) => {
      const item = serverRef.current.transition?.items.find((i) => i.user_challenge_id === userChallengeId);
      await chApi.postTransition([{ user_challenge_id: userChallengeId, status: accept ? "ACCEPTED" : "DECLINED", suggestion_id: item?.suggestion_id, suggestion_type: item?.suggestion_type }]);
      const transition = await opt(chApi.getTransition());
      setServer((x) => ({ ...x, transition }));
    },
    readNotification: async (id) => {
      setS((cur) => ({ ...cur, readNotifications: [...new Set([...cur.readNotifications, id])] }));
      await engApi.readNotification(id);
      const notifications = await opt(engApi.listNotifications());
      if (notifications) setServer((x) => ({ ...x, notifications }));
    },
    saveNotificationSettings: async (ns) => {
      const prev = sRef.current.notificationSettings;
      setS((cur) => ({ ...cur, notificationSettings: ns }));
      try {
        await engApi.putNotificationSettings(engApi.settingsToDto(serverRef.current.ntfSettings, ns));
        const st = await engApi.getNotificationSettings();
        setServer((x) => ({ ...x, ntfSettings: st.items }));
      } catch (e) {
        setS((cur) => ({ ...cur, notificationSettings: prev }));
        throw e;
      }
    },
    updateBirth: async (birth) => {
      const u = await authApi.updateMe({ birth_date: birth });
      setS((cur) => ({ ...cur, profile: authApi.profileFromUser(u) }));
      await hydrate(); // 나이가 바뀌면 판정이 바뀔 수 있다
    },
    loadDashboard: async () => {
      const dashboard = await engApi.getDashboard("3m");
      setServer((x) => ({ ...x, dashboard }));
    },
    reloadProgress,
    reload,
  };

  const value: AppState = {
    ...s,
    live: !USE_MOCK,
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
    markCameraNotice: () => patch({ cameraNoticeSeen: true }),
    markRead: (id) => {
      if (!USE_MOCK) { sv.readNotification(id).catch(() => { /* 읽음 표시는 실패해도 이동은 한다 */ }); return; }
      setS((cur) => ({ ...cur, readNotifications: [...new Set([...cur.readNotifications, id])] }));
    },
    setNotificationSettings: (notificationSettings) => patch({ notificationSettings }),
    resetAll: () => { if (USE_MOCK) setS(initial()); else clearSession(); },
    markChallengeNotice: () => patch({ challengeNoticeSeen: true }),
  };

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp() {
  const v = useContext(Ctx);
  if (!v) throw new Error("AppStateProvider 밖에서 useApp 호출");
  return v;
}
