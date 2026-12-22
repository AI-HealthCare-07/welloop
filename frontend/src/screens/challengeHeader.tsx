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

/** 챌린지 아이콘: 집 운동 세 개는 놀이 이름에 맞춘 그림(연탄·딱지·칠판지우개), 식단·금연도 그림(양은 도시락·출석부). 이모지는 쓰지 않는다 */
const ICON: Record<Code, React.ReactNode> = {
  // 양은 도시락: 위에서 본 은색 통 + 밥 칸(콩 박힌 잡곡밥, 작게 보면 주사위 같아 콩은 3개만 · #274 리뷰) + 나물·김치 칸 (식단 화면 도시락 그림과 같은 구성)
  "DIT-10": (
    <svg viewBox="0 0 24 24" width="1.4em" height="1.4em" style={{ verticalAlign: "-0.3em" }} aria-hidden>
      <rect x="2" y="4.5" width="20" height="15" rx="2.2" fill="#c3c7cb" stroke="#e9e2cf" strokeWidth="1" />
      <rect x="3.6" y="6" width="9.4" height="12" rx="1.2" fill="#f3eee2" />
      {[[6.4, 9.6], [9.8, 12.4], [7, 15.2]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="0.75" fill="#4a3a32" />)}
      <rect x="14.2" y="6" width="6.2" height="5.4" rx="1" fill="#7fa65a" />
      <rect x="14.2" y="12.6" width="6.2" height="5.4" rx="1" fill="#c8553d" />
    </svg>
  ),
  // 출석부: 초록 표지 공책 + 이름표 + 출석 동그라미 (빨간 금지 표시는 칠판에서 경고처럼 보여 뺐다)
  "SMK-10": (
    <svg viewBox="0 0 24 24" width="1.4em" height="1.4em" style={{ verticalAlign: "-0.3em" }} aria-hidden>
      <rect x="4" y="2.5" width="16" height="19" rx="1.5" fill="#3f7a52" stroke="#e9e2cf" strokeWidth="1" />
      <rect x="4" y="2.5" width="3" height="19" rx="1" fill="#2c5a3b" />
      <rect x="9" y="5.5" width="8.5" height="4" rx="0.6" fill="#f5f1e6" />
      <path d="M10.3 7.5h5.9" stroke="#8a7a5c" strokeWidth="0.9" />
      <circle cx="13.2" cy="15" r="3.2" fill="none" stroke="#e9c46a" strokeWidth="1.4" />
      <path d="M11.8 15l1 1 1.8-2" fill="none" stroke="#e9c46a" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  // 연탄: 구멍 뚫린 윗면 + 검은 몸통
  "ACT-11": (
    <svg viewBox="0 0 24 24" width="1.4em" height="1.4em" style={{ verticalAlign: "-0.3em" }} aria-hidden>
      <path d="M4 8v10c0 2 3.6 3.5 8 3.5s8-1.5 8-3.5V8" fill="#2f2f2f" stroke="#e9e2cf" strokeWidth="1" />
      <path d="M4 12.5c0 2 3.6 3.5 8 3.5s8-1.5 8-3.5" fill="none" stroke="#474747" strokeWidth="0.8" />
      <ellipse cx="12" cy="8" rx="8" ry="3.5" fill="#5a5a5a" stroke="#e9e2cf" strokeWidth="1" />
      {[[12, 8], [8.6, 7.4], [15.4, 7.4], [9.4, 9.2], [14.6, 9.2], [12, 6.2]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="0.85" fill="#1c1c1c" />)}
    </svg>
  ),
  // 딱지: 대각선으로 접힌 네 삼각형 + 가운데 접힌 자리
  "ACT-12": (
    <svg viewBox="0 0 24 24" width="1.4em" height="1.4em" style={{ verticalAlign: "-0.3em" }} aria-hidden>
      <path d="M3 3h18L12 12z" fill="#c4473a" /><path d="M21 21H3l9-9z" fill="#c4473a" />
      <path d="M3 3v18l9-9z" fill="#3e6db3" /><path d="M21 3v18l-9-9z" fill="#3e6db3" />
      <path d="M3 3l18 18M21 3L3 21" stroke="#f3ead2" strokeWidth="0.9" />
      <rect x="8.5" y="8.5" width="7" height="7" transform="rotate(45 12 12)" fill="none" stroke="#f3ead2" strokeWidth="0.9" />
    </svg>
  ),
  // 칠판지우개: 나무 손잡이 + 회색 펠트 + 분필 가루
  "ACT-13": (
    <svg viewBox="0 0 24 24" width="1.4em" height="1.4em" style={{ verticalAlign: "-0.3em" }} aria-hidden>
      <rect x="3" y="7" width="18" height="7" rx="2" fill="#c48a4c" />
      <rect x="3" y="13" width="18" height="4" rx="1" fill="#6f6f6f" />
      <circle cx="6" cy="20" r="1.2" fill="#f5f1e6" /><circle cx="10.5" cy="21" r="0.9" fill="#f5f1e6" /><circle cx="15" cy="20.2" r="1.1" fill="#f5f1e6" /><circle cx="19" cy="21.2" r="0.8" fill="#f5f1e6" />
    </svg>
  ),
};
export const ChallengeIcon = ({ code }: { code: Code }) => <>{ICON[code]}</>;

/** 챌린지 화면 제목: 교실 칠판과 같은 이름 + 작은 글씨 */
export function BoardTitle({ code }: { code: Code }) {
  const [name, sub] = boardName[code];
  return <>{name} <small className="titlesub">{sub}</small></>;
}

/** 챌린지 화면 제목 앞 "←" 뒤로가기. 브라우저 기록과 상관없이 항상 교실(챌린지 탭 첫 화면)로 간다. */
export function BackBar({ to = "/challenges", label = "교실로 돌아가기" }: { to?: string; label?: string }) {
  const nav = useNavigate();
  return (
    <button className="backbtn" aria-label={label} onClick={() => nav(to)}>
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden><path d="M20 12H5M11 5l-7 7 7 7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </button>
  );
}

/** 챌린지 화면 맨 아래 교실로 돌아가기 */
export function BackToClass() {
  const nav = useNavigate();
  return <button className="link" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>;
}
