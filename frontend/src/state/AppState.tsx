import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Assessment, Challenge, PracticeLogs, Profile } from "../types";
import { defaultAssessment, defaultProfile, seededLogs } from "../mocks/data";

// 백엔드 연결 전 프로토타입 상태. 새로고침해도 남도록 이 브라우저의 localStorage에만 저장한다(가짜 데이터).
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

interface AppState extends Persisted {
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

const initial = (): Persisted => ({
  auth: { email: null, provider: null },
  onboarded: false,
  profile: defaultProfile,
  assessment: defaultAssessment,
  selectedChallenges: ["DIT-10"],
  logs: seededLogs,
  jar: { moved: 0, balance: 0 },
  cameraNoticeSeen: false,
  readNotifications: [],
  notificationSettings: { challenge: true, record: true, checkup: true, weekly: true },
});

function load(): Persisted {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) return { ...initial(), ...JSON.parse(raw) };
  } catch { /* 저장소를 못 쓰면 기본값 */ }
  return initial();
}

const Ctx = createContext<AppState | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Persisted>(load);
  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* 무시 */ }
  }, [s]);

  const patch = (p: Partial<Persisted>) => setS((cur) => ({ ...cur, ...p }));

  const value: AppState = {
    ...s,
    login: (email, provider) => patch({ auth: { email, provider } }),
    logout: () => patch({ auth: { email: null, provider: null } }),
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
    markRead: (id) => setS((cur) => ({ ...cur, readNotifications: [...new Set([...cur.readNotifications, id])] })),
    setNotificationSettings: (notificationSettings) => patch({ notificationSettings }),
    resetAll: () => setS(initial()),
    markChallengeNotice: () => patch({ challengeNoticeSeen: true }),
  };

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp() {
  const v = useContext(Ctx);
  if (!v) throw new Error("AppStateProvider 밖에서 useApp 호출");
  return v;
}
