import { createContext, useContext, useState, type ReactNode } from "react";
import type { Assessment, Profile } from "../types";
import { defaultAssessment, defaultProfile } from "../mocks/data";

interface AppState {
  profile: Profile;
  setProfile: (p: Profile) => void;
  assessment: Assessment;
  setAssessment: (a: Assessment) => void;
  update: <K extends keyof Assessment>(key: K, value: Assessment[K]) => void;
  selectedChallenges: string[];
  toggleChallenge: (code: string) => void;
}

const Ctx = createContext<AppState | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState(defaultProfile);
  const [assessment, setAssessment] = useState(defaultAssessment);
  const [selectedChallenges, setSelected] = useState<string[]>(["DIT-10"]);

  const update: AppState["update"] = (key, value) => setAssessment((a) => ({ ...a, [key]: value }));
  const toggleChallenge = (code: string) =>
    setSelected((s) => (s.includes(code) ? s.filter((c) => c !== code) : [...s, code]));

  return (
    <Ctx.Provider value={{ profile, setProfile, assessment, setAssessment, update, selectedChallenges, toggleChallenge }}>
      {children}
    </Ctx.Provider>
  );
}

export function useApp() {
  const v = useContext(Ctx);
  if (!v) throw new Error("AppStateProvider 밖에서 useApp 호출");
  return v;
}
