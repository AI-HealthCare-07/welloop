import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { bannerNotifications, buildNotifications, notiIcon, type AppNotification, type NotiViz } from "../logic/notiRules";
import { fromKey } from "../logic/dates";
import { useReveal } from "../components/motion";
import { useApp } from "../state/AppState";
import { notificationFromDto } from "../api/engagement";

/** 지금 상태로 만든 알림 목록 (알림함·배너·🔔 배지 공용) */
export function useNotifications() {
  const app = useApp();
  // 서버 모드: GET /notifications (문구·이동 경로·배너 여부는 서버가 정한다). mock: 지금 상태로 템플릿을 채운다.
  const serverList = app.live ? (app.server.notifications?.items ?? []).map(notificationFromDto) : null;
  const list: AppNotification[] = serverList ?? buildNotifications({
    assessment: app.assessment,
    logs: app.logs,
    selected: app.selectedChallenges,
    settings: app.notificationSettings,
  });
  const banner = serverList ? serverList.filter((n) => n.showBanner && !app.readNotifications.includes(n.id)) : null;
  const open = (n: AppNotification, nav: (to: string) => void) => { app.markRead(n.id); nav(n.to); };
  return { list, read: app.readNotifications, open, banner };
}

/**
 * 접속 배너 (REQ-NOTI-001·006): 안 읽은 알림 중 우선순위 높은 2건까지. 닫으면 이번 접속 동안 숨긴다.
 * 화면을 가리지 않게 한 줄 쪽지로 접어 두고, 누르면 펼친다. 내용·건수는 펼친 배너와 같다.
 */
export function NotiBanner() {
  const nav = useNavigate();
  const { list, read, open, banner } = useNotifications();
  const [closed, setClosed] = useState(() => sessionStorage.getItem("welloop-banner-closed") === "1");
  const [expanded, setExpanded] = useState(false);
  const items = banner ?? bannerNotifications(list, read); // 서버 모드는 show_banner(최대 2건)를 따른다
  if (closed || items.length === 0) return null;
  const close = () => { setClosed(true); try { sessionStorage.setItem("welloop-banner-closed", "1"); } catch { /* 무시 */ } };
  if (!expanded) {
    return (
      <div className="noti-slip" role="status">
        <button className="noti-slip-main" aria-expanded={false} aria-label={`안 읽은 알림 ${items.length}건 펼치기`} onClick={() => setExpanded(true)}>
          <span aria-hidden>{notiIcon(items[0].kind)}</span>
          <span className="noti-slip-text">{items[0].text}</span>
          {items.length > 1 && <span className="noti-slip-more">+{items.length - 1}</span>}
        </button>
        <button className="noti-slip-x" aria-label="배너 닫기" onClick={close}>✕</button>
      </div>
    );
  }
  return (
    <div className="card" style={{ padding: "8px 12px", marginBottom: 10 }} role="status">
      {items.map((n) => (
        <button key={n.id} className="list-row" style={{ width: "100%", textAlign: "left", background: "none", border: 0, padding: "4px 0" }} onClick={() => open(n, nav)} aria-label={n.text}>
          <div className="ico">{notiIcon(n.kind)}</div>
          <div className="t" style={{ fontSize: "var(--fs-xs)", minWidth: 0, flex: 1 }}>{n.viz ? <BannerViz v={n.viz} /> : n.text}</div>
        </button>
      ))}
      <button className="link" style={{ fontSize: "var(--fs-xs)" }} onClick={close}>
        배너 닫기
      </button>
      <button className="link" style={{ fontSize: "var(--fs-xs)" }} onClick={() => setExpanded(false)}>접기</button>
    </div>
  );
}

const ym = (k: string) => `${k.slice(2, 4)}.${k.slice(5, 7)}`;
const monthsBetween = (a: string, b: string) => {
  const x = fromKey(a), y = fromKey(b);
  return (y.getFullYear() - x.getFullYear()) * 12 + (y.getMonth() - x.getMonth());
};

/** 배너 알림을 글 대신 그림으로 (2026-12-10 인터페이스 개선). 전체 문장은 버튼 aria-label에 남긴다. */
function BannerViz({ v }: { v: NotiViz }) {
  const on = useReveal();
  if (v.type === "checkup") {
    // 마지막 검사일 → 다음 검사 시기(12개월) 사이에서 오늘의 위치. 검사 수치는 넣지 않는다(REQ-NOTI-007).
    const total = fromKey(v.due).getTime() - fromKey(v.exam).getTime();
    const done = Math.min(1, Math.max(0, (fromKey(v.today).getTime() - fromKey(v.exam).getTime()) / total));
    const left = monthsBetween(v.today, v.due);
    const overdue = v.today >= v.due;
    return (
      <span className="nb-viz">
        <b>{overdue ? "지질검사 받을 시기예요" : `다음 지질검사 · ${v.due.slice(0, 4)}년 ${Number(v.due.slice(5, 7))}월쯤`}</b>
        <span className="nb-track" aria-hidden="true">
          <span className="grow-x" style={{ width: on ? `${done * 100}%` : 0 }} />
          <span className="nb-dot" style={{ left: `${done * 100}%` }} />
        </span>
        <span className="nb-ends" aria-hidden="true">
          <span>{ym(v.exam)} 검사</span>
          <span>{overdue ? "지금" : left > 0 ? `약 ${left}개월 남음` : "이번 달"}</span>
          <span>{ym(v.due)}</span>
        </span>
        <span className="nb-sub">의료진 권고가 있으면 그에 따라요</span>
      </span>
    );
  }
  return (
    <span className="nb-viz">
      <b>지난주 생활통지표 · 기록한 날 {v.count}일</b>
      <span className="nb-week" aria-hidden="true">
        {["월", "화", "수", "목", "금", "토", "일"].map((d, i) => (
          <span key={d} className={`nb-day${v.days[i] ? " on" : ""}`} style={{ transitionDelay: on ? `${i * 60}ms` : "0ms", transform: on ? "scale(1)" : "scale(.4)" }}>{d}</span>
        ))}
      </span>
      <span className="nb-sub">{v.summary}</span>
    </span>
  );
}
