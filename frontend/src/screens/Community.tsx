import { useState } from "react";
import { MarbleBag } from "./Challenges";
import { marbleCounts } from "../logic/challenges";
import { useApp } from "../state/AppState";

// 커뮤니티 "구슬 모으기" (챌린지 설계서 v0.3 6.6, P2 미리보기).
// - 협동 항아리는 뺐다(12/4). 항아리 · 삼각형 구슬치기 · 구슬 왕 · 안부 구슬.
// - 구슬치기 승패·구슬 왕은 REQ-GAME-003 "순위·경쟁 금지"의 예외 제안이라 커뮤니티 담당·기획 결정 대기.
// - 친구는 데모용 이름이다. 실제 그룹·초대·차단 기능은 없다.
const friends = ["보라", "달맞이", "수국"];
const greetings = ["오늘도 무릎 조심하세요", "물 한 잔 챙겨요", "같이 한 판 해요"];

interface GameResult { bet: number; won: number; log: string[] }

export default function Community() {
  const { logs, jar, setJar } = useApp();
  const m = marbleCounts(logs);
  const inBag = Math.max(0, m.total - jar.moved);
  const [move, setMove] = useState(1);
  const [confirmMove, setConfirmMove] = useState(false);
  const [bet, setBet] = useState(1);
  const [result, setResult] = useState<GameResult | null>(null);
  const [king, setKing] = useState<{ name: string; net: number }[]>([{ name: "보라", net: 3 }, { name: "달맞이", net: -1 }]);
  const [sent, setSent] = useState<string | null>(null);

  const play = () => {
    // 데모: 4명이 같은 수를 걸고 최대 5바퀴. 친구 차례는 바로 진행한다.
    const players = ["라일락 (나)", ...friends];
    let pot = bet * players.length;
    const got: Record<string, number> = Object.fromEntries(players.map((p) => [p, 0]));
    const log: string[] = [];
    for (let round = 1; round <= 5 && pot > 0; round++) {
      for (const p of players) {
        if (pot === 0) break;
        const hit = Math.random() < 0.35 ? Math.min(pot, 1 + Math.floor(Math.random() * 2)) : 0;
        if (hit) { pot -= hit; got[p] += hit; log.push(`${round}바퀴 · ${p} ${hit}개 쳐냄`); }
      }
    }
    // 끝까지 남은 구슬은 주인에게 돌아간다
    const refund = Math.floor(pot / players.length);
    const won = got[players[0]] + refund;
    setJar({ ...jar, balance: jar.balance - bet + won });
    setResult({ bet, won, log: log.length ? log : ["아무도 쳐내지 못해 구슬이 모두 주인에게 돌아갔어요"] });
    setKing(players.map((p) => ({ name: p, net: got[p] + refund - bet })).sort((a, b) => b.net - a.net));
  };

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>구슬 모으기</h1>
        <span className="chip">P2 미리보기</span>
      </div>
      <p className="sub">초대한 친구끼리만 해요. 구슬은 돈이나 경품으로 바꾸지 않아요.</p>
      <MarbleBag title="내 구슬 주머니" note={`주머니 ${inBag}개`} />

      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <h2>🏺 내 항아리</h2>
          <span className="sub" style={{ margin: 0 }}>{jar.balance}개</span>
        </div>
        <p className="sub" style={{ margin: "0 0 8px" }}>주머니 구슬을 옮겨 구슬치기에 걸어요. 옮긴 구슬은 다시 꺼낼 수 없지만, 생활통지표의 모은 구슬 수는 그대로예요.</p>
        {confirmMove ? (
          <div className="notice warn" style={{ alignItems: "center" }}>
            <span>{move}개를 항아리로 옮길까요? 다시 꺼낼 수 없어요.</span>
            <button className="pill on" onClick={() => { setJar({ moved: jar.moved + move, balance: jar.balance + move }); setConfirmMove(false); }}>옮기기</button>
            <button className="pill" onClick={() => setConfirmMove(false)}>취소</button>
          </div>
        ) : (
          <div className="grid2">
            <input type="number" min={1} max={inBag} value={move} onChange={(e) => setMove(Math.max(1, Math.min(inBag, Number(e.target.value) || 1)))} aria-label="옮길 구슬 수" />
            <button className="ghost" disabled={inBag === 0} onClick={() => setConfirmMove(true)}>항아리로 옮기기</button>
          </div>
        )}
      </div>

      <div className="card">
        <h2>🔺 삼각형 구슬치기</h2>
        <p className="sub" style={{ margin: "0 0 8px" }}>2~4명이 항아리 구슬을 1~5개씩 걸고 차례로 쳐낸 구슬을 가져가요. 최대 5바퀴, 남은 구슬은 주인에게 돌아가요.</p>
        <div className="pills" style={{ marginBottom: 8 }}>
          {[1, 2, 3, 4, 5].map((n) => <button key={n} className={`pill ${bet === n ? "on" : ""}`} onClick={() => setBet(n)}>{n}개 걸기</button>)}
        </div>
        <button className="primary" style={{ width: "100%" }} disabled={jar.balance < bet} onClick={play}>
          {jar.balance < bet ? "항아리에 구슬을 먼저 옮겨 주세요" : `보라·달맞이·수국과 한 판 (데모)`}
        </button>
        {result && (
          <div style={{ marginTop: 10 }}>
            <p style={{ fontWeight: 700, margin: "0 0 4px" }}>{result.bet}개 걸고 {result.won}개 가져왔어요</p>
            {result.log.slice(0, 6).map((l, i) => <div key={i} className="d" style={{ fontSize: 12, color: "var(--muted)" }}>{l}</div>)}
          </div>
        )}
      </div>

      <div className="card">
        <h2>👑 이번 주 우리 학교 구슬 왕</h2>
        <p className="sub" style={{ margin: "0 0 6px" }}>구슬치기로 딴 개수만 봐요. 실천 기록·달성률·모은 구슬 수로는 순위를 만들지 않아요. 매주 월요일 초기화.</p>
        <div className="d" style={{ fontSize: 13 }}>{king[0].name} ({king[0].net >= 0 ? "+" : ""}{king[0].net}개)</div>
        <p className="sub" style={{ marginTop: 6, marginBottom: 0 }}>※ REQ-GAME-003 예외 제안 · 커뮤니티 담당·기획 결정 대기</p>
      </div>

      <div className="card">
        <h2>💌 안부 구슬</h2>
        <div className="pills">
          {greetings.map((g) => <button key={g} className="pill" onClick={() => setSent(g)}>{g}</button>)}
        </div>
        {sent && <p className="sub" style={{ marginTop: 8, marginBottom: 0 }}>"{sent}"를 친구들에게 보냈어요 (데모 · 실제로 보내지 않음)</p>}
      </div>
    </>
  );
}
