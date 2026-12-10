import { useState } from "react";
import { glassDailyCap } from "../logic/challenges";
import { useMarbles } from "../state/views";
import { useApp } from "../state/AppState";
import { CommunityBoard } from "./communityBoard";
import { MarbleGame } from "./MarbleGame";

// 커뮤니티 탭 (요구사항 4.13 REQ-COMM-001~005, P2 제안).
// - 서버 모드: 게시판(글·댓글·공감·닉네임·신고·차단)은 communityBoard.tsx. 가짜 데이터 모드는 미리보기만 둔다.
// - 친구 수락·관리자 신고 처리·댓글/공감 알림은 아직 없다.
// - 구슬: MVP는 누적 획득 구슬(줄지 않음)만 보여준다 (REQ-GAME-005, 12/8 팀 논의).
//   항아리 옮기기·삼각형 따먹기·딴 개수 구슬 왕은 12/8 기준에 맞지 않아 뺐다.
// - 구슬치기(REQ-GAME-006, P2)는 MarbleGame.tsx. 하루 3번 무료, 이후 챌린지 구슬 1개씩. 누적 구슬은 줄지 않는다.
const topics = ["폐경 증상 이야기", "챌린지 후기", "생활 팁", "자유"] as const;
type Topic = (typeof topics)[number];

export default function Community() {
  const { live, auth } = useApp();
  // TODO(데모 체크용, 나중에 지움): 이 계정에만 구슬 종류별 2개씩 더해 보여준다. 서버 기록은 그대로다.
  const bonus = auth.email === "test1234@naver.com" ? 2 : 0;
  const raw = useMarbles();
  const m = { ...raw, glass: raw.glass + bonus, cider: raw.cider + bonus, amber: raw.amber + bonus, total: raw.total + bonus * 3 };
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

      <MarbleGame counts={{ glass: m.glass, cider: m.cider, amber: m.amber }} />
    </>
  );
}
