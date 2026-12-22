// 웹 내부 알림 만들기 (요구사항 4.9, REQ-NOTI-001·003·004·006·007).
// 백엔드 GET /notifications 연결 전, mocks/data.ts 템플릿에 지금 상태(기록·검진일·안전 제한)를 넣어 화면용으로 만든다.
// 문구는 미리 정한 템플릿만 쓰고(REQ-NOTI-007) 검사 수치·예측 결과는 넣지 않는다.
import { challenges, notifications as templates, type NotiKind } from "../mocks/data";
import type { Assessment, Challenge, PracticeLogs } from "../types";
import { bpHoldInfo } from "./challenges";
import { BP_WEEK_MIN_DAYS, weeklyHomeBp } from "./bpStats";
import { addDays, shortLabel, todayKey, weekKeys } from "./dates";
import { boardName } from "../screens/challengeHeader";
import { hasAnyRecord, hasHistoryBefore, lastWeek, recordedDays, weekRate, weekStage, weekStreak } from "./notiStreak";

/** 배너에서 글 대신 그림으로 보여 줄 값 (2026-12-10 인터페이스 개선). 없으면 text만 보여 준다(서버 모드 등). */
export type NotiViz =
  | { type: "checkup"; exam: string; due: string; today: string; stages?: never }
  | { type: "week"; days: boolean[]; count: number; summary: string };

export interface AppNotification { id: number; kind: NotiKind; text: string; at: string; to: string; viz?: NotiViz }

// REQ-NOTI-006 우선순위: 검진 > 주간 요약 > 실천 독려 > 건강 기록 > 성취 > 커뮤니티
const priority: Record<NotiKind, number> = { CHECKUP: 0, WEEKLY: 1, CHALLENGE: 2, RECORD: 3, ACHIEVEMENT: 4, COMMUNITY: 5 };
const routeOf: Record<NotiKind, string> = {
  CHALLENGE: "/challenges",
  RECORD: "/records",
  CHECKUP: "/checkup",
  WEEKLY: "/challenges/report-card",
  ACHIEVEMENT: "/challenges",
  COMMUNITY: "/community",
};

/** 다음 지질검사 시기 = 예정일(입력 항목 등재 전이라 없음) 또는 마지막 LDL 검사일 + 12개월 (REQ-NOTI-003) */
export function nextCheckupDate(a: Assessment): string | null {
  const exam = a.checkup?.exam_date;
  if (!exam || a.checkup?.ldl == null) return null;
  const [y, m, d] = exam.split("-");
  return `${Number(y) + 1}-${m}-${d}`;
}

interface Ctx {
  assessment: Assessment;
  logs: PracticeLogs;
  selected: Challenge["code"][];
  settings: { challenge: boolean; record: boolean; checkup: boolean; weekly: boolean };
}

export function buildNotifications({ assessment, logs, selected, settings }: Ctx): AppNotification[] {
  const t = todayKey();
  const out: AppNotification[] = [];
  // 건강정보 미동의면 건강정보로 만드는 알림은 보내지 않아요 (REQ-AUTH-003)
  if (!assessment.consent_health_data) return out;
  const on: Partial<Record<NotiKind, boolean>> = { CHALLENGE: settings.challenge, RECORD: settings.record, CHECKUP: settings.checkup, WEEKLY: settings.weekly };
  // 혈압 안전 제한 (logs.bpHold 또는 오늘·검진 혈압, logic/challenges.ts bpHoldInfo)
  const hold = bpHoldInfo(assessment, logs);

  for (const tpl of templates) {
    if (on[tpl.kind] === false) continue;
    let text = tpl.text;
    let at = tpl.at;
    let viz: NotiViz | undefined;

    if (tpl.kind === "CHALLENGE") {
      // 실천 독려: 챌린지를 묶어 하루 1건. 안전 제한 중인 운동 챌린지는 빼고, 남는 게 없으면 만들지 않는다.
      // 응급 의심이면 모든 챌린지의 실천 독려를 멈춘다 (설계서 6.5, REQ-NOTI-002).
      if (hold?.reason === "EMERGENCY") continue;
      const active = selected.filter((c) => !(hold && challenges.find((x) => x.code === c)?.category === "ACTIVITY"));
      if (active.length === 0) continue;
      // 당일 기록을 마쳤으면 해소된 알림이라 보이지 않는다 (REQ-NOTI-001·006)
      if (hasAnyRecord(logs, t)) continue;
      // 28일 넘게 기록이 없으면 독려를 멈춘다 (REQ-NOTI-006). 7일 감쇠(주 1회)는 백엔드에서 처리.
      const quiet28 = Array.from({ length: 28 }, (_, i) => addDays(t, -i - 1)).every((d) => !hasAnyRecord(logs, d));
      if (quiet28) continue;
    }

    if (tpl.kind === "CHECKUP") {
      const due = nextCheckupDate(assessment);
      if (!due) continue; // LDL 기록이 없으면 알림 대신 화면 안내 (REQ-PRED-003)
      const [y, m] = due.split("-");
      text = due <= t
        ? "마지막 LDL 검사일로부터 12개월이 지나 지질검사를 받을 시기예요. 결과가 나오면 등록해 주세요. 의료진 권고가 있으면 그에 따르세요."
        : `다음 지질검사 시기는 ${y}년 ${Number(m)}월쯤이에요(마지막 LDL 검사일로부터 12개월). 의료진 권고가 있으면 그에 따르세요.`;
      at = due <= t ? shortLabel(due) : "검진 안내";
      viz = { type: "checkup", exam: assessment.checkup!.exam_date!, due, today: t };
    }

    if (tpl.kind === "RECORD") {
      // 가정혈압 주 평균은 잰 날 5일 이상이어야 보인다(첫날 빼고, logic/bpStats.ts). 이번 주 잰 날 수로 문구를 채우고, 다 채우면 알림을 거둔다.
      const { measuredDays: measured, need } = weeklyHomeBp(logs, weekKeys(t), t);
      if (need === 0) continue;
      text = measured === 0 ? `이번 주 혈압을 ${BP_WEEK_MIN_DAYS}일 재면 평균을 볼 수 있어요.` : `이번 주 혈압을 ${need}일 더 재면 평균을 볼 수 있어요.`;
      at = "이번 주";
    }

    if (tpl.kind === "WEEKLY") {
      // 이번 주에 처음 시작했으면 요약할 지난주가 없다
      if (!hasHistoryBefore(logs, weekKeys(t)[0])) continue;
      // 월요일 주간 요약: 직전 주 4단계 표시 · 연속 주 · 기록한 날 수 (REQ-NOTI-004). 수치 변화·예측은 넣지 않는다.
      const w = lastWeek(t);
      const judged = selected.length ? selected : (["DIT-10"] as Challenge["code"][]);
      const days = recordedDays(logs, w);
      if (days === 0) {
        text = "지난주 생활통지표가 나왔어요. 지난주는 기록이 없어요. 이번 주에 가볍게 다시 시작해요.";
      } else {
        // 문장으로 읽히게: "양은 도시락은 시작했고, 7일 기록했어요. 이번 주에 다시 이어 가요." (2026-12-22 UX 점검)
        const stageOf = (c: Challenge["code"]) => weekStage(weekRate(c, logs, w));
        const stages = judged.map((c) => `${boardName[c][0]} ${stageOf(c)}`).join(" · ");
        const said = judged.map((c) => `${topicOf(boardName[c][0])} ${STAGE_VERB[stageOf(c)] ?? "기록했고"}`).join(", ");
        const { current } = weekStreak(judged, logs, addDays(w[0], 6));
        const streak = current > 0 ? `${current}주째 이어가는 중` : "다시 시작해요";
        text = `지난주 생활통지표가 나왔어요. ${said}, ${days}일 기록했어요. ${current > 0 ? `${current}주째 이어 가고 있어요.` : "이번 주에 다시 이어 가요."}`;
        viz = { type: "week", days: w.map((d) => hasAnyRecord(logs, d)), count: days, summary: `${stages} · ${streak}` };
      }
      at = `${shortLabel(weekKeys(t)[0])} (월)`;
    }

    out.push({ id: tpl.id, kind: tpl.kind, text, at, to: routeOf[tpl.kind], ...(viz ? { viz } : {}) });
  }
  return out;
}

/** 접속 배너: 안 읽은 알림 중 우선순위 높은 순 최대 2건 (REQ-NOTI-006) */
export function bannerNotifications(list: AppNotification[], read: number[]): AppNotification[] {
  return list.filter((n) => !read.includes(n.id)).sort((a, b) => priority[a.kind] - priority[b.kind]).slice(0, 2);
}

export const notiIcon = (k: NotiKind) =>
  k === "CHALLENGE" ? "⚑" : k === "RECORD" ? "♥" : k === "CHECKUP" ? "🩺" : k === "WEEKLY" ? "📒" : k === "ACHIEVEMENT" ? "🏅" : "💬";

/** 주 끝 단계(weekStage) → 알림 문장용 말 */
const STAGE_VERB: Record<string, string> = { "달성": "달성했고", "거의 달성": "거의 달성했고", "시작함": "시작했고", "쉬어 간 주": "쉬어 갔고", "이번 주 기록이 없어요": "기록이 없었고" };
/** 받침이 있으면 "은", 없으면 "는" */
function topicOf(name: string): string {
  const code = name.charCodeAt(name.length - 1) - 0xac00;
  return name + (code >= 0 && code < 11172 && code % 28 !== 0 ? "은" : "는");
}
