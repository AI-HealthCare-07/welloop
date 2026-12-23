import { useId } from "react";
import { useNavigate } from "react-router-dom";
import { BpHoldCard, EvidenceLink, pausedText } from "./ChallengePicker";
import { boardName, ChallengeIcon } from "./challengeHeader";
// 제목·뒤로가기는 challengeHeader.tsx로 옮겼다. ChallengePicker가 이 파일을 다시 가져오며 생기던 순환 import를 끊으려고.
// 다른 화면의 import 경로는 그대로 두려고 여기서 다시 내보낸다.
export { BackBar, BackToClass, BoardTitle, boardName } from "./challengeHeader";
import { dietDayRate, glassDailyCap, type Code, type WeeklyProgress } from "../logic/challenges";
import { todayKey, weekKeys } from "../logic/dates";
import { useApp } from "../state/AppState";
import { useChallengeViews, useLiveTodayStatus, useProgress } from "../state/views";
import { SHOT, useMarblePocket, type Kind } from "./MarbleGame";
import topImg from "../assets/retro/top.jpg";
import trayImg from "../assets/retro/tray.jpg";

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

function BoardName({ code, icon }: { code: Code; icon: React.ReactNode }) {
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

/**
 * 교실·챌린지 화면에 보이는 진행. 금연은 이번 주(월~일) 출석일 ÷ 기록한 날로 보여 준다.
 * 기록하지 않은 날은 분자·분모에서 빼서 미달성으로 치지 않는다 (REQ-CHAL-006, 설계서 6.2 STREAK, #161 리뷰).
 * 기록이 하루도 없으면 rate는 null (0%가 아님, REQ-DASH-005).
 * 개근·정근 계산과 구슬은 그대로다. 서버 모드의 출석은 GET /challenges/active 의 recent_days(최근 7일)다.
 */
export function useBoardProgress(): (code: Code) => WeeklyProgress {
  const { logs } = useApp();
  const progress = useProgress();
  return (code) => {
    if (code !== "SMK-10") return progress(code);
    const week = weekKeys();
    const days = week.filter((d) => logs.smoking[d] === "NO_SMOKE").length;
    const recorded = week.filter((d) => logs.smoking[d]).length;
    // 상태 카드가 앞에 "이번 주"를 붙이므로 라벨에는 넣지 않는다 ("이번 주"가 두 번 나오지 않게)
    if (!recorded) return { value: 0, target: null, rate: null, label: "아직 기록 없음" };
    return { value: days, target: recorded, rate: days / recorded, label: `${days}일 출석 / 기록한 ${recorded}일` };
  };
}

/** 오늘 상태 · 이번 주 진행 · 근거 보기. 교실 칠판에서 빼고 각 챌린지 화면 아래에 둔다. */
export function ChallengeStatus({ code }: { code: Code }) {
  const todayStatus = useTodayStatus();
  const p = useBoardProgress()(code);
  const pct = p.rate == null ? null : Math.round(p.rate * 100); // 기록이 없으면 0%가 아니라 막대를 빼고 라벨로만 알린다 (REQ-CHAL-004)
  return (
    <div className="cstatus">
      <div className="cstatus-top">
        <span className="cstatus-today">{todayStatus(code)}</span>
        <EvidenceLink code={code} />
      </div>
      <div className="cstatus-week"><span className="dkick">이번 주</span>{p.label}</div>
      {p.target != null && pct != null && (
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
  // 칠판 순서: 금연 출석부를 맨 위로 (매일 출석하는 것부터). 나머지는 원래 순서
  const views = mine.filter((v) => !v.locked).sort((a, b) => Number(b.code === "SMK-10") - Number(a.code === "SMK-10"));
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
          <div className="chead">• 오늘의 할 일 · <span style={{ whiteSpace: "nowrap" }}>{todayLabel()}</span></div>
          <div className="crows">
            {views.length === 0 && paused.length === 0 && <p className="csub">아직 고른 챌린지가 없어요.</p>}
            {views.map((v) => {
              const p = weeklyProgress(v.code);
              return (
                <div key={v.code} className="crow" role="button" tabIndex={0}
                  onClick={() => nav(route[v.code])} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) nav(route[v.code]); }}>
                  <span className="grow">
                    <BoardName code={v.code} icon={<ChallengeIcon code={v.code} />} />
                    {/* 이번 주(월~일) 목표 대비 진행률. 기록이 없으면 0%로 보이지 않게 글로 (REQ-CHAL-004) */}
                    {(p.target != null || v.code === "SMK-10") && p.rate == null && <span className="csub cnone">아직 기록 없음</span>}
                    {p.target != null && p.rate != null && (
                      <span className="cmeterrow">
                        <span className="cmeter" aria-hidden><span style={{ width: `${p.rate * 100}%` }} /></span>
                        <span className="cpct" aria-label={`이번 주 목표의 ${Math.round(p.rate * 100)}%`}>{Math.round(p.rate * 100)}%</span>
                      </span>
                    )}
                  </span>
                  <span className="cchip">{v.game ? "체육 시간" : v.code === "DIT-10" ? "식사 시간" : "출석 체크"}</span>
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
      {/* 2026-12-18: 색인 카드 모양 2×2 메뉴 */}
      <nav className="cmenu" aria-label="챌린지 메뉴">
        {[
          { to: "/challenges/report-card", tone: "report", ic: "📒", t: "생활통지표", d: "한 주 실천 돌아보기" },
          { to: "/challenges/marbles", tone: "marble", ic: <i className="mb glass" />, t: "구슬치기", d: "모은 구슬로 한 판" },
          { to: "/challenges/pick", tone: "pick", ic: "🎯", t: "챌린지 고르기", d: "고르고 바꾸기" },
          { to: "/challenges/guide", tone: "guide", ic: "📖", t: "챌린지 안내서", d: "근거와 설명" },
        ].map((m) => (
          <button key={m.to} className={`cmenu-card ${m.tone}`} onClick={() => nav(m.to)}>
            <span className="cmenu-ic" aria-hidden>{m.ic}</span>
            <b>{m.t}</b>
            <span className="cmenu-d">{m.d}</span>
          </button>
        ))}
      </nav>
    </>
  );
}

// 주머니 그림에 들어가는 구슬 자리 (아래 줄부터 4·3·4·3개). 이보다 많으면 주머니는 가득 찬 채로 두고 숫자로만 보여 준다.
const POUCH_SLOTS = [[4, 150], [3, 129], [4, 108], [3, 87]].flatMap(([n, y]) =>
  Array.from({ length: n }, (_, i) => ({ x: 80 + (i - (n - 1) / 2) * 23, y })));
const POUCH_BODY = "M46 46 C22 62 12 98 16 136 C19 160 40 168 80 168 C120 168 141 160 144 136 C148 98 138 62 114 46 Z";

/** 비치는 망사 주머니 안에 지금 가진 구슬 수만큼 구슬을 그린다. 자리(14개)를 넘으면 가득 찬 주머니만 그린다. */
function PouchSvg({ kind, count }: { kind: Kind; count: number }) {
  const id = useId();
  const [hi, lo] = SHOT[kind].c;
  return (
    <svg className="pouchimg" viewBox="0 0 160 180" role="img" aria-label={`${SHOT[kind].name} 주머니, ${count}개`}>
      <defs>
        <radialGradient id={`${id}m`} cx=".35" cy=".3" r=".75"><stop offset="0" stopColor="#fff" /><stop offset=".5" stopColor={hi} /><stop offset="1" stopColor={lo} /></radialGradient>
        <linearGradient id={`${id}b`} x1="0" x2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".5" /><stop offset=".5" stopColor="#fff" stopOpacity=".08" /><stop offset="1" stopColor="#dfe6ea" stopOpacity=".5" />
        </linearGradient>
        <pattern id={`${id}p`} width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 4L4 0" stroke="#8a99a5" strokeWidth=".5" opacity=".22" /></pattern>
      </defs>
      <ellipse cx="80" cy="172" rx="56" ry="6" fill="#5b3a1e" opacity=".18" />
      <path d={POUCH_BODY} fill="#f4f7f9" opacity=".75" />
      {POUCH_SLOTS.slice(0, count).map((p, i) => (
        <g key={i}>
          <ellipse cx={p.x} cy={p.y + 8.8} rx="9.4" ry="3.3" fill="#000" opacity=".12" />
          <circle cx={p.x} cy={p.y} r="11" fill={`url(#${id}m)`} />
          <ellipse cx={p.x - 3.9} cy={p.y - 4.4} rx="3.5" ry="2.4" fill="#fff" opacity=".85" transform={`rotate(-30 ${p.x - 3.9} ${p.y - 4.4})`} />
        </g>
      ))}
      <path d={POUCH_BODY} fill={`url(#${id}b)`} />
      <path d={POUCH_BODY} fill={`url(#${id}p)`} />
      <path d="M58 52 C50 90 48 130 54 164 M80 54 V166 M102 52 C110 90 112 130 106 164" stroke="#fff" strokeWidth="2" opacity=".3" fill="none" />
      <path d={POUCH_BODY} fill="none" stroke="#b9c3ca" strokeWidth="1.6" />
      {/* 오므린 윗부분과 빨간 끈 리본 */}
      <path d="M46 46 C38 34 30 22 40 14 C48 24 52 10 62 12 C66 22 72 6 80 10 C88 6 94 22 98 12 C108 10 112 24 120 14 C130 22 122 34 114 46 Z" fill="#f7f9fa" stroke="#b9c3ca" strokeWidth="1.6" />
      <path d="M46 46 Q80 56 114 46" fill="none" stroke="#c0392b" strokeWidth="4" strokeLinecap="round" />
      <path d="M80 50 q-14 -10 -18 2 q8 6 18 -2 q14 -10 18 2 q-8 6 -18 -2" fill="#e05a4b" stroke="#a93226" strokeWidth="1.2" />
      <path d="M80 50 q-4 14 -10 24 M80 50 q4 14 10 24" stroke="#c0392b" strokeWidth="2.2" fill="none" strokeLinecap="round" />
      <circle cx="70" cy="75" r="3" fill="#f4d03f" stroke="#b7950b" /><circle cx="90" cy="75" r="3" fill="#f4d03f" stroke="#b7950b" />
    </svg>
  );
}

/** 구슬 주머니 (설계서 6.6). 숫자는 지금 주머니에 있는 구슬(구슬치기에 쓴 만큼 빠짐). framed면 교실 액자 안에 들어가므로 카드 틀을 두지 않는다. */
export function MarbleBag({ title = "구슬 주머니", note = "실천하면 모여요", framed = false }: { title?: string; note?: string; framed?: boolean }) {
  const { server } = useApp();
  const m = useMarblePocket(); // 서버 모드: GET /marbles − 구슬치기에 쓴 구슬 (구슬치기 화면과 같은 값)
  const cap = server.marbles?.today_glass_status.daily_limit ?? glassDailyCap();
  const items: { kind: Kind; name: string; desc: string }[] = [
    { kind: "glass", name: "유리구슬", desc: `게임 한 판마다 · 하루 ${cap}개까지` },
    { kind: "cider", name: "사이다 구슬", desc: "도시락 확인한 날" },
    { kind: "amber", name: "호박색 구슬", desc: "개근 5일 · 정근 100일" },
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
            <div className="pframe"><PouchSvg kind={x.kind} count={m.left[x.kind]} /></div>
            <b>{m.left[x.kind]}</b>
            <span>{x.name}</span>
            <span className="how">{x.desc}</span>
          </div>
        ))}
      </div>
      <p className="sub" style={{ margin: 0 }}>
        모은 구슬 {m.total}개 · 구슬치기에 쓰면 주머니에서 빠져요. 모은 구슬 수는 그대로예요.
      </p>
    </>
  );
  return framed ? body : <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>{body}</div>;
}
