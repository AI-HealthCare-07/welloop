import { useState, type InputHTMLAttributes, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useApp } from "../state/AppState";
import type { GuidanceItem } from "../types";
import { LogoMark, Wordmark } from "./Logo";

export function TopBar({ right, onBack }: { right?: ReactNode; onBack?: () => void }) {
  const nav = useNavigate();
  const { auth } = useApp();
  // 왼쪽 위 로고: 로그인했으면 오늘(홈) 화면, 아니면 처음(로그인) 화면으로 간다
  const goHome = () => nav(auth.email ? "/today" : "/");
  return (
    <div className="topbar">
      {onBack && (
        <button className="icon-btn" onClick={onBack} aria-label="뒤로">‹</button>
      )}
      <button type="button" className="home-link" onClick={goHome} aria-label="홈으로">
        <LogoMark size={28} />
        <Wordmark />
      </button>
      {right}
    </div>
  );
}

export function Progress({ total, current }: { total: number; current: number }) {
  return (
    <div className="progress" style={{ gridTemplateColumns: `repeat(${total}, 1fr) auto` }}>
      {Array.from({ length: total }, (_, i) => (
        <span key={i} className={i <= current ? "on" : ""} aria-hidden />
      ))}
      {/* 몇 번째 단계인지 숫자로도 (2026-12-22 UX 점검) */}
      <b className="progress-n" aria-label={`전체 ${total}단계 중 ${current + 1}단계`}>{current + 1}/{total}</b>
    </div>
  );
}

export function Segmented<T extends string>({ options, value, onChange }: {
  options: { value: T; label: string }[]; value: T; onChange: (v: T) => void;
}) {
  return (
    <div className="seg">
      {options.map((o) => (
        <button key={o.value} className={o.value === value ? "on" : ""} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

export function Choices<T extends string>({ options, value, onChange }: {
  options: { value: T; label: string }[]; value: T; onChange: (v: T) => void;
}) {
  return (
    <div className="choices">
      {options.map((o) => (
        <button key={o.value} className={`choice ${o.value === value ? "on" : ""}`} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

export function Pills<T extends string>({ options, value, onChange }: {
  options: { value: T; label: string }[]; value: T; onChange: (v: T) => void;
}) {
  return (
    <div className="pills">
      {options.map((o) => (
        <button key={o.value} className={`pill ${o.value === value ? "on" : ""}`} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

const icons = { check: "✓", info: "ⓘ", diet: "🍴", warn: "!" } as const;

// 2026-12-16: 주의(warn) 항목을 맨 위로 (같은 종류 안에서는 원래 순서). 누를 수 없던 장식 칩은 뺐다.
// titleClassName: 화면마다 카드 제목 크기를 맞출 때 (내 건강은 dash-h2)
export function GuidanceCard({ items, titleClassName }: { items: GuidanceItem[]; titleClassName?: string }) {
  const sorted = [...items].sort((a, b) => Number(b.icon === "warn") - Number(a.icon === "warn"));
  return (
    <div className="card">
      <h2 className={titleClassName}>건강관리 안내</h2>
      {sorted.map((g, i) => (
        <div key={i} className={`notice ${g.icon === "warn" ? "alert" : ""}`}>
          <span>{icons[g.icon]}</span>
          <span>{g.text}</span>
        </div>
      ))}
    </div>
  );
}

// 하단 탭 아이콘 (2026-12-21): 글자 기호 대신 선 아이콘. 색은 탭 글자색(선택 시 강조색)을 따른다(currentColor)
const I = (d: ReactNode) => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>
);
const tabs = [
  // 오늘: 로고처럼 이어지는 고리 안의 하트
  { to: "/today", label: "오늘", ic: I(<><path d="M15.2 3.6A9 9 0 1 1 8.8 3.6" /><path d="M12 16.3c-3.4-2.3-3-5.3-1.2-5.1.6.1 1 .5 1.2 1 .2-.5.6-.9 1.2-1 1.8-.2 2.2 2.8-1.2 5.1z" fill="currentColor" strokeWidth="1.2" /></>) },
  { to: "/challenges", label: "챌린지", ic: I(<path d="M5.5 21V4M5.5 4.5h11.5l-2.5 4 2.5 4H5.5" />) },
  // 기록: 체크한 기록장(클립보드)
  { to: "/records", label: "기록", ic: I(<><rect x="5" y="4.5" width="14" height="16.5" rx="2" /><path d="M9 4.5V3h6v1.5M8.5 12.5l2.3 2.3 4.7-4.8M8.5 18h7" /></>) },
  { to: "/community", label: "커뮤니티", ic: I(<path d="M4 20h4L19.5 8.5l-4-4L4 16zM13.5 6.5l4 4" />) }, // 2026-12-18: 게시판 이름이 일기장이라 연필 아이콘
  { to: "/my-health", label: "내 건강", ic: I(<path d="M4 20h16M7 20v-6M12 20V9M17 20V5" />) }, // 막대그래프
];

export function BottomNav() {
  return (
    <nav className="bottom-nav">
      {tabs.map((t) => (
        <NavLink key={t.to} to={t.to} className={({ isActive }) => (isActive ? "active" : "")}>
          <span className="ic">{t.ic}</span>
          {t.label}
        </NavLink>
      ))}
    </nav>
  );
}

/** 비밀번호 입력칸 + 오른쪽 안 눈 아이콘(보기/숨기기) */
export function PasswordInput({ value, onChange, ...input }: { value: string; onChange: (v: string) => void } & Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type">) {
  const [show, setShow] = useState(false);
  return (
    <span className="pw-wrap">
      <input {...input} type={show ? "text" : "password"} value={value} onChange={(e) => onChange(e.target.value)} />
      <button type="button" className="pw-eye" aria-label={show ? "비밀번호 숨기기" : "비밀번호 보기"} aria-pressed={show} onClick={() => setShow(!show)}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
          <circle cx="12" cy="12" r="3" />
          {show && <line x1="3" y1="3" x2="21" y2="21" />}
        </svg>
      </button>
    </span>
  );
}

/** 나중에 받는 화면을 받는 동안 (App.tsx lazy). phone이면 휴대폰 틀까지 그린다 (위 막대·아래 탭 밖에서 쓸 때) */
export function ScreenLoading({ phone = false }: { phone?: boolean }) {
  const text = <p className="sub" role="status">불러오는 중…</p>;
  return phone ? <div className="phone"><div className="content">{text}</div></div> : text;
}
