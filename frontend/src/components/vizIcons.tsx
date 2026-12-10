// 시각화 2단계 아이콘 (2026-12-10 인터페이스 개선). 뜻을 떠올리게 하는 단순한 선 그림이고 진단·판정 표시가 아니다.
// 글자는 아이콘 옆에 그대로 두고, 아이콘은 aria-hidden으로 읽지 않는다.
import type { ReactNode } from "react";

export const Ico = ({ children, size = 22 }: { children: ReactNode; size?: number }) => (
  <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
);

export const ICONS = {
  chest: <Ico><path d="M12 20s-7-4.3-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.7-7 10-7 10z" /><path d="M12.5 8l-2 3.5h3l-2 3.5" /></Ico>,
  breath: <Ico><path d="M3 9h11a3 3 0 1 0-3-3" /><path d="M3 13h15a3 3 0 1 1-3 3" /><path d="M3 17h7" /></Ico>,
  back: <Ico><circle cx="12" cy="4.5" r="2" /><path d="M12 7v13M9 10h6M9.5 14h5" /><path d="M7 11l-2 2M17 11l2 2" /></Ico>,
  numb: <Ico><path d="M7 21v-6l-2-3V7a1.5 1.5 0 0 1 3 0v4M8 11V5a1.5 1.5 0 0 1 3 0v6M11 11V6a1.5 1.5 0 0 1 3 0v5M14 11V8a1.5 1.5 0 0 1 3 0v7l-2 6" /><path d="M19 4l1-1M20 7h1.5M3 6H1.5" /></Ico>,
  weak: <Ico><circle cx="9" cy="4.5" r="2" /><path d="M9 7v7l-2 7M9 14l3 7M9 9l-4 3M9 9l5 1" /><path d="M17 12v6M15 16l2 2 2-2" /></Ico>,
  eye: <Ico><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z" /><circle cx="12" cy="12" r="2.5" /></Ico>,
  speech: <Ico><path d="M4 5h16v10H9l-5 4z" /><path d="M8 10l2-2 2 3 2-2 2 2" /></Ico>,
  confused: <Ico><circle cx="12" cy="12" r="9" /><path d="M12 12a2 2 0 1 1 2-2c0 1.5-2 1.5-2 3.5" /><path d="M12 16.5v.5" /></Ico>,
  dizzy: <Ico><path d="M12 12a1 1 0 1 1 1-1 2.5 2.5 0 1 1-2.5 2.5A4 4 0 1 1 14.5 9.5 5.5 5.5 0 1 1 9 17" /></Ico>,
  nausea: <Ico><path d="M8 4h8M9 4v3a6 6 0 1 0 6 0V4" /><path d="M8.5 14c1-1 2-1 3 0s2 1 3 0" /></Ico>,
  faint: <Ico><circle cx="5" cy="16" r="2" /><path d="M7.5 16H20M10 16l2-3h5l2 3" /><path d="M12 7l1.5-1.5M15 8V6M18 7l-1.5-1.5" /></Ico>,
  tired: <Ico><rect x="3" y="8" width="16" height="9" rx="2" /><path d="M21 11v3" /><path d="M6 11v3" /></Ico>,
  neck: <Ico><circle cx="12" cy="5" r="3" /><path d="M10.5 8v3M13.5 8v3M7 21v-4a5 5 0 0 1 10 0v4" /><path d="M5 9l1.5 1M19 9l-1.5 1" /></Ico>,
  head: <Ico><circle cx="12" cy="12" r="6" /><path d="M12 2v2M4.9 4.9l1.4 1.4M2 12h2M19.1 4.9l-1.4 1.4M22 12h-2" /><path d="M9.5 13.5c1.5 1 3.5 1 5 0" /></Ico>,
  blur: <Ico><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z" strokeDasharray="2 2" /><circle cx="12" cy="12" r="2.5" strokeDasharray="1.5 1.5" /></Ico>,
  palp: <Ico><path d="M12 20s-7-4.3-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.7-7 10-7 10z" /><path d="M7 12h2.5l1-2 2 4 1-2H17" /></Ico>,
  face: <Ico><circle cx="12" cy="12" r="9" /><path d="M9 10v.5M15 9.5v1" /><path d="M8.5 15.5c1.5.5 3 .3 4.5-.5l2.5 1.5" /><path d="M12 3v18" strokeDasharray="1.5 2" /></Ico>,
  mind: <Ico><path d="M9 21v-3a7 7 0 1 1 8-6.9l1.5 3.4H17v3.5h-3" /><path d="M10 9.5l3 3M13 9.5l-3 3" /></Ico>,
  // 결과지 찾기 단계
  login: <Ico><rect x="6" y="3" width="12" height="18" rx="2" /><circle cx="12" cy="10" r="2.5" /><path d="M9 16c1-1.5 5-1.5 6 0" /></Ico>,
  menu: <Ico><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M8 9h8M8 12h8M8 15h5" /></Ico>,
  pdf: <Ico><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v4h4" /><path d="M12 11v6M9.5 14.5L12 17l2.5-2.5" /></Ico>,
  upload: <Ico><path d="M12 16V5M8 9l4-4 4 4" /><path d="M4 15v4h16v-4" /></Ico>,
  type: <Ico><rect x="3" y="7" width="18" height="10" rx="2" /><path d="M7 12h.01M11 12h.01M15 12h2" /></Ico>,
  look: <Ico><circle cx="10.5" cy="10.5" r="6" /><path d="M15 15l5 5" /><path d="M8 10.5h5" /></Ico>,
};
export type IconKey = keyof typeof ICONS;
