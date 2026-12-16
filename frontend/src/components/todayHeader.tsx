// 오늘 화면 머리 (2026-12-11 참고 시안 기법 적용, before·after 목업 승인).
// - 제목은 한 줄(2026-12-16 오늘 화면 정리, 두 톤 둘째 줄 삭제).
// - 검사 시점("언제 검사한 값인지", #142 리뷰)은 검사 결과 카드 검사일 줄이 보여 준다(2026-12-16 중복 정리).
// - 요일 띠: 이번 주 월~일, 오늘은 진하게, 기록(챌린지·운동·식단·금연, hasAnyRecord)이 있는 날은 점. 연속 주(REQ-GAME-001)는 알약 옆 칩으로 그대로.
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
      {/* 2026-12-16: 교실 게시판 시간표 모양 (반 번호 스티커 자리 = 연속 주, 가운데 제목, 담임 이름표 자리 = 날짜).
          검사 기준 알약은 검사 결과 카드 검사일과 겹쳐 뺐다. 뉴트로 스타일은 todaySoft.css .retro */}
      <div className="th-head">
        {consent && <span className="th-streak"><WeekStreak compact /></span>}
        <h1 className="th-title">오늘의 건강</h1>
        <p className="th-date">{t.getMonth() + 1}월 {t.getDate()}일 {DOW[t.getDay()]}요일</p>
      </div>
      {consent && (
        <>
          <ol className="th-week" aria-label="이번 주 기록">
            {week.map((d) => {
              const day = fromKey(d);
              const done = d <= today && hasAnyRecord(logs, d);
              const label = `${day.getMonth() + 1}월 ${day.getDate()}일 ${DOW[day.getDay()]}요일${d === today ? ", 오늘" : ""}${done ? ", 기록 있음" : ""}`;
              return (
                <li key={d} className={`${d === today ? "on" : ""}${done ? " done" : ""} dow${day.getDay()}`} aria-label={label}>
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
