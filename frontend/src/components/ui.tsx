import { useState, type InputHTMLAttributes, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useApp } from "../state/AppState";
import type { GuidanceItem } from "../types";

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
        <span className="logo">W</span>
        <span className="brand">WELLOOP</span>
      </button>
      {right}
    </div>
  );
}

export function Progress({ total, current }: { total: number; current: number }) {
  return (
    <div className="progress" style={{ gridTemplateColumns: `repeat(${total}, 1fr)` }}>
      {Array.from({ length: total }, (_, i) => (
        <span key={i} className={i <= current ? "on" : ""} />
      ))}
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

// 2026-12-16 시인성: 주의(warn)를 맨 위로, 항목마다 큰 아이콘 배지 + 큰 글씨. 문구는 그대로다.
export function GuidanceCard({ items }: { items: GuidanceItem[] }) {
  const sorted = [...items].sort((a, b) => Number(b.icon === "warn") - Number(a.icon === "warn"));
  const warns = items.filter((g) => g.icon === "warn").length;
  return (
    <div className="card guide">
      <h2 className="guide-h">건강관리 안내{warns > 0 && <span className="guide-count">확인 {warns}</span>}</h2>
      <ul className="guide-list">
        {sorted.map((g, i) => (
          <li key={i} className={`guide-${g.icon}`}>
            <span className="guide-ico" aria-hidden="true">{icons[g.icon]}</span>
            <span>{g.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const tabs = [
  { to: "/today", label: "오늘", ic: "⌂" },
  { to: "/challenges", label: "챌린지", ic: "⚑" },
  { to: "/records", label: "기록", ic: "⊕" },
  { to: "/community", label: "커뮤니티", ic: "♙" },
  { to: "/my-health", label: "내 건강", ic: "∿" },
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
