import { useEffect, useRef, useState } from "react";
import { MarbleGuide } from "../components/marbleGuide";
import { glassDailyCap } from "../logic/challenges";
import { useMarbles } from "../state/views";
import { useApp } from "../state/AppState";
import { CommunityBoard } from "./communityBoard";

// 커뮤니티 탭 (요구사항 4.13 REQ-COMM-001~005, P2 제안).
// - 서버 모드: 게시판(글·댓글·공감·닉네임·신고·차단)은 communityBoard.tsx. 가짜 데이터 모드는 미리보기만 둔다.
// - 친구 수락·관리자 신고 처리·댓글/공감 알림은 아직 없다.
// - 구슬: MVP는 누적 획득 구슬(줄지 않음)만 보여준다 (REQ-GAME-005, 12/8 팀 논의).
//   항아리 옮기기·삼각형 따먹기·딴 개수 구슬 왕은 12/8 기준에 맞지 않아 뺐다.
// - 구슬치기(REQ-GAME-006, P2)는 커뮤니티 안의 놀이다. 컴퓨터와 대결하는 연습 데모만 있고 기록·구슬에 반영하지 않는다.
const topics = ["폐경 증상 이야기", "챌린지 후기", "생활 팁", "자유"] as const;
type Topic = (typeof topics)[number];

export default function Community() {
  const m = useMarbles();
  const { live } = useApp();
  const [topic, setTopic] = useState<Topic>("폐경 증상 이야기");

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>커뮤니티</h1>
        <span className="chip">P2 제안</span>
      </div>

      {/* REQ-COMM-003 상단 고정 안내 */}
      <div className="notice warn">
        <span>!</span>
        <span>이곳은 이용자 간 경험 나눔이며 의료 상담이 아니에요. 진단·약은 의료진과 상의하세요.</span>
      </div>

      {/* REQ-COMM-002 처음 이용 시 공개 범위 안내 */}
      <div className="notice">
        <span>ⓘ</span>
        <span>쓴 글은 로그인한 모든 이용자가 볼 수 있어요. 닉네임으로만 표시되고, 내 글은 언제든 고치거나 지울 수 있어요. 건강 기록·구슬 수는 자동으로 올라가지 않아요.</span>
      </div>

      {live ? <CommunityBoard /> : <div className="card">
        <h2>게시판 미리보기</h2>
        <div className="pills" style={{ marginBottom: 8 }}>
          {topics.map((t) => <button key={t} className={`pill ${topic === t ? "on" : ""}`} onClick={() => setTopic(t)}>{t}</button>)}
        </div>
        {topic === "폐경 증상 이야기" && (
          <div className="notice warn" style={{ marginBottom: 8 }}>
            <span>!</span>
            <span>응급 의심 증상이 있으면 글을 남기지 말고 즉시 119에 연락하세요.</span>
          </div>
        )}
        <p className="sub" style={{ margin: "0 0 8px" }}>게시판은 서버에 연결했을 때 쓸 수 있어요.</p>
        <textarea disabled rows={2} style={{ width: "100%", boxSizing: "border-box" }} placeholder="글쓰기는 준비 중이에요" aria-label="글쓰기 (준비 중)" />
        <p className="sub" style={{ margin: "4px 0 0", fontSize: 12 }}>검사 수치·약 이름·진단·연락처를 쓰면 다른 사람이 볼 수 있어요.</p>
      </div>}

      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <h2>모은 구슬</h2>
          <span style={{ fontSize: 22, fontFamily: "Georgia, serif" }}>{m.total}개</span>
        </div>
        <p className="sub" style={{ margin: 0 }}>
          유리구슬 {m.glass} · 사이다 구슬 {m.cider} · 호박색 구슬 {m.amber}. 지금까지 받은 구슬이라 쉬어 간 날에도 줄지 않아요. 돈이나 경품으로 바꾸지 않아요.
        </p>
        <p className="sub" style={{ margin: "4px 0 0", fontSize: 12 }}>
          게임 한 판마다 유리구슬 1개(하루 {glassDailyCap()}개까지) · 식단 확인을 마친 날 사이다 구슬 1개 · 금연 개근 5일·정근 100일마다 호박색 구슬 1개
        </p>
      </div>

      <MarbleGamePreview />
    </>
  );
}

/** 구슬치기 P2 미리보기 (REQ-GAME-006, 12/8 기준). 결과는 저장하지 않고 구슬도 늘거나 줄지 않는다. */
function MarbleGamePreview() {
  const [power, setPower] = useState(0);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<{ me: number; com: number } | null>(null);
  const dir = useRef(1);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => {
      setPower((p) => {
        const n = p + dir.current * 4;
        if (n >= 100 || n <= 0) dir.current *= -1;
        return Math.max(0, Math.min(100, n));
      });
    }, 30);
    return () => clearInterval(id);
  }, [running]);

  const tap = () => {
    if (!running) { setResult(null); setPower(0); dir.current = 1; setRunning(true); return; }
    setRunning(false);
    // 세기 70 근처가 가장 멀리 굴러가는 것으로 두고, 약간의 무작위를 섞는다.
    const score = (p: number) => Math.max(0, Math.round(100 - Math.abs(p - 70) * 1.5 + (Math.random() * 16 - 8)));
    setResult({ me: score(power), com: score(40 + Math.random() * 60) });
  };

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2>구슬치기</h2>
        <span className="chip">P2 미리보기 · 준비 중</span>
      </div>
      <MarbleGuide />
      <details style={{ margin: "0 0 8px" }}>
        <summary className="sub" style={{ cursor: "pointer" }}>규칙 전체 글로 보기 ›</summary>
      <ul className="sub" style={{ margin: "6px 0 0", paddingLeft: 18 }}>
        <li>컴퓨터와 대결해요. 탭 타이밍으로 세기를 정하고 결과에 약간의 운이 섞여요. 친구 구슬을 걸거나 따먹지 않아요.</li>
        <li>순위판 판은 하루 3판(주 21판)까지 누구나 무료예요.</li>
        <li>더 하고 싶으면 구슬 1개로 한 판 더 할 수 있고, 이 판은 순위에 넣지 않아요.</li>
        <li>순위는 순위판 판 중 한 판 최고 점수로, 서로 수락한 친구 안에서만 보여요. 공개 여부는 직접 골라요.</li>
        <li>주간 1등은 "이번 주 구슬 왕" 타이틀, 월간 1등은 왕구슬·상장을 받아요. 앱 안에서만 쓰고 실물 경품은 없어요.</li>
      </ul>
      </details>
      <div style={{ background: "var(--board)", border: "4px solid var(--board-frame)", borderRadius: 6, height: 18, position: "relative", marginBottom: 8 }} aria-hidden>
        <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${power}%`, background: "#5b8db8" }} />
      </div>
      <button className="ghost" style={{ width: "100%" }} onClick={tap}>
        {running ? "지금 탭해서 세기 정하기" : "컴퓨터와 연습 한 판 (데모)"}
      </button>
      {result && (
        <p className="sub" style={{ margin: "8px 0 0" }}>
          내 점수 {result.me} · 컴퓨터 {result.com}. {result.me >= result.com ? "이번 판은 내가 이겼어요" : "이번 판은 컴퓨터가 이겼어요"}. 연습 판이라 기록·구슬에는 반영하지 않아요.
        </p>
      )}
    </div>
  );
}
