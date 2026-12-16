import { useNavigate } from "react-router-dom";
import type { Code } from "../logic/challenges";

// 챌린지 화면 공통 머리(칠판 이름·제목·뒤로가기). Challenges.tsx와 ChallengePicker.tsx가 함께 쓴다.
// 두 파일 어느 쪽도 가져오지 않아야 순환 import가 생기지 않는다.

/** 칠판에 쓰는 이름: 놀이 이름 + 작은 글씨로 실제 챌린지 이름 */
export const boardName: Record<Code, [string, string]> = {
  "DIT-10": ["양은 도시락", "식단사진기록"],
  "SMK-10": ["금연 출석부", "금연연속일수"],
  "ACT-11": ["연탄 부수기", "제자리 걷기"],
  "ACT-12": ["딱지 치기", "의자 앉았다 일어나기"],
  "ACT-13": ["칠판 지우기", "앉아서 팔 들기"],
};

/** 챌린지 화면 제목: 교실 칠판과 같은 이름 + 작은 글씨 */
export function BoardTitle({ code }: { code: Code }) {
  const [name, sub] = boardName[code];
  return <>{name} <small className="titlesub">{sub}</small></>;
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
