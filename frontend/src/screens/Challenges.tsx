import { useNavigate } from "react-router-dom";
import { BpHoldCard, EvidenceLink, challengeIcon, pausedText } from "./ChallengePicker";
import { dietDayRate, glassDailyCap, type Code, type WeeklyProgress } from "../logic/challenges";
import { todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";
import { useChallengeViews, useLiveTodayStatus, useMarbles, useProgress } from "../state/views";
import topImg from "../assets/retro/top.jpg";
import trayImg from "../assets/retro/tray.jpg";
import glassImg from "../assets/retro/c_glass.png";
import ciderImg from "../assets/retro/c_cider.png";
import amberImg from "../assets/retro/c_amber.png";

function todayLabel() {
  const d = new Date();
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${"일월화수목금토"[d.getDay()]})`;
}

const route: Record<Code, string> = {
  "DIT-10": "/challenges/diet",
  "SMK-10": "/challenges/smoking",
  "ACT-11": "/challenges/play/ACT-11",
  "ACT-12": "/challenges/play/ACT-12",
  "ACT-13": "/challenges/play/ACT-13",
};

/** 칠판에 쓰는 이름: 놀이 이름 + 작은 글씨로 실제 챌린지 이름 */
export const boardName: Record<Code, [string, string]> = {
  "DIT-10": ["양은 도시락", "식단사진기록"],
  "SMK-10": ["금연 출석부", "금연연속일수"],
  "ACT-11": ["연탄 부수기", "제자리 걷기"],
  "ACT-12": ["딱지 치기", "의자 앉았다 일어나기"],
  "ACT-13": ["칠판 지우기", "앉아서 팔 운동"],
};

/** 챌린지 화면 제목: 교실 칠판과 같은 이름 + 작은 글씨 */
export function BoardTitle({ code }: { code: Code }) {
  const [name, sub] = boardName[code];
  return <>{name} <small className="titlesub">{sub}</small></>;
}

function BoardName({ code, icon }: { code: Code; icon: string }) {
  const [name, sub] = boardName[code];
  return <span className="cname">{icon} {name} <small className="cnamesub">{sub}</small></span>;
}

function useTodayStatus() {
  const { logs } = useApp();
  const liveStatus = useLiveTodayStatus();
  const t = todayKey();
  return (code: Code): string => {
    if (liveStatus) return liveStatus(code);
    if (code === "DIT-10") { const r = dietDayRate(logs.diet[t]); return r == null ? "오늘 확인 전" : `오늘 ${Math.round(r * 5)}/5 지켰어요`; }
    if (code === "SMK-10") return logs.smoking[t] === "NO_SMOKE" ? "오늘 출석" : logs.smoking[t] === "SMOKED" ? "다시 시작해요" : "오늘 기록 전";
    const n = logs.rounds[t]?.[code] ?? 0;
    return n ? `오늘 ${n}판` : "오늘 아직";
  };
}

/** 챌린지 화면 제목 앞 "←" 뒤로가기. 브라우저 기록과 상관없이 항상 교실(챌린지 탭 첫 화면)로 간다. */
export function BackBar() {
  const nav = useNavigate();
  return (
    <button className="backbtn" aria-label="교실로 돌아가기" onClick={() => nav("/challenges")}>
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden><path d="M20 12H5M11 5l-7 7 7 7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </button>
  );
}

/** 챌린지 화면 맨 아래 교실로 돌아가기 */
export function BackToClass() {
  const nav = useNavigate();
  return <button className="link" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>;
}

/**
 * 교실·챌린지 화면에 보이는 진행. 금연은 이번 주(월~일) 출석일 ÷ 기록한 날로 보여 준다.
 * 기록하지 않은 날은 분자·분모에서 빼서 미달성으로 치지 않는다 (REQ-CHAL-006, 설계서 6.2 STREAK, #161 리뷰).
 * 기록이 하루도 없으면 rate는 null (0%가 아님, REQ-DASH-005).
 * 개근·정근 계산과 구슬은 그대로다. 서버 모드는 날짜별 출석 조회 API가 없어 이 기기에 남긴 기록만 센다.
 */
export function useBoardProgress(): (code: Code) => WeeklyProgress {
  const { logs } = useApp();
  const progress = useProgress();
  return (code) => {
    if (code !== "SMK-10") return progress(code);
    const week = weekKeys();
    const days = week.filter((d) => logs.smoking[d] === "NO_SMOKE").length;
    const recorded = week.filter((d) => logs.smoking[d]).length;
    if (!recorded) return { value: 0, target: null, rate: null, label: "이번 주 기록 전" };
    return { value: days, target: recorded, rate: days / recorded, label: `${days}일 출석 / 기록한 ${recorded}일` };
  };
}

/** 오늘 상태 · 이번 주 진행 · 근거 보기. 교실 칠판에서 빼고 각 챌린지 화면 아래에 둔다. */
export function ChallengeStatus({ code }: { code: Code }) {
  const todayStatus = useTodayStatus();
  const p = useBoardProgress()(code);
  const pct = Math.round((p.rate ?? 0) * 100);
  return (
    <div className="cstatus">
      <div className="cstatus-top">
        <span className="cstatus-today">{todayStatus(code)}</span>
        <EvidenceLink code={code} />
      </div>
      <div className="cstatus-week"><span className="dkick">이번 주</span>{p.label}</div>
      {p.target != null && (
        <div className="cstatus-bar">
          <span className="cstatus-meter" aria-hidden><span style={{ width: `${pct}%` }} /></span>
          <b aria-label={`이번 주 목표의 ${pct}%`}>{pct}%</b>
        </div>
      )}
    </div>
  );
}

// 챌린지 탭 "우리 반 교실" (설계서 v0.3 5.8). 뉴트로 테마는 이 탭에만 쓴다.
export default function Challenges() {
  const nav = useNavigate();
  const { selectedChallenges } = useApp();
  const mine = useChallengeViews().filter((v) => selectedChallenges.includes(v.code));
  const views = mine.filter((v) => !v.locked);
  const paused = mine.filter((v) => v.locked); // 안전 조건으로 잠긴 고른 챌린지: 조용히 빼지 않고 안내 (REQ-CHAL-008)
  const weeklyProgress = useBoardProgress(); // 서버 모드: GET /challenges/active (금연은 이번 주 출석)

  return (
    <>
      {/* 칠판 교실 (데모 디자인). 문구는 프로토타입 그대로 */}
      <div className="classroom">
        <img className="ctop" src={topImg} alt="" />
        <div className="cboard">
          <h1 className="ctitle">우리 반 교실</h1>
          <p className="clead">오늘 할 일을 칠판에 적어 뒀어요.</p>
          <div className="chead">• 오늘의 할 일 · {todayLabel()}</div>
          <div className="crows">
            {views.length === 0 && paused.length === 0 && <p className="csub">아직 고른 챌린지가 없어요.</p>}
            {views.map((v) => {
              const p = weeklyProgress(v.code);
              return (
                <div key={v.code} className="crow" role="button" tabIndex={0}
                  onClick={() => nav(route[v.code])} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) nav(route[v.code]); }}>
                  <span className="grow">
                    <BoardName code={v.code} icon={challengeIcon[v.category]} />
                    {/* 이번 주(월~일) 목표 대비 진행률 */}
                    {p.target != null && (
                      <span className="cmeterrow">
                        <span className="cmeter" aria-hidden><span style={{ width: `${(p.rate ?? 0) * 100}%` }} /></span>
                        <span className="cpct" aria-label={`이번 주 목표의 ${Math.round((p.rate ?? 0) * 100)}%`}>{Math.round((p.rate ?? 0) * 100)}%</span>
                      </span>
                    )}
                  </span>
                  <span className="cchip">{v.game ? "한 판 하기" : v.code === "DIT-10" ? "기록하기" : "출석"}</span>
                </div>
              );
            })}
            {/* 안전 조건으로 잠긴 고른 챌린지: 조용히 빼지 않고 쉬는 이유를 보여 준다 (REQ-CHAL-008) */}
            {paused.map((v) => (
              <div key={v.code} className="crow paused">
                <span className="grow">
                  <BoardName code={v.code} icon="🔒" />
                  <span className="csub">{pausedText(v)}</span>
                  <span className="csub">{v.locked}</span>
                </span>
                <span className="cchip">쉬는 중</span>
              </div>
            ))}
          </div>
        </div>
        <img className="ctray" src={trayImg} alt="" />
        <div className="cframe"><div className="cpaper"><MarbleBag framed /></div></div>
      </div>

      <BpHoldCard />
      <div className="choices">
        <button className="ghost" onClick={() => nav("/challenges/pick")}>챌린지 고르기·바꾸기 →</button>
        <button className="ghost" onClick={() => nav("/challenges/report-card")}>생활통지표 보기 →</button>
        <button className="ghost" onClick={() => nav("/challenges/guide")}>챌린지 안내서 (근거·설명) →</button>
        <button className="ghost" onClick={() => nav("/community")}>커뮤니티 (P2 준비 중) →</button>
      </div>
    </>
  );
}

/** 구슬 주머니 (설계서 6.6). framed면 교실 액자 안에 들어가므로 카드 틀을 두지 않는다. */
export function MarbleBag({ title = "구슬 주머니", note = "실천하면 모여요", framed = false }: { title?: string; note?: string; framed?: boolean }) {
  const { server } = useApp();
  const m = useMarbles(); // 서버 모드: GET /marbles
  const cap = server.marbles?.today_glass_status.daily_limit ?? glassDailyCap();
  const items = [
    { kind: "유리구슬", count: m.glass, desc: `게임 한 판마다 · 하루 ${cap}개까지`, img: glassImg },
    { kind: "사이다 구슬", count: m.cider, desc: "도시락 확인한 날", img: ciderImg },
    { kind: "호박색 구슬", count: m.amber, desc: "개근 5일 · 정근 100일", img: amberImg },
  ];
  const body = (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <h2>{title}</h2>
        <span className="sub" style={{ margin: 0 }}>{note}</span>
      </div>
      <div className="pouches">
        {items.map((x) => (
          <div key={x.kind} className="pouchbox">
            <div className="pframe"><img className="pouchimg" src={x.img} alt={`${x.kind} 주머니`} /></div>
            <b>{x.count}</b>
            <span>{x.kind}</span>
            <span className="how">{x.desc}</span>
          </div>
        ))}
      </div>
      <p className="sub" style={{ margin: 0 }}>
        모은 구슬 {m.total}개 · 돈이나 경품으로 바꾸지 않고, 모은 구슬 수는 줄지 않아요.
      </p>
    </>
  );
  return framed ? body : <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>{body}</div>;
}
