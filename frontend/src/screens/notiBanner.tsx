import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { bannerNotifications, buildNotifications, notiIcon, type AppNotification } from "../logic/notiRules";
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

/** 접속 배너 (REQ-NOTI-001·006): 안 읽은 알림 중 우선순위 높은 2건까지. 닫으면 이번 접속 동안 숨긴다. */
export function NotiBanner() {
  const nav = useNavigate();
  const { list, read, open, banner } = useNotifications();
  const [closed, setClosed] = useState(() => sessionStorage.getItem("welloop-banner-closed") === "1");
  const items = banner ?? bannerNotifications(list, read); // 서버 모드는 show_banner(최대 2건)를 따른다
  if (closed || items.length === 0) return null;
  return (
    <div className="card" style={{ padding: "8px 12px", marginBottom: 10 }} role="status">
      {items.map((n) => (
        <button key={n.id} className="list-row" style={{ width: "100%", textAlign: "left", background: "none", border: 0, padding: "4px 0" }} onClick={() => open(n, nav)}>
          <div className="ico">{notiIcon(n.kind)}</div>
          <div className="t" style={{ fontSize: 13, minWidth: 0 }}>{n.text}</div>
        </button>
      ))}
      <button className="link" style={{ fontSize: 12 }} onClick={() => { setClosed(true); try { sessionStorage.setItem("welloop-banner-closed", "1"); } catch { /* 무시 */ } }}>
        배너 닫기
      </button>
    </div>
  );
}
