import { useEffect, useId, useState, type ReactNode } from "react";
import { glassDailyCap } from "../logic/challenges";
import { useApp } from "../state/AppState";
import { CommunityBoard, Composer } from "./communityBoard";
import { MarbleGame, useMarblePocket } from "./MarbleGame";

// 커뮤니티 탭 (요구사항 4.13 REQ-COMM-001~005, P2 제안). 위쪽 탭으로 게시판 | 구슬치기를 나눈다.
// - 서버 모드: 게시판(글·댓글·공감·닉네임·신고·차단)은 communityBoard.tsx(#146). 가짜 데이터 모드는 미리보기만 둔다.
// - 친구 수락·관리자 신고 처리·댓글/공감 알림은 아직 없다.
// - 구슬: MVP는 누적 획득 구슬(줄지 않음)만 보여준다 (REQ-GAME-005, 12/8 팀 논의).
//   항아리 옮기기·삼각형 따먹기(친구 구슬 걸기)는 12/8 기준에 맞지 않아 뺐다.
// - 구슬 왕: 무료 던지기로 동그라미 밖에 보낸 구슬 수로 매긴다(주간·월간, 친구 안에서만). 승리구슬·사용 가능 구슬
//   던지기는 넣지 않는다 (설계서 6.6, #160·#175). 값은 MarbleGame.tsx의 weekFree·monthFree다.
// - 구슬치기(REQ-GAME-006, P2)는 MarbleGame.tsx(#154). 하루 3번 무료, 이후 챌린지 구슬 1개씩. 누적 구슬은 줄지 않는다.
const topics = ["SYMPTOM", "CHALLENGE_REVIEW", "TIP", "FREE"] as const;
const topicNames: Record<Topic, string> = { SYMPTOM: "폐경 증상 이야기", CHALLENGE_REVIEW: "챌린지 후기", TIP: "생활 팁", FREE: "자유" };
type Topic = (typeof topics)[number];

type Tab = "board" | "marble";

/** ⓘ 버튼을 누르면 설명이 펼쳐진다. 화면 글을 줄이고 필요한 사람만 읽게 한다.
 *  firstSeenKey를 주면 처음 들어왔을 때만 펼쳐 두고, 본 뒤로는 접어 둔다 (이 브라우저 localStorage). */
function InfoToggle({ label, children, firstSeenKey }: { label: string; children: ReactNode; firstSeenKey?: string }) {
  const [open, setOpen] = useState(() => {
    if (!firstSeenKey) return false;
    try { return !localStorage.getItem(firstSeenKey); } catch { return true; } // 저장소를 못 쓰면 펼쳐 둔다 (안내를 놓치지 않게)
  });
  // 본 것으로 표시는 화면에 나온 뒤에 한다 (초기값 함수 안에서 쓰면 개발 모드에서 두 번 불려 처음부터 접힐 수 있다)
  useEffect(() => { if (firstSeenKey) try { localStorage.setItem(firstSeenKey, "1"); } catch { /* 무시 */ } }, [firstSeenKey]);
  return (
    <>
      <button className="infobtn" aria-expanded={open} onClick={() => setOpen(!open)}>ⓘ {label}</button>
      {open && <div className="infobox">{children}</div>}
    </>
  );
}

export default function Community() {
  const [tab, setTab] = useState<Tab>("board");
  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>커뮤니티</h1>
        <span className="chip">P2 제안 · 준비 중</span>
      </div>
      <div className="seg ctabs" role="tablist">
        <button role="tab" id="ctab-board" aria-controls="cpanel" aria-selected={tab === "board"} className={tab === "board" ? "on" : ""} onClick={() => setTab("board")}>일기장</button>
        <button role="tab" id="ctab-marble" aria-controls="cpanel" aria-selected={tab === "marble"} className={tab === "marble" ? "on" : ""} onClick={() => setTab("marble")}>구슬치기</button>
      </div>
      <div role="tabpanel" id="cpanel" aria-labelledby={tab === "board" ? "ctab-board" : "ctab-marble"}>
        {tab === "board" ? <Board /> : <MarbleTab />}
      </div>
    </>
  );
}

function Board() {
  const { live } = useApp();
  const [topic, setTopic] = useState<Topic>("SYMPTOM");
  return (
    <>
      {/* REQ-COMM-003 상단 고정 안내: 접지 않고 항상 한 줄로 보인다 */}
      <p className="commfixed" role="note">
        <span aria-hidden>!</span>이곳은 이용자 간 경험 나눔이며 의료 상담이 아니에요. 진단·약은 의료진과 상의하세요.
      </p>
      {/* REQ-COMM-002 공개 범위 안내: 처음 이용할 때는 펼쳐 두고, 본 뒤로는 ⓘ로 접어 둔다 (#161 리뷰) */}
      <div>
        <InfoToggle label="이용 상 주의사항" firstSeenKey="welloop.commScopeNoticeSeen">
          <div className="notice">
            <span>ⓘ</span>
            <span>쓴 글은 로그인한 모든 이용자가 볼 수 있어요. 닉네임으로만 표시되고, 내 글은 언제든 고치거나 지울 수 있어요. 건강 기록·구슬 수는 자동으로 올라가지 않아요.</span>
          </div>
        </InfoToggle>
      </div>

      {live ? <CommunityBoard /> : <>
        <div className="pills feedtabs">
          {topics.map((t) => <button key={t} className={`pill ${topic === t ? "on" : ""}`} onClick={() => setTopic(t)}>{topicNames[t]}</button>)}
        </div>
        <div className="feed"><p className="sub feed-empty">일기장은 서버에 연결했을 때 볼 수 있어요.</p></div>
        <Composer topic={topic} onTopic={setTopic} title="" onTitle={() => {}} value="" onChange={() => {}} onSend={() => {}} canSend={false} placeholder="글쓰기는 준비 중이에요" disabled />
      </>}
    </>
  );
}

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
 * 친구·순위 기능이 아직 없어 "아직 없어요"만 보여 준다.
 */
function MarbleKing() {
  return (
    <div className="card king">
      <svg className="crown" viewBox="0 0 48 32" aria-hidden>
        <path d="M4 28L2 8l11 9 11-15 11 15 11-9-2 20z" fill="#e9b93a" stroke="#8a5a14" strokeWidth="1.6" />
        <circle cx="24" cy="18" r="3" fill="#c0392b" />
      </svg>
      <div>
        <div className="kkick">이번 주 구슬 왕</div>
        <div className="kname">아직 없어요</div>
        <div className="kprize"><span>주간 1등 👑 구슬 왕</span><span>월간 1등 🏅 왕구슬·상장</span></div>
      </div>
    </div>
  );
}

/** 모은 구슬 (REQ-GAME-005): 누적 획득 구슬만 보여 주고 줄지 않는다. */
function MarbleJar({ m }: { m: Record<MarbleKind, number> & { total: number } }) {
  const MHOW: Record<MarbleKind, string> = { glass: `운동 게임 한 판 (하루 ${glassDailyCap()}개)`, cider: "식단 확인한 날", amber: "금연 개근 5일 · 정근 100일" };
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

/** 구슬치기 탭: 구슬 왕 · 모은 구슬 항아리 · 구슬치기 게임(#154). */
function MarbleTab() {
  const p = useMarblePocket();
  const m = { ...p.collected, total: p.total };
  return (
    <>
      <MarbleKing />
      <MarbleJar m={m} />
      <MarbleGame counts={p.collected} />
    </>
  );
}
