import { useEffect, useState, type ReactNode } from "react";
import { useApp } from "../state/AppState";
import { CommunityBoard, Composer, DiaryCover } from "./communityBoard";

// 커뮤니티 탭 (요구사항 4.13 REQ-COMM-001~005, P2 제안). 게시판(일기장)만 둔다.
// - 서버 모드: 게시판(글·댓글·공감·닉네임·신고·차단)은 communityBoard.tsx(#146). 가짜 데이터 모드는 미리보기만 둔다.
// - 친구 수락·관리자 신고 처리·댓글/공감 알림은 아직 없다.
// - 구슬치기는 2026-12-18 챌린지 화면 맨 아래에서 들어가는 Marbles.tsx로 옮겼다.
const topics = ["SYMPTOM", "CHALLENGE_REVIEW", "TIP", "FREE"] as const;
const topicNames: Record<Topic, string> = { SYMPTOM: "폐경 증상 이야기", CHALLENGE_REVIEW: "챌린지 후기", TIP: "생활 팁", FREE: "자유" };
type Topic = (typeof topics)[number];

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
      <button className="infobtn" aria-expanded={open} onClick={() => setOpen(!open)}>{label}</button>
      {open && <div className="infobox">{children}</div>}
    </>
  );
}

export default function Community() {
  return (
    <>
      <Board />
    </>
  );
}

function Board() {
  const { live } = useApp();
  const [topic, setTopic] = useState<Topic>("SYMPTOM");
  // 안내 두 개는 일기장 표지 맨 위(이름표 위)에 들어간다 (2026-12-21)
  const notices = (
    <>
      {/* REQ-COMM-002 공개 범위 안내: 처음 이용할 때는 펼쳐 두고, 본 뒤로는 ⓘ로 접어 둔다 (#161 리뷰).
          2026-12-21: ⓘ 버튼을 고정 안내 위로 옮겼다 (고정 안내는 그대로 늘 보임) */}
      <div>
        <InfoToggle label="이용 상 주의사항" firstSeenKey="welloop.commScopeNoticeSeen">
          <div className="notice">
            <span>ⓘ</span>
            <span>쓴 글은 로그인한 모든 이용자가 볼 수 있어요. 닉네임으로만 표시되고, 내 글은 언제든 고치거나 지울 수 있어요. 건강 기록·구슬 수는 자동으로 올라가지 않아요.</span>
          </div>
        </InfoToggle>
      </div>
      {/* REQ-COMM-003 상단 고정 안내: 접지 않고 항상 한 줄로 보인다 */}
      <p className="commfixed" role="note">
        <span aria-hidden>!</span>이곳은 이용자 간 경험 나눔이며 의료 상담이 아니에요. 진단·약은 의료진과 상의하세요.
      </p>
    </>
  );
  return (
    <>
      {live ? <CommunityBoard notices={notices} /> : <>
        <DiaryCover top={notices}>
          <div className="sorttabs">
            <select value={topic} onChange={(e) => setTopic(e.target.value as Topic)} aria-label="글 주제">
              {topics.map((t) => <option key={t} value={t}>{topicNames[t]}</option>)}
            </select>
          </div>
        </DiaryCover>
        <div className="feed"><p className="sub feed-empty">일기장은 서버에 연결했을 때 볼 수 있어요.</p></div>
        <Composer topic={topic} onTopic={setTopic} title="" onTitle={() => {}} value="" onChange={() => {}} onSend={() => {}} canSend={false} placeholder="글쓰기는 준비 중이에요" disabled />
      </>}
    </>
  );
}

