import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../state/AppState";
import { isDemo, useMarbles } from "../state/views";

// 구슬치기 (REQ-GAME-006, P2). 흙바닥 동그라미 안 유리구슬을 흰 구슬로 쳐서 밖으로 보낸다.
// - 하루 3번 무료, 그다음은 보너스 구슬, 그다음은 챌린지 구슬 1개로 한 번. 써도 "모은 구슬"(누적) 수는 줄지 않는다.
// - 동그라미 안 구슬이 다 나가면 한 판. 그 판에서 컴퓨터보다 많이 보내면 보너스 구슬 +1(한 번 더 던지기).
// - 던질 기회가 떨어져도 판은 저장해 두고, 다음에 기회가 생기면 이어서 한다.
// shortcut: 던지기 횟수·기록은 이 브라우저 localStorage에 계정별(이메일)로 둔다. 서버 API(던지기·기록)가 생기면 그쪽으로 옮긴다.
const KEY = "welloop.marbleThrow";
// SR은 쏘는 구슬 자리 잡기·끌기 판정에 쓰는 여유 반지름(실제 구슬 반지름 16보다 넉넉하게)
const W = 600, CX = 300, CY = 290, R = 170, MR = 13, SR = 25, FR = 0.982, MAXP = 19, FREE = 3, N = 9;
const COLS = [["#ff6b6b", "#b3261e"], ["#4dabf7", "#1864ab"], ["#69db7c", "#2b8a3e"], ["#ffd43b", "#c08a00"], ["#da77f2", "#862e9c"], ["#ff922b", "#c2410c"], ["#3bc9db", "#0b7285"], ["#f783ac", "#a61e4d"]];

export type Kind = "glass" | "cider" | "amber";
const KINDS: Kind[] = ["glass", "cider", "amber"];
// 구슬 종류는 색만 다르고 크기·무게는 같다. 구슬을 많이 모은 사람이 유리하지 않게 (REQ-GAME-004·006, #154 리뷰)
export const SHOT = {
  white: { r: 16, c: ["#e8eef3", "#8a9aa6"], name: "흰 구슬" },
  glass: { r: 16, c: ["#4dabf7", "#1c4fa8"], name: "유리구슬" },
  cider: { r: 16, c: ["#b2f2bb", "#2f9e44"], name: "사이다 구슬" },
  amber: { r: 16, c: ["#ffc078", "#b35309"], name: "호박색 구슬" },
  win: { r: 16, c: ["#ffe066", "#e67700"], name: "보너스 구슬" },
};
// 컴퓨터는 늘 이 구슬로 쏘고, 화면에서 빨리 굴러가도록 한 프레임에 물리를 여러 번 돌린다
const COM = { r: 16, c: ["#868e96", "#343a40"] }, COM_SPEED = 3;
type ShotKind = keyof typeof SHOT;
/** 한 판이 끝났을 때 띄우는 결과 창 (2026-12-21 데모 반영). 동그라미 구슬이 N(9)개라 점수 합이 홀수여서 비기는 판은 없다 */
type EndPop = { kind: "win" | "lose"; me: number; com: number };

type Rec = { day: string; freeUsed: number; todayOut: number; week: string; weekOut: number; month: string; monthOut: number; weekFree: number; monthFree: number; allOut: number; wins: number; won: number; spent: Record<Kind, number>; board?: Board };
// 하다 만 판: 점수·차례·내 구슬 자리·동그라미에 남은 구슬. 화면을 나갔다 와도 이어서 한다 (#175 리뷰)
type Board = { me: number; com: number; turn: "me" | "com"; x: number; y: number; m: { x: number; y: number; c: string[] }[] };
type Ball = { x: number; y: number; vx: number; vy: number; r: number; c?: string[]; alive?: boolean; shooter?: boolean };

/** 한국 시간 기준 날짜·주(월요일)·월 키 */
function kst() {
  const d = new Date(Date.now() + 9 * 3600e3);
  const ymd = (t: Date) => t.toISOString().slice(0, 10);
  const mon = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 864e5);
  return { day: ymd(d), week: ymd(mon), month: ymd(d).slice(0, 7) };
}
const fresh = (): Rec => ({ day: "", freeUsed: 0, todayOut: 0, week: "", weekOut: 0, month: "", monthOut: 0, weekFree: 0, monthFree: 0, allOut: 0, wins: 0, won: 0, spent: { glass: 0, cider: 0, amber: 0 } });
// 같은 브라우저에서 다른 계정으로 로그인해도 기록이 섞이지 않게 계정별 키를 쓴다
const keyOf = (email: string | null) => `${KEY}:${email ?? "guest"}`;
function load(key: string): Rec {
  const r = fresh();
  try { Object.assign(r, JSON.parse(localStorage.getItem(key) || "null")); } catch { /* 저장소를 못 쓰면 새로 시작 */ }
  // 예전 저장본은 종류 없이 쓴 개수만 있었다 → 유리구슬로 친다
  if (typeof r.spent === "number") r.spent = { glass: r.spent, cider: 0, amber: 0 };
  return roll(r);
}
function roll(r: Rec): Rec {
  const k = kst();
  if (r.day !== k.day) Object.assign(r, { day: k.day, freeUsed: 0, todayOut: 0 });
  if (r.week !== k.week) Object.assign(r, { week: k.week, weekOut: 0, weekFree: 0 });
  if (r.month !== k.month) Object.assign(r, { month: k.month, monthOut: 0, monthFree: 0 });
  return r;
}

/** 주머니에 있는 구슬 = 모은 구슬(누적, 줄지 않음) − 구슬치기에 쓴 구슬. 챌린지 화면 주머니와 구슬치기가 같은 값을 본다. */
export function useMarblePocket() {
  const { auth } = useApp();
  const m = useMarbles(); // 데모 +2개는 useMarbles가 이미 더한다
  const collected: Record<Kind, number> = { glass: m.glass, cider: m.cider, amber: m.amber };
  const { spent } = load(keyOf(auth.email));
  const left = Object.fromEntries(KINDS.map((k) => [k, Math.max(0, collected[k] - spent[k])])) as Record<Kind, number>;
  return { collected, left, total: m.total };
}

export function MarbleGame({ counts }: { counts: Record<Kind, number> }) {
  const { live, auth } = useApp();
  const key = keyOf(auth.email);
  const cvRef = useRef<HTMLCanvasElement>(null);
  const [rec, setRec] = useState<Rec>(() => load(key));
  const [msg, setMsg] = useState("흰 구슬을 뒤로 끌었다 놓아 쏘세요");
  const [idle, setIdle] = useState(true);
  const [pick, setPick] = useState<Kind>("glass");
  const [endPop, setEndPop] = useState<EndPop | null>(null); // 한 판이 끝났을 때 띄우는 결과 창
  const nav = useNavigate();
  const [score, setScore] = useState({ me: rec.board?.me ?? 0, com: rec.board?.com ?? 0 });
  const recRef = useRef(rec);
  const countsRef = useRef(counts);
  countsRef.current = counts;
  const resetBoard = useRef(() => {});
  const pickRef = useRef(pick);
  pickRef.current = pick;

  const left = (r: Rec, k: Kind) => Math.max(0, countsRef.current[k] - r.spent[k]);
  const own = (r: Rec) => KINDS.reduce((s, k) => s + left(r, k), 0);
  const freeLeft = (r: Rec) => FREE - r.freeUsed;
  const canThrow = (r: Rec) => freeLeft(r) > 0 || r.wins > 0 || own(r) > 0;
  /** 이번에 쏠 구슬: 무료가 남으면 흰 구슬, 다음은 보너스 구슬, 아니면 고른 구슬(다 썼으면 남은 것 중 앞 순서) */
  const shotKind = (r: Rec): ShotKind | null =>
    freeLeft(r) > 0 ? "white" : r.wins > 0 ? "win" : left(r, pickRef.current) > 0 ? pickRef.current : KINDS.find((k) => left(r, k) > 0) ?? null;
  const commit = (r: Rec) => {
    recRef.current = { ...roll(r) };
    try { localStorage.setItem(key, JSON.stringify(recRef.current)); } catch { /* 저장 못 해도 게임은 계속 */ }
    setRec(recRef.current);
  };

  useEffect(() => {
    const cv = cvRef.current!;
    const x = cv.getContext("2d")!;
    let marbles: Ball[] = [];
    let shooter: Ball = { x: CX, y: CY + R + 55, vx: 0, vy: 0, r: SHOT.white.r, c: SHOT.white.c, shooter: true };
    /** 놓여 있는 쏘는 구슬의 크기·색을 지금 쏠 종류에 맞춘다 */
    const dress = () => { const s = SHOT[shotKind(recRef.current) ?? "white"]; shooter.r = s.r; shooter.c = s.c; };
    let state: "place" | "moving" = "place";
    // 나 한 번 → 컴퓨터 한 번. 컴퓨터 차례에는 내 구슬 자리를 맡아 두었다가 돌려놓는다
    let turn: "me" | "com" = "me";
    let myPos = { x: shooter.x, y: shooter.y };
    let comPlan: { dx: number; dy: number } | null = null;
    let comTimer = 0;
    let round = { me: 0, com: 0 }; // 이번 판 점수. 동그라미가 비면 승부를 내고 0으로
    let lastFree = false; // 방금 쏜 게 무료 던지기였는지. 순위용 기록은 무료 던지기만 센다 (REQ-GAME-006, #160)
    let aim: { x: number; y: number } | null = null;
    let raf = 0;
    let ac: AudioContext | undefined;

    const ground = document.createElement("canvas");
    ground.width = ground.height = W;
    {
      const g = ground.getContext("2d")!;
      const gr = g.createRadialGradient(CX, CY, 50, CX, CY, 460);
      gr.addColorStop(0, "#d9b27c"); gr.addColorStop(1, "#a8784a");
      g.fillStyle = gr; g.fillRect(0, 0, W, W);
      let s = 7; const rnd = () => (s = (s * 9301 + 49297) % 233280) / 233280;
      for (let i = 0; i < 2600; i++) { g.fillStyle = `rgba(${rnd() < 0.5 ? "80,45,20" : "255,235,200"},${0.08 + rnd() * 0.15})`; g.beginPath(); g.arc(rnd() * W, rnd() * W, 0.6 + rnd() * 2.2, 0, 7); g.fill(); }
      for (let i = 0; i < 40; i++) { g.fillStyle = "rgba(120,90,60,.5)"; g.beginPath(); g.ellipse(rnd() * W, rnd() * W, 2 + rnd() * 4, 1.5 + rnd() * 3, rnd() * 3, 0, 7); g.fill(); }
    }

    function fill() {
      marbles = [];
      for (let i = 0; i < N; i++) {
        let p: { x: number; y: number };
        do { const a = Math.random() * Math.PI * 2, d = Math.sqrt(Math.random()) * (R - 50); p = { x: CX + Math.cos(a) * d, y: CY + Math.sin(a) * d }; }
        while (!marbles.every((m) => Math.hypot(m.x - p.x, m.y - p.y) > MR * 2.6));
        marbles.push({ ...p, vx: 0, vy: 0, r: MR, c: COLS[i % COLS.length], alive: true });
      }
    }
    function placeShooter(px: number, py: number) {
      const a = Math.atan2(py - CY, px - CX), d = Math.max(Math.hypot(px - CX, py - CY), R + SR + 8);
      const sx = Math.min(W - SR - 4, Math.max(SR + 4, CX + Math.cos(a) * d));
      const sy = Math.min(W - SR - 4, Math.max(SR + 4, CY + Math.sin(a) * d));
      if (Math.hypot(sx - CX, sy - CY) < R + SR + 6) return false;
      shooter = { ...shooter, x: sx, y: sy, vx: 0, vy: 0 };
      return true;
    }
    function click(v: number) {
      try {
        ac = ac || new AudioContext();
        const o = ac.createOscillator(), g = ac.createGain();
        o.type = "triangle"; o.frequency.value = 1800 + Math.random() * 900;
        g.gain.setValueAtTime(0.18 * v, ac.currentTime); g.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + 0.07);
        o.connect(g).connect(ac.destination); o.start(); o.stop(ac.currentTime + 0.08);
      } catch { /* 소리는 없어도 된다 */ }
    }
    function shoot(dx: number, dy: number) {
      const r = roll({ ...recRef.current, spent: { ...recRef.current.spent } });
      const k = shotKind(r);
      if (k === null) return;
      lastFree = k === "white";
      if (k === "white") r.freeUsed++;
      else if (k === "win") r.wins--;
      else r.spent[k]++;
      // 다음 구슬 모양(dress)은 굴러가기가 끝나 다시 놓일 때 loop에서 바꾼다
      commit(r);
      shooter.vx = dx; shooter.vy = dy; state = "moving"; aim = null;
      setIdle(false); setMsg("데굴데굴…");
    }
    function step() {
      const all = [shooter, ...marbles.filter((m) => m.alive)];
      for (let sub = 0; sub < 4; sub++) {
        for (const b of all) {
          b.x += b.vx / 4; b.y += b.vy / 4;
          if (b.x < b.r) { b.x = b.r; b.vx = -b.vx * 0.6; } if (b.x > W - b.r) { b.x = W - b.r; b.vx = -b.vx * 0.6; }
          if (b.y < b.r) { b.y = b.r; b.vy = -b.vy * 0.6; } if (b.y > W - b.r) { b.y = W - b.r; b.vy = -b.vy * 0.6; }
        }
        for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) {
          const a = all[i], b = all[j], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy), min = a.r + b.r;
          if (d > 0 && d < min) {
            const nx = dx / d, ny = dy / d, ma = a.r * a.r, mb = b.r * b.r, ov = min - d;
            a.x -= nx * ov * mb / (ma + mb); a.y -= ny * ov * mb / (ma + mb); b.x += nx * ov * ma / (ma + mb); b.y += ny * ov * ma / (ma + mb);
            const rv = (b.vx - a.vx) * nx + (b.vy - a.vy) * ny;
            if (rv < 0) {
              const imp = -1.9 * rv / (1 / ma + 1 / mb);
              a.vx -= imp * nx / ma; a.vy -= imp * ny / ma; b.vx += imp * nx / mb; b.vy += imp * ny / mb;
              if (-rv > 1.5) click(Math.min(1, -rv / 12));
            }
          }
        }
      }
      let moving = false;
      for (const b of all) { b.vx *= FR; b.vy *= FR; if (Math.hypot(b.vx, b.vy) < 0.06) b.vx = b.vy = 0; else moving = true; }
      if (!moving) endShot();
    }
    const saveBoard = () => commit({ ...recRef.current, board: { ...round, turn, ...myPos, m: marbles.filter((m) => m.alive).map(({ x, y, c }) => ({ x, y, c: c! })) } });
    function endShot() {
      let got = 0;
      for (const m of marbles) if (m.alive && Math.hypot(m.x - CX, m.y - CY) > R) { m.alive = false; got++; }
      state = "place";
      if (turn === "com") return endComShot(got);
      round.me += got; setScore({ ...round });
      const r = roll({ ...recRef.current });
      r.todayOut += got; r.weekOut += got; r.monthOut += got; r.allOut += got;
      if (lastFree) { r.weekFree += got; r.monthFree += got; }
      commit(r);
      let t = got ? `${got}개를 밖으로 보냈어요!` : "아깝다! 다시 노려 봐요";
      const ended = !marbles.some((m) => m.alive);
      if (ended) { endRound(); t = "새 판이에요"; }
      // 내 구슬은 멈춘 자리에 그대로 둔다. 동그라미 안(선 위 포함)에 멈췄으면 같은 방향 바로 바깥으로만 옮긴다
      placeShooter(shooter.x, shooter.y);
      myPos = { x: shooter.x, y: shooter.y };
      if (ended) { // 새 판은 늘 내가 먼저. 던질 구슬이 없으면 판 위를 어둡게 덮는 안내가 대신 말한다
        saveBoard();
        setIdle(true); setMsg(t);
        return;
      }
      turn = "com"; // 기다리는 동안 내가 다시 쏘지 못하게 바로 넘긴다
      saveBoard();
      setMsg(t + " · 이제 컴퓨터 차례");
      comTimer = window.setTimeout(comTurn, 500);
    }
    /** 컴퓨터: 남은 구슬 하나를 골라 동그라미 반대편에서 중심을 지나 바깥으로 밀어내게 겨눈다 (약간 빗나감) */
    function comTurn() {
      turn = "com";
      const alive = marbles.filter((m) => m.alive);
      const t = alive[Math.floor(Math.random() * alive.length)];
      const a = Math.atan2(t.y - CY, t.x - CX) + Math.PI + (Math.random() - 0.5) * 0.6;
      shooter = { ...shooter, r: COM.r, c: COM.c };
      placeShooter(CX + Math.cos(a) * (R + 40), CY + Math.sin(a) * (R + 40));
      const aimA = Math.atan2(t.y - shooter.y, t.x - shooter.x) + (Math.random() - 0.5) * 0.12;
      const p = MAXP * (0.6 + Math.random() * 0.4);
      comPlan = { dx: Math.cos(aimA) * p, dy: Math.sin(aimA) * p };
      setMsg("컴퓨터가 겨누는 중…");
      comTimer = window.setTimeout(() => {
        if (!comPlan) return;
        shooter.vx = comPlan.dx; shooter.vy = comPlan.dy; comPlan = null; state = "moving";
      }, 350);
    }
    /** 동그라미가 비면 한 판 끝: 결과 창을 띄우고, 이기면 보너스 구슬 +1, 점수는 0으로, 동그라미를 새로 채운다.
     *  결과(승패·점수)는 창에만 보여 주고, 판 위 안내 줄은 "새 판이에요"만 남긴다 (같은 말이 두 번 나오지 않게) */
    function endRound() {
      const kind = round.me > round.com ? "win" : "lose";
      // wins는 던지면 줄어드는 남은 보너스 구슬, won은 지금까지 받은 보너스 구슬 수(던져도 안 줄어든다)
      if (kind === "win") commit({ ...recRef.current, wins: recRef.current.wins + 1, won: recRef.current.won + 1 });
      setEndPop({ kind, ...round });
      round = { me: 0, com: 0 }; setScore({ ...round });
      fill();
    }
    function endComShot(got: number) {
      round.com += got; setScore({ ...round });
      let t = got ? `컴퓨터가 ${got}개를 보냈어요` : "컴퓨터가 놓쳤어요";
      const ended = !marbles.some((m) => m.alive);
      if (ended) { endRound(); t = "새 판이에요"; }
      turn = "me";
      shooter = { ...shooter, x: myPos.x, y: myPos.y, vx: 0, vy: 0 }; // 컴퓨터 차례 전 멈춘 자리 그대로 (늘 동그라미 밖이라 새 구슬과 안 겹친다)
      saveBoard();
      if (!ended && canThrow(recRef.current)) t += " · 내 차례예요";
      setIdle(true); setMsg(t);
    }

    const pos = (e: PointerEvent) => { const r = cv.getBoundingClientRect(); return { x: (e.clientX - r.left) * W / r.width, y: (e.clientY - r.top) * W / r.height }; };
    const down = (e: PointerEvent) => {
      if (state !== "place" || turn !== "me" || !canThrow(roll({ ...recRef.current }))) return;
      const p = pos(e);
      try { ac = ac || new AudioContext(); void ac.resume(); } catch { /* 무시 */ }
      // 내 구슬 위치는 바꿀 수 없다: 구슬 근처를 눌렀을 때만 겨누기 시작
      if (Math.hypot(p.x - shooter.x, p.y - shooter.y) < SR * 2.6) { aim = p; cv.setPointerCapture(e.pointerId); }
    };
    const move = (e: PointerEvent) => { if (aim) aim = pos(e); };
    const up = () => {
      if (!aim) return;
      const dx = shooter.x - aim.x, dy = shooter.y - aim.y, d = Math.hypot(dx, dy);
      if (d < 10) { aim = null; return; }
      const p = Math.min(d / 7, MAXP);
      shoot(dx / d * p, dy / d * p);
    };
    cv.addEventListener("pointerdown", down);
    cv.addEventListener("pointermove", move);
    cv.addEventListener("pointerup", up);

    function drawMarble(m: Ball) {
      x.fillStyle = "rgba(60,30,10,.35)"; x.beginPath(); x.ellipse(m.x + 3, m.y + 4, m.r, m.r * 0.8, 0, 0, 7); x.fill();
      const g = x.createRadialGradient(m.x - m.r * 0.35, m.y - m.r * 0.4, 1, m.x, m.y, m.r);
      if (m.shooter) { g.addColorStop(0, "#fff"); g.addColorStop(0.6, m.c![0]); g.addColorStop(1, m.c![1]); }
      else { g.addColorStop(0, "#fff"); g.addColorStop(0.25, m.c![0]); g.addColorStop(1, m.c![1]); }
      x.fillStyle = g; x.beginPath(); x.arc(m.x, m.y, m.r, 0, 7); x.fill();
      if (!m.shooter) { x.strokeStyle = "rgba(255,255,255,.55)"; x.lineWidth = 2.5; x.beginPath(); x.arc(m.x, m.y, m.r * 0.55, 0.4, 2.4); x.stroke(); }
      x.fillStyle = "rgba(255,255,255,.85)"; x.beginPath(); x.arc(m.x - m.r * 0.38, m.y - m.r * 0.42, m.r * 0.22, 0, 7); x.fill();
    }
    function draw() {
      x.drawImage(ground, 0, 0);
      x.strokeStyle = "rgba(255,252,240,.85)"; x.lineWidth = 5; x.setLineDash([26, 5, 40, 4]); x.beginPath(); x.arc(CX, CY, R, 0, 7); x.stroke(); x.setLineDash([]);
      x.strokeStyle = "rgba(255,252,240,.25)"; x.lineWidth = 11; x.beginPath(); x.arc(CX, CY, R, 0, 7); x.stroke();
      for (const m of marbles) if (m.alive) drawMarble(m);
      if (aim) {
        const dx = shooter.x - aim.x, dy = shooter.y - aim.y, d = Math.hypot(dx, dy) || 1, p = Math.min(d / 7, MAXP) / MAXP;
        x.strokeStyle = "rgba(255,255,255,.7)"; x.lineWidth = 3; x.setLineDash([6, 8]); x.beginPath();
        x.moveTo(shooter.x, shooter.y); x.lineTo(shooter.x + dx / d * (60 + p * 200), shooter.y + dy / d * (60 + p * 200)); x.stroke(); x.setLineDash([]);
        x.strokeStyle = `hsl(${120 - p * 120},80%,45%)`; x.lineWidth = 5; x.beginPath(); x.moveTo(shooter.x, shooter.y); x.lineTo(aim.x, aim.y); x.stroke();
      }
      if (comPlan) {
        x.strokeStyle = "rgba(255,255,255,.7)"; x.lineWidth = 3; x.setLineDash([6, 8]); x.beginPath();
        x.moveTo(shooter.x, shooter.y); x.lineTo(shooter.x + comPlan.dx * 12, shooter.y + comPlan.dy * 12); x.stroke(); x.setLineDash([]);
      }
      if (state === "place" && turn === "me" && !aim && canThrow(recRef.current)) {
        x.strokeStyle = "rgba(255,255,255,.6)"; x.lineWidth = 2; x.beginPath(); x.arc(shooter.x, shooter.y, SR + 6 + Math.sin(Date.now() / 250) * 3, 0, 7); x.stroke();
      }
      drawMarble(shooter);
    }
    resetBoard.current = () => {
      clearTimeout(comTimer); comPlan = null; turn = "me"; round = { me: 0, com: 0 };
      fill(); state = "place"; aim = null; shooter.vx = shooter.vy = 0; placeShooter(CX, CY + R + 55);
    };
    const loop = () => {
      if (state === "moving") for (let i = 0; i < (turn === "com" ? COM_SPEED : 1) && state === "moving"; i++) step();
      else if (turn === "me") dress();
      draw(); raf = requestAnimationFrame(loop);
    };
    const b = recRef.current.board;
    if (b?.m.length) {
      marbles = b.m.map((m) => ({ ...m, vx: 0, vy: 0, r: MR, alive: true }));
      round = { me: b.me, com: b.com }; placeShooter(b.x, b.y); myPos = { x: shooter.x, y: shooter.y };
      if (b.turn === "com") { turn = "com"; comTimer = window.setTimeout(comTurn, 500); } // 컴퓨터 차례에 나갔으면 그 차례부터
    } else fill();
    loop();
    // 자정(한국 시간)이 지나면 무료 던지기를 다시 채운다
    const tick = setInterval(() => { if (state === "place") commit(recRef.current); }, 30000);

    return () => {
      cancelAnimationFrame(raf); clearInterval(tick); clearTimeout(comTimer);
      cv.removeEventListener("pointerdown", down); cv.removeEventListener("pointermove", move); cv.removeEventListener("pointerup", up);
      void ac?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const free = freeLeft(rec), out = idle && !canThrow(rec);
  const now = shotKind(rec);
  const collected = KINDS.reduce((s, k) => s + counts[k], 0);
  const cell = (label: string, value: string | number, on = false) => (
    <div style={{ background: "var(--card, #fff8ec)", borderRadius: 12, padding: "6px 10px", boxShadow: on ? "inset 0 0 0 3px #2a7de1" : undefined }}>
      <span className="sub" style={{ display: "block", fontSize: "var(--fs-xs)" }}>{label}</span>
      <b style={{ fontSize: "var(--fs-xl)" }}>{value}</b>
    </div>
  );
  const grid = { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 } as const;

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2>구슬치기</h2>
        <span style={{ display: "flex", gap: 6, alignItems: "center" }}>
          {/* TODO(데모 체크용, 나중에 지움): 던지기 횟수·쓴 구슬·기록·판을 처음으로 되돌린다. 데모(isDemo)일 때만 보인다 */}
          {isDemo(live, auth.email) && <button className="ghost" onClick={() => {
            commit(fresh()); resetBoard.current(); setScore({ me: 0, com: 0 }); setEndPop(null); setIdle(true); setMsg("처음부터 다시 시작해요");
          }}>게임 리셋</button>}
          <span className="chip">P2</span>
        </span>
      </div>
      <div style={{ ...grid, marginBottom: 8 }}>
        {cell("오늘 무료 던지기", `${free} / ${FREE}`, free > 0)}
        {cell("보너스 구슬", Math.max(0, rec.wins || 0), now === "win")}
        {cell("오늘 밖으로 보낸 구슬", rec.todayOut)}
      </div>
      <div className="pills marble-kinds" style={{ marginBottom: 8 }} role="group" aria-label="무료 던지기를 다 쓴 뒤 쏠 구슬">
        {KINDS.map((k) => (
          <button key={k} className={`pill ${free <= 0 && now === k ? "on" : ""}`} disabled={left(rec, k) <= 0}
            aria-pressed={pick === k} onClick={() => setPick(k)}>
            <Dot kind={k} size="1em" />
            {SHOT[k].name} {left(rec, k)}
          </button>
        ))}
      </div>
      <p style={{ textAlign: "center", margin: "0 0 4px", fontSize: "var(--fs-lg)" }}>
        <span className="sub">이번 판 </span><b>나 {score.me}</b> : <b>컴퓨터 {score.com}</b>
      </p>
      <p style={{ textAlign: "center", margin: "0 0 8px", minHeight: 24 }} aria-live="polite">
        {/* 던질 구슬이 없으면 판 위 어두운 안내가 대신 말하므로 비운다 */}
        {!out && <>{msg}{idle && now && <span className="sub"> · 이번엔 {SHOT[now].name}</span>}</>}
      </p>
      <div style={{ position: "relative", aspectRatio: "1", borderRadius: 18, overflow: "hidden", touchAction: "none" }}>
        <canvas ref={cvRef} width={W} height={W} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", display: "block" }}
          aria-label="구슬치기 판. 흰 구슬을 뒤로 끌었다 놓아 쏴요. 구슬은 멈춘 자리에서 다시 쏘고, 동그라미 안에 멈추면 가장 가까운 바깥으로 옮겨져요." />
        {/* 결과 창을 닫은 뒤에 보인다. 마지막 구슬로 진 판이 끝나면 결과 창 → 이 안내 순서 */}
        {out && !endPop && (
          <div className="mb-dim" role="status">
            <h2>오늘은 다 던졌어요</h2>
            <p><b>내일</b> 무료 던지기 3번이 다시 생겨요</p>
            <p><b>챌린지</b>를 하면 구슬이 모여요</p>
            <button className="mb-go" onClick={() => nav("/challenges")}>챌린지 바로가기 ›</button>
          </div>
        )}
        {endPop && (
          <div className="mb-shade" onClick={(e) => { if (e.target === e.currentTarget) setEndPop(null); }}>
            <div className="mb-pop" role="dialog" aria-modal="true" aria-labelledby="end-title">
              <Dot kind={endPop.kind === "win" ? "win" : "com"} size={44} />
              <h2 id="end-title">{endPop.kind === "win" ? "이겼어요!" : "아깝게 졌어요"}</h2>
              <div className={`mb-vs ${endPop.kind}`} aria-label={`나 ${endPop.me}, 컴퓨터 ${endPop.com}`}>
                <span className="me"><small>나</small><b>{endPop.me}</b></span>
                <span className="colon" aria-hidden>:</span>
                <span className="com"><small>컴퓨터</small><b>{endPop.com}</b></span>
              </div>
              {endPop.kind === "win"
                ? <div className="mb-chip gold">보너스 구슬 +1</div>
                : <div className="mb-chip">다음 판에서 다시 해 봐요</div>}
              <button className="primary" autoFocus style={{ width: "100%" }} onClick={() => setEndPop(null)}>
                {endPop.kind === "win" ? "한 번 더 던지기" : canThrow(rec) ? "다시 도전하기" : "확인"}
              </button>
            </div>
          </div>
        )}
      </div>
      <p style={{ margin: "12px 0 6px", fontWeight: 700 }}>밖으로 보낸 구슬</p>
      <div style={grid}>
        {cell("이번 주", rec.weekOut)}
        {cell("이번 달", rec.monthOut)}
        {cell("누적", rec.allOut)}
      </div>
      <div className="mb-rules">
        <h3>이렇게 놀아요</h3>
        <div className="mb-flow" aria-label="던지는 순서: 하루 무료 3번, 보너스 구슬, 모은 구슬">
          {/* 두 줄로 내려갈 때 화살표가 줄 끝에 혼자 남지 않게, 화살표는 다음 칸과 묶는다 */}
          <span className="step"><Dot kind="white" size="1em" />하루 무료 {FREE}번</span>
          <span className="next"><i aria-hidden>→</i><span className="step"><Dot kind="win" size="1em" />보너스 구슬</span></span>
          <span className="next"><i aria-hidden>→</i><span className="step">모은 구슬</span></span>
        </div>
        <ol>
          <li><span>동그라미 안 구슬이 다 나가면 한 판이 끝나요.</span></li>
          <li><span>컴퓨터보다 많이 내보내면 <b>보너스 구슬 +1</b></span></li>
          {/* 던진 구슬은 구슬치기의 쓸 수 있는 구슬에서만 빠지고, 생활통지표의 모은 구슬(누적)은 줄지 않는다 (#258 리뷰) */}
          <li><span>던진 구슬은 구슬치기에서만 줄고, 생활통지표의 모은 구슬({collected}개)은 줄지 않아요.</span></li>
        </ol>
        <p className="sub">주간 기록은 월요일, 월간 기록은 매달 1일에 새로 세요. 기록은 이 기기에만 저장돼요.</p>
      </div>
    </div>
  );
}

/** 화면용 작은 구슬 그림. com은 컴퓨터 구슬 */
function Dot({ kind, size }: { kind: ShotKind | "com"; size: number | string }) {
  const c = kind === "com" ? COM.c : SHOT[kind].c;
  return <span aria-hidden className="mb-ball" style={{ width: size, height: size, background: `radial-gradient(circle at 35% 30%, #fff, ${c[0]} 40%, ${c[1]})` }} />;
}
