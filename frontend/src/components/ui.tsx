import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import type { GuidanceItem } from "../types";

export function TopBar({ right, onBack }: { right?: ReactNode; onBack?: () => void }) {
  return (
    <div className="topbar">
      {onBack && (
        <button className="icon-btn" onClick={onBack} aria-label="뒤로">‹</button>
      )}
      <div className="logo">W</div>
      <div className="brand">WELLOOP</div>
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

export function GuidanceCard({ items }: { items: GuidanceItem[] }) {
  return (
    <div className="card">
      <h2>건강관리 안내</h2>
      {items.map((g, i) => (
        <div key={i} className={`notice ${g.icon === "warn" ? "warn" : ""}`}>
          <span>{icons[g.icon]}</span>
          <span>{g.text}</span>
        </div>
      ))}
      <div className="chips">
        <span className="chip">챌린지</span>
        <span className="chip">건강 기록</span>
        <span className="chip">검진 안내</span>
      </div>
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
