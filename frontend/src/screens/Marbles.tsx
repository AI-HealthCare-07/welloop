import { useId } from "react";
import { glassDailyCap } from "../logic/challenges";
import { useApp } from "../state/AppState";
import { isDemo } from "../state/views";
import { BackBar } from "./Challenges";
import { MarbleGame, useMarblePocket } from "./MarbleGame";

// 구슬치기 화면 (챌린지 맨 아래에서 들어온다). 2026-12-18: 커뮤니티 탭에서 떼어 챌린지 쪽으로 옮겼다 (구슬은 챌린지 실천으로 모으고 게시판과는 따로 쓰여서).
// - 구슬: MVP는 누적 획득 구슬(줄지 않음)만 보여준다 (REQ-GAME-005, 12/8 팀 논의).
//   항아리 옮기기·삼각형 따먹기(친구 구슬 걸기)는 12/8 기준에 맞지 않아 뺐다.
// - 구슬 왕: 무료 던지기로 동그라미 밖에 보낸 구슬 수로 매긴다(주간·월간, 친구 안에서만). 승리구슬·사용 가능 구슬
//   던지기는 넣지 않는다 (설계서 6.6, #160·#175). 값은 MarbleGame.tsx의 weekFree·monthFree다.
// - 구슬치기(REQ-GAME-006, P2)는 MarbleGame.tsx(#154). 하루 3번 무료, 이후 챌린지 구슬 1개씩. 누적 구슬은 줄지 않는다.

const MK = ["glass", "cider", "amber"] as const;
type MarbleKind = (typeof MK)[number];
const MCOL: Record<MarbleKind, [string, string, string]> = {
  glass: ["#e6f6ff", "#5aa4d8", "#2c6aa6"], cider: ["#ecffe9", "#5cc06a", "#2f8a40"], amber: ["#fff1d0", "#f0a030", "#c06a10"],
};
const MNAME: Record<MarbleKind, string> = { glass: "유리구슬", cider: "사이다 구슬", amber: "호박색 구슬" };
const JAR = "M40 22 H80 V30 C80 34 100 38 102 56 V108 C102 118 96 122 86 122 H34 C24 122 18 118 18 108 V56 C20 38 40 34 40 30 Z";

/** 항아리 그림 (예전 데모 디자인). 구슬은 색 비율대로 최대 36개까지 그린다. */
function JarSvg({ counts }: { counts: Record<MarbleKind, number> }) {
  const id = useId();
  const tot = counts.glass + counts.cider + counts.amber;
  const show = Math.min(tot, 40); // 항아리에 그리는 건 40개까지, 나머지는 옆 숫자로
  const seq: MarbleKind[] = [];
  MK.forEach((k) => { const n = tot ? Math.round((show * counts[k]) / tot) : 0; for (let i = 0; i < n && seq.length < show; i++) seq.push(k); });
  let seed = 7;
  const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
  for (let i = seq.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [seq[i], seq[j]] = [seq[j], seq[i]]; } // 종류가 섞여 보이게
  const balls = seq.map((k, i) => { const row = Math.floor(i / 7), col = i % 7; return { x: 26 + col * 11.2 + (row % 2) * 5.6 + (rnd() - 0.5) * 1.5, y: 114 - row * 10.2, k }; });
  return (
    <svg className="jar" viewBox="0 0 120 134" role="img" aria-label={`모은 구슬 ${tot}개`}>
      <defs>
        <clipPath id={`${id}c`}><path d={JAR} /></clipPath>
        {MK.map((k) => (
          <radialGradient key={k} id={`${id}${k}`} cx=".35" cy=".3" r=".75">
            <stop offset="0" stopColor={MCOL[k][0]} /><stop offset=".5" stopColor={MCOL[k][1]} /><stop offset="1" stopColor={MCOL[k][2]} />
          </radialGradient>
        ))}
        <linearGradient id={`${id}g`} x1="0" x2="1">
          <stop offset="0" stopColor="#d7eef5" stopOpacity=".55" /><stop offset=".45" stopColor="#fff" stopOpacity=".15" /><stop offset="1" stopColor="#b9d7e2" stopOpacity=".6" />
        </linearGradient>
        <pattern id={`${id}k`} width="8" height="8" patternUnits="userSpaceOnUse">
          <rect width="8" height="8" fill="#fff" /><rect width="4" height="8" fill="#e74c3c" opacity=".55" /><rect width="8" height="4" fill="#e74c3c" opacity=".55" />
        </pattern>
      </defs>
      <ellipse cx="60" cy="126" rx="46" ry="5" fill="#5b3a1e" opacity=".2" />
      <path d={JAR} fill="#eaf6fa" opacity=".5" />
      <g clipPath={`url(#${id}c)`}>
        {balls.map((b, i) => (
          <g key={i}>
            <circle cx={b.x} cy={b.y} r="6.2" fill={`url(#${id}${b.k})`} />
            <ellipse cx={b.x - 2} cy={b.y - 2.4} rx="1.9" ry="1.2" fill="#fff" opacity=".85" />
          </g>
        ))}
      </g>
      {/* 유리 반사광·테두리, 체크무늬 천 뚜껑과 끈 */}
      <path d={JAR} fill={`url(#${id}g)`} />
      <path d="M26 58 C24 74 24 96 27 112" stroke="#fff" strokeWidth="4" strokeLinecap="round" opacity=".7" fill="none" />
      <path d="M94 62 V104" stroke="#fff" strokeWidth="2" strokeLinecap="round" opacity=".55" fill="none" />
      <path d={JAR} fill="none" stroke="#8fb3c4" strokeWidth="1.8" />
      <path d="M30 26 C30 8 90 8 90 26 L94 32 C80 36 40 36 26 32 Z" fill={`url(#${id}k)`} stroke="#a93226" strokeWidth="1.4" />
      <path d="M34 30 Q60 36 86 30" stroke="#8d6e63" strokeWidth="2.4" fill="none" />
    </svg>
  );
}

/**
 * 구슬 왕 (예전 데모 디자인). 순위는 서로 수락한 친구 안에서, 무료 던지기로 동그라미 밖에 보낸 구슬 수
 * (주간: 월요일 0시, 월간: 1일 0시 한국 시간 초기화)로 정한다. 승리구슬·사용 가능 구슬 던지기는 빼고 센다 (설계서 6.6, #160·#175).
 * 친구·순위 기능이 아직 없어 "준비 중이에요"만 보여 준다 (순위가 도는 것처럼 읽히지 않게, #264 시윤님 리뷰).
 * TODO(데모 체크용, 나중에 지움): 시연(isDemo)에서만 예시 구슬 왕을 보여 준다. 서버·DB에는 구슬치기 기록이 없어 실제 순위가 아니다
 */
function MarbleKing() {
  const { live, auth } = useApp();
  const demo = isDemo(live, auth.email);
  return (
    <div className="card king">
      <svg className="crown" viewBox="0 0 48 32" aria-hidden>
        <path d="M4 28L2 8l11 9 11-15 11 15 11-9-2 20z" fill="#e9b93a" stroke="#8a5a14" strokeWidth="1.6" />
        <circle cx="24" cy="18" r="3" fill="#c0392b" />
      </svg>
      <div>
        <div className="kkick">이번 주 구슬 왕</div>
        <div className="kname">{demo ? <>햇살님 (예시) <span className="kcount">밖으로 보낸 구슬 14개</span></> : "준비 중이에요"}</div>
        <div className="kprize"><span>주간 1등 👑 구슬 왕</span><span>월간 1등 🏅 왕구슬·상장</span></div>
      </div>
    </div>
  );
}

/** 모은 구슬 (REQ-GAME-005): 누적 획득 구슬만 보여 주고 줄지 않는다. */
function MarbleJar({ m }: { m: Record<MarbleKind, number> & { total: number } }) {
  const { server } = useApp();
  // 교실 구슬 주머니와 같은 한도: 서버 값 우선 (Challenges.tsx MarbleBag)
  const cap = server.marbles?.today_glass_status.daily_limit ?? glassDailyCap();
  const MHOW: Record<MarbleKind, string> = { glass: `운동 게임 한 판 (하루 ${cap}개)`, cider: "식단 확인한 날", amber: "금연 개근 5일 · 정근 100일" };
  return (
    <div className="card">
      <div className="cardhead">
        <h2>모은 구슬</h2>
      </div>
      <div className="jarrow">
        <JarSvg counts={m} />
        <div>
          <div className="jarbig">{m.total}<span>개</span></div>
          <ul className="jarlegend">
            {MK.map((k) => <li key={k} aria-label={`${MNAME[k]} ${m[k]}개, ${MHOW[k]}`}><i className={`mb ${k}`} /><b>{m[k]}</b>{MHOW[k]}</li>)}
          </ul>
        </div>
      </div>
      <p className="rulesnote">모은 구슬은 줄지 않고, 돈·경품으로 바꾸지 않아요.</p>
    </div>
  );
}

/** 구슬치기 화면: 구슬 왕 · 모은 구슬 항아리 · 구슬치기 게임(#154). */
export default function Marbles() {
  const p = useMarblePocket();
  const m = { ...p.collected, total: p.total };
  return (
    <>
      <span className="titleback"><BackBar /><h1 className="dtitle">구슬치기</h1></span>
      <MarbleKing />
      <MarbleJar m={m} />
      <MarbleGame counts={p.collected} />
    </>
  );
}
