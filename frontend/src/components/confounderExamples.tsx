// 초기 문진 Q0 예시(월경 주기에 영향을 줄 수 있는 상황 6가지)를 그림 타일로 보여 준다 (2026-12-10 인터페이스 개선).
// 아이콘은 뜻을 떠올리게 하는 단순한 선 그림이고 진단·판정 표시가 아니다. 글자는 원래 예시 문구 그대로 둔다.
import type { ReactNode } from "react";

const I = ({ children }: { children: ReactNode }) => (
  <svg viewBox="0 0 32 32" width="30" height="30" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
);

const items: { icon: ReactNode; text: string }[] = [
  { text: "임신·수유", icon: <I><circle cx="16" cy="8" r="3.5" /><path d="M12 30v-9c0-4 1.5-7 4-7s4 2 6 5c1.5 2.5 0 5-3 5h-3" /><path d="M20 30v-6" /></I> },
  { text: "자궁적출·난소절제", icon: <I><path d="M9 7c3 0 5 2 7 2s4-2 7-2" /><path d="M16 9v6c0 4-2 7-5 7" /><path d="M16 15c0 4 2 7 5 7" /><path d="M6 26l20-20" strokeDasharray="2.5 2.5" /></I> },
  { text: "현재 또는 최근 3개월 이내 호르몬 피임제·호르몬 요법·호르몬 자궁내장치 사용", icon: <I><rect x="6" y="9" width="20" height="14" rx="7" /><path d="M16 9v14" /><circle cx="11" cy="16" r="1" fill="currentColor" /></I> },
  { text: "최근 6개월 이내 호르몬 피임 주사제 투여", icon: <I><path d="M22 4l6 6" /><path d="M25 7L12 20l-4 0 0-4L21 3" /><path d="M8 20l-4 4" /><path d="M15 10l3 3" /></I> },
  { text: "항암·방사선 치료에 따른 월경 변화", icon: <I><circle cx="16" cy="16" r="3" /><path d="M16 4v5M16 23v5M4 16h5M23 16h5M7.5 7.5l3.5 3.5M21 21l3.5 3.5M7.5 24.5l3.5-3.5M21 11l3.5-3.5" /></I> },
  { text: "기존 질환에 따른 월경불순", icon: <I><rect x="5" y="7" width="22" height="20" rx="3" /><path d="M5 13h22M11 4v5M21 4v5" /><path d="M10 19h3l2 3 3-6 2 3h2" /></I> },
];

export function ConfounderExamples() {
  return (
    <>
      <p className="sub" style={{ margin: "2px 0 8px" }}>예를 들면 이런 경우예요</p>
      <ul className="ex-grid">
        {items.map((it) => (
          <li key={it.text}>
            <span className="ex-ico">{it.icon}</span>
            <span>{it.text}</span>
          </li>
        ))}
      </ul>
      <p className="sub" style={{ margin: "8px 0 0", fontSize: "var(--fs-xs)" }}>자세한 사유는 묻지 않아요.</p>
    </>
  );
}
