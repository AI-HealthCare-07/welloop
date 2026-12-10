// 알림 설정(10·11), 알림함(12·13), 대시보드(29), 건강관리 리포트(48~51) + 매퍼.
import { http } from "./client";
import type { Dashboard, NotificationItem, NotificationList, NotificationSetting, NtfType, ReportDetail } from "./types";
import type { NotiKind } from "../mocks/data";
import type { AppNotification } from "../logic/notiRules";
import type { NotificationSettings } from "../state/AppState";
import { shortLabel, toKey, todayKey } from "../logic/dates";

export const listNotifications = () => http.get<NotificationList>("/notifications", { size: 50 });
export const readNotification = (id: number) => http.patch<{ notification_id: number; is_read: boolean }>(`/notifications/${id}/read`);
export const getNotificationSettings = () => http.get<{ items: NotificationSetting[] }>("/users/me/notification-settings");
export const putNotificationSettings = (items: NotificationSetting[]) =>
  http.put<{ updated_count: number; updated_at: string }>("/users/me/notification-settings", {
    settings: items.filter((s) => s.can_disable).map(({ can_disable: _c, ...rest }) => rest),
  });

export const getDashboard = (period?: "1m" | "3m" | "6m" | "1y") => http.get<Dashboard>("/dashboard", { period });
export const createReport = (period_start: string, period_end: string) => http.post<ReportDetail>("/reports", { period_start, period_end });
export const getReport = (id: number) => http.get<ReportDetail>(`/reports/${id}`);

// ── 매퍼 ──
const KIND: Record<NtfType, NotiKind> = {
  CHALLENGE_REMINDER: "CHALLENGE", HEALTH_RECORD: "RECORD", WEEKLY_SUMMARY: "WEEKLY", CHECKUP: "CHECKUP", ACHIEVEMENT: "ACHIEVEMENT", SERVICE_NOTICE: "COMMUNITY",
};
const ROUTE: Record<NotiKind, string> = {
  CHALLENGE: "/challenges", RECORD: "/records", CHECKUP: "/checkup", WEEKLY: "/challenges/report-card", ACHIEVEMENT: "/challenges", COMMUNITY: "/notifications",
};

export function notificationFromDto(n: NotificationItem): AppNotification & { isRead: boolean; showBanner: boolean } {
  const kind = KIND[n.ntf_type] ?? "CHALLENGE";
  const d = new Date(n.created_at);
  const k = toKey(d);
  const at = k === todayKey() ? `오늘 ${d.toTimeString().slice(0, 5)}` : shortLabel(k);
  return { id: n.notification_id, kind, text: n.content, at, to: n.link_target ?? ROUTE[kind], isRead: n.is_read, showBanner: n.show_banner };
}

/** 화면 토글 4개 ↔ 서버 알림 종류 */
const SETTING_TYPE: Record<keyof NotificationSettings, NtfType> = {
  challenge: "CHALLENGE_REMINDER", record: "HEALTH_RECORD", checkup: "CHECKUP", weekly: "WEEKLY_SUMMARY",
};

export function settingsFromDto(items: NotificationSetting[]): NotificationSettings {
  const on = (t: NtfType) => items.find((s) => s.ntf_type === t)?.ntf_enabled ?? true;
  return { challenge: on("CHALLENGE_REMINDER"), record: on("HEALTH_RECORD"), checkup: on("CHECKUP"), weekly: on("WEEKLY_SUMMARY") };
}

export function settingsToDto(cur: NotificationSetting[], s: NotificationSettings): NotificationSetting[] {
  return cur.map((x) => {
    const key = (Object.keys(SETTING_TYPE) as (keyof NotificationSettings)[]).find((k) => SETTING_TYPE[k] === x.ntf_type);
    return key ? { ...x, ntf_enabled: s[key] } : x;
  });
}

/** 대시보드 주간 달성률 → 내 건강 막대 (미집계 주는 null, REQ-DASH-005) */
export function weeklyRatesFromDashboard(d: Dashboard | null): { week: string; rate: number | null }[] {
  return (d?.challenge_achievement_trends.points ?? []).slice(-5).map((p) => ({ week: shortLabel(p.week_start), rate: p.overall_rate }));
}
