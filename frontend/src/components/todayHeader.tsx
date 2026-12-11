// 오늘 화면 머리 (2026-12-11 참고 시안 기법 적용, before·after 목업 승인).
// - 두 톤 제목: 진한 줄 + 회색 줄. 회색도 큰 글씨라 대비 3:1 이상(--muted).
// - 상태 알약: 숫자보다 먼저 "언제 검사한 값인지"를 보이게 한다(검사값은 몇 년 전 값일 수 있음, #142 리뷰).
// - 요일 띠: 이번 주 월~일, 오늘은 진하게, 기록(챌린지·운동·식단·금연, hasAnyRecord)이 있는 날은 점. 연속 주(REQ-GAME-001)는 알약 옆 칩으로 그대로.
import { useApp } from "../state/AppState";
import { fromKey, todayKey, weekKeys } from "../logic/dates";
import { hasAnyRecord } from "../logic/notiStreak";
import { WeekStreak } from "../screens/notiStreak";
import { elapsed } from "./ldlResultCard";
import "./todaySoft.css";

const DOW = ["일", "월", "화", "수", "목", "금", "토"];

function statusText(hasLdl: boolean, examDate: string | null, expired: boolean): string {
  if (!hasLdl) return "검진 결과를 넣으면 내 결과가 보여요";
  if (expired) return "검사일부터 2년이 지났어요";
  return examDate ? `${elapsed(examDate)} 검사 기준` : "입력한 검사 결과 기준";
}

export function TodayHeader({ consent, hasLdl, examDate, expired }: {
  /** 건강정보 동의. 안 했으면 상태 알약·요일 띠 없이 제목만 */
  consent: boolean;
  hasLdl: boolean;
  examDate: string | null;
  expired: boolean;
}) {
  const { logs } = useApp();
  const today = todayKey();
  const t = fromKey(today);
  const week = weekKeys(today);
  return (
    <header className="th">
      <p className="th-date">{t.getMonth() + 1}월 {t.getDate()}일 {DOW[t.getDay()]}요일</p>
      <h1 className="th-title">오늘의 건강,<br /><span>한눈에 봐요.</span></h1>
      {consent && (
        <>
          <div className="th-row">
            <span className="th-pill"><i aria-hidden="true" />{statusText(hasLdl, examDate, expired)}</span>
            <WeekStreak compact />
          </div>
          <ol className="th-week" aria-label="이번 주 기록">
            {week.map((d) => {
              const day = fromKey(d);
              const done = d <= today && hasAnyRecord(logs, d);
              const label = `${day.getMonth() + 1}월 ${day.getDate()}일 ${DOW[day.getDay()]}요일${d === today ? ", 오늘" : ""}${done ? ", 기록 있음" : ""}`;
              return (
                <li key={d} className={`${d === today ? "on" : ""}${done ? " done" : ""}`} aria-label={label}>
                  <span aria-hidden="true">{DOW[day.getDay()]}</span>
                  <b aria-hidden="true">{day.getDate()}</b>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </header>
  );
}
