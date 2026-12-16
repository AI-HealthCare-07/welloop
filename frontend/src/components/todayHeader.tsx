// 오늘 화면 머리 (2026-12-11 참고 시안 기법 적용, before·after 목업 승인).
// - 두 톤 제목: 진한 줄 + 회색 줄. 회색도 큰 글씨라 대비 3:1 이상(--muted).
// - 검사 시점("언제 검사한 값인지", #142 리뷰)은 검사 결과 카드 검사일 줄이 보여 준다. 머리 상태 알약은 겹쳐서 뺐다(2026-12-16).
// - 요일 띠: 이번 주 월~일, 오늘은 진하게, 기록(챌린지·운동·식단·금연, hasAnyRecord)이 있는 날은 점. 연속 주(REQ-GAME-001)는 제목 아래 칩으로 그대로.
import { useApp } from "../state/AppState";
import { fromKey, todayKey, weekKeys } from "../logic/dates";
import { hasAnyRecord } from "../logic/notiStreak";
import { WeekStreak } from "../screens/notiStreak";
import "./todaySoft.css";

const DOW = ["일", "월", "화", "수", "목", "금", "토"];

export function TodayHeader({ consent }: {
  /** 건강정보 동의. 안 했으면 연속 주·요일 띠 없이 제목만 */
  consent: boolean;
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
