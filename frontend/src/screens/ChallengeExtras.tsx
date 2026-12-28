import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ChallengeIcon } from "./challengeHeader";
import { challenges, weeklyRates } from "../mocks/data";
import { todayKey, weekKeys } from "../logic/dates";
import { hasHistoryBefore, overallWeekRate } from "../logic/notiStreak";
import { useApp } from "../state/AppState";
import { useChallengeViews, useMarbles } from "../state/views";
import { BackBar, BoardTitle, boardName, useBoardProgress } from "./Challenges";
import { weeklyRatesFromDashboard } from "../api/engagement";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { EmergencyUnsentNotice } from "../components/syncStatusNotice";

// 생활통지표 (설계서 v0.3 5.8, 6.6). 내 기록만 보여주고 다른 사람과 비교하지 않는다 (REQ-GAME-003).
export function ReportCard() {
  const nav = useNavigate();
  const { selectedChallenges, logs, live, server, sv } = useApp();
  const views = useChallengeViews().filter((v) => selectedChallenges.includes(v.code));
  const m = useMarbles();
  const weeklyProgress = useBoardProgress(); // 교실 칠판과 같은 기준 (금연은 이번 주 출석일 ÷ 기록한 날)
  const levelOf = (code: string) => server.active?.items.find((i) => i.code === code && i.status !== "ENDED")?.week_level ?? 1;
  const req = useAsync();
  // 서버 모드: 주간 달성률 이력은 대시보드(challenge_achievement_trends)에서, 단계 조정 제안은 GET /challenges/weekly-transition
  const [dashFailed, setDashFailed] = useState(false);
  useEffect(() => { if (live && !server.dashboard) sv.loadDashboard().catch(() => setDashFailed(true) /* 없으면 빈칸 */); }, [live]); // eslint-disable-line react-hooks/exhaustive-deps
  const dashLoading = live && !server.dashboard && !dashFailed;
  // 목업 예시 달성률은 지난 기록이 있는 가짜 사용자에게만. 새 사용자로 시작하면 같은 주들을 기록 없음(빈칸)으로 둔다
  const rates = live ? weeklyRatesFromDashboard(server.dashboard) : hasHistoryBefore(logs, weekKeys(todayKey())[0]) ? weeklyRates(overallWeekRate(selectedChallenges, logs, weekKeys(todayKey()))) : weeklyRates(null).map((w) => ({ ...w, rate: null }));
  const recorded = rates.filter((w) => w.rate != null).length;
  const suggestions = (server.transition?.items ?? []).filter((i) => i.suggestion_type && i.suggestion_type !== "MAINTAIN");

  const teacher = views.length ? "이번 주도 자기 속도로 잘 이어 가고 있어요." : "하고 싶은 챌린지를 골라 보세요.";

  // 옛 생활통지표 양식 (칸 표 + 손글씨 + 도장). 내용은 프로토타입 그대로이고, 성적 등급(수우미양가)은 쓰지 않는다.
  return (
    <div className="rpage rc">
      <span className="titleback"><BackBar /><h1 className="dtitle">생활통지표</h1></span>
      <div className="tongji">
        <div className="tj-head">
          <span className="tj-title">생 활 통 지 표</span>
          {m.total > 0 && <span className="stamp">참 잘했어요</span>}
        </div>

        <div className="tj-sec">1. 챌린지 실천 상황</div>
        <table className="tj-grid">
          <thead>
            <tr>
              <th className="rowh">구분</th>
              {views.map((v) => <th key={v.code}>{boardName[v.code][0]}</th>)}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th className="rowh">이번 주</th>
              {views.map((v) => {
                const p = weeklyProgress(v.code);
                // 안전 조건으로 쉬는 챌린지는 미달성이 아니라 "쉬는 중" (REQ-CHAL-008). 기록 없는 칸은 0이 아니라 빈칸
                const cell = v.locked ? "쉬는 중" : p.rate == null ? "" : `${Math.round(p.rate * 100)}%`;
                return <td key={v.code} aria-label={cell || "기록 없음"}><span className="hand">{cell}</span></td>;
              })}
            </tr>
            <tr>
              <th className="rowh">단계</th>
              {views.map((v) => <td key={v.code}><span className="hand">{v.levels ? `${live ? levelOf(v.code) : 1}단계` : "-"}</span></td>)}
            </tr>
            <tr>
              <th className="rowh">특기<br />사항</th>
              <td className="note" colSpan={Math.max(views.length, 1)}><span className="hand">{teacher}</span></td>
            </tr>
          </tbody>
        </table>

        <div className="tj-sec">2. 구슬 모음 상황</div>
        <table className="tj-grid">
          <thead><tr><th>유리구슬</th><th>사이다 구슬</th><th>호박색 구슬</th><th>모두</th></tr></thead>
          <tbody><tr>
            <td><span className="hand">{m.glass}</span></td><td><span className="hand">{m.cider}</span></td>
            <td><span className="hand">{m.amber}</span></td><td><span className="hand">{m.total}</span></td>
          </tr></tbody>
        </table>

        <div className="tj-sec">3. 주별 확인</div>
        <table className="tj-grid">
          <thead><tr>{rates.map((w) => <th key={w.week}>{w.week}</th>)}</tr></thead>
          <tbody><tr>
            {rates.map((w) => (
              <td key={w.week} className="seal" aria-label={w.rate == null ? "기록 없음" : "기록함"}>
                {w.rate != null && <span className="tj-seal">확인</span>}
              </td>
            ))}
          </tr></tbody>
        </table>
        <p className="tj-foot">{dashLoading ? "불러오는 중…" : `지난 ${rates.length}주 중 ${recorded}주를 기록했어요. 기록하지 않은 주는 빈칸으로 남겨요.`}</p>
      </div>
      {!live ? null : suggestions.length === 0 ? (
        <p className="sub">이번 주 단계 조정 제안은 없어요. 새 단계는 제안을 받아들이면 다음 주 월요일부터 적용돼요.</p>
      ) : (
        <div className="card">
          <h2>단계 조정 제안</h2>
          {suggestions.map((s) => (
            <div key={s.user_challenge_id} className="diet-row">
              <div style={{ minWidth: 0 }}><div className="t">{s.title}</div><div className="d">{s.message}</div></div>
              <div className="seg mini">
                <button disabled={req.busy} onClick={() => req.run(() => sv.decideTransition(s.user_challenge_id, true))}>좋아요</button>
                <button disabled={req.busy} onClick={() => req.run(() => sv.decideTransition(s.user_challenge_id, false))}>그대로</button>
              </div>
            </div>
          ))}
          <ApiNotice error={req.error} />
        </div>
      )}
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
    </div>
  );
}

// 챌린지 안내서: 근거와 방법. 화면의 추천 이유에는 출처를 쓰지 않고 여기에 둔다 (설계서 1.2).
// 카드의 ⓘ "근거 보기"로 오면 해당 챌린지로 스크롤하고 잠깐 강조한다 (REQ-CHAL-010).
export function ChallengeGuide() {
  const nav = useNavigate();
  const focus = (useLocation().state as { focus?: string } | null)?.focus ?? null;
  const [hi, setHi] = useState<string | null>(focus);
  useEffect(() => {
    if (!focus) return;
    document.getElementById(`guide-${focus}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    const t = setTimeout(() => setHi(null), 2500);
    return () => clearTimeout(t);
  }, [focus]);
  return (
    <div className="rpage readable guide">
      <span className="titleback"><BackBar /><h1 className="dtitle">챌린지 안내서</h1></span>
      <p className="sub">챌린지는 생활습관 실천을 돕는 도구예요. 질병을 예방하거나 치료한다는 뜻은 아니에요.</p>
      {challenges.map((c) => (
        <div key={c.code} id={`guide-${c.code}`} className="card" style={{ scrollMarginTop: 12, ...(hi === c.code ? { outline: "2px solid var(--accent)" } : {}) }}>
          <div className="list-row" style={{ marginBottom: 8 }}>
            <div className="ico"><ChallengeIcon code={c.code} /></div>
            <div><div className="t"><BoardTitle code={c.code} /></div><div className="d">{c.levels ? `주 ${c.levels.join(" → ")}${c.unit} (1→3단계)` : "단계 없음 · 매일"}</div></div>
          </div>
          <p style={{ fontSize: "var(--fs-xs)", margin: "0 0 6px", lineHeight: 1.6 }}>{c.how}</p>
          {/* 게임·근거는 본문과 구분해 작은 상자에 이름표를 붙여 둔다 */}
          <div className="gmeta">
            {c.game && (
              <div className="gmrow"><span className="gmtag">게임</span><span>{c.game.name} · {c.game.posture === "SEATED" ? "앉아서 (휴대폰은 손에 쥐고, 횟수는 소리로)" : c.game.posture === "CHAIR" ? "의자 (휴대폰은 주머니에, 횟수는 소리로)" : "서서 (휴대폰은 주머니에, 의자 잡기 허용)"} · 1분 한 판은 따라 하기 쉽게 정한 서비스 기준이에요</span></div>
            )}
            <div className="gmrow"><span className="gmtag">근거</span><span>{c.evidence}</span></div>
          </div>
        </div>
      ))}
      {/* 식단 기록의 "오늘의 영양소" ⓘ 근거 보기가 여기로 온다 (dietRecord.tsx, 설계서 5.1) */}
      <div id="guide-nutrition" className="card" style={{ scrollMarginTop: 12, ...(hi === "nutrition" ? { outline: "2px solid var(--accent)" } : {}) }}>
        <h2>식단 영양 안내</h2>
        <p style={{ fontSize: "var(--fs-xs)", margin: 0, lineHeight: 1.6 }}>
          남긴 음식마다 1인분을 먹었다고 보고 어림한 값이에요. 정확한 섭취량이나 영양 상태 진단이 아니에요.
          가입 정보의 성별·나이에 맞는 「2025 한국인 영양소 섭취기준」과 비교하고, 칼로리·점수는 보여 드리지 않아요.
          단백질·칼슘은 평균필요량보다 적을 때 “부족해 보여요”라고 알려 드려요. 식이섬유는 평균필요량이 정해져 있지 않아 기준의 몇 %인지만 알려 드려요.
          이렇게 나누는 방식은 식습관을 돌아보도록 웰루프가 정한 안내 기준이고, 공식 영양 판정 기준이 아니에요.
          기록하지 않은 끼니나 영양 정보를 찾지 못한 음식이 있는 날은 부족한지, 기준 안인지 판단하지 않아요. 일부 영양소 값만 없으면 그 영양소만 판단하지 않아요.
        </p>
        <div className="gmeta">
          <div className="gmrow"><span className="gmtag">근거</span><span>G19 보건복지부·한국영양학회, 2025 한국인 영양소 섭취기준 · G20·G20-1 식품의약품안전처(음식·가공식품), G20-3 농촌진흥청·국립수산과학원(원재료성식품), 전국통합식품영양성분정보 표준데이터 · G20-4 식품의약품안전처, 노인 영양지수 교육자료(과일·견과류·채소의 1회 분량)</span></div>
        </div>
      </div>
      <div className="card">
        <h2>출처</h2>
        <p className="sub" style={{ margin: 0, lineHeight: 1.7 }}>
          G1 한국지질·동맥경화학회, 이상지질혈증 진료지침 제5판(2022) · G2 보건복지부·한국영양학회, 한국인 영양소 섭취기준(2020) · G19 같은 기관, 2025 한국인 영양소 섭취기준 ·
          G5~G7 신체활동 지침 · 자세한 목록은 챌린지 설계서 11장
        </p>
      </div>
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
    </div>
  );
}

// 응급 안내. 재측정하거나 기다리라고 하지 않는다 (설계서 4.3, SR-035).
// 운동 중·혈압 기록 중 어느 쪽에서 와도 맞는 문구를 쓴다. 들어오면 몸을 움직이는 챌린지·독려를 멈춘다(재개는 의료진 확인 표시 후).
export function Emergency() {
  const nav = useNavigate();
  const { logs, setLogs, live } = useApp();
  // 서버 모드에서는 화면을 열기만 해서는 제한하지 않는다. 증상을 고른 곳(운동·혈압)이 sv.reportEmergency로 건다
  useEffect(() => {
    if (!live && logs.bpHold?.reason !== "EMERGENCY") setLogs((l) => ({ ...l, bpHold: { reason: "EMERGENCY", since: todayKey() } }));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <>
      <div className="emergency">
        <div style={{ fontSize: "calc(42px * var(--ui-scale))", fontWeight: 800 }}>119</div>
        <h1 style={{ color: "inherit" }}>응급상황이 의심돼요. 지금 바로 119에 전화하세요</h1>
        <p style={{ margin: "0 0 14px" }}>하던 운동이나 일을 멈추고, 앉거나 누워 편한 자세로 쉬면서 도움을 요청하세요. 혈압을 다시 재거나 기다리지 않아도 돼요.</p>
        <a className="primary call" href="tel:119">119 전화하기</a>
        <p style={{ fontSize: "var(--fs-xs)", marginTop: 8, opacity: .85 }}>전화 버튼이 동작하지 않으면 휴대폰에서 직접 119를 눌러 주세요.</p>
      </div>
      <div className="card">
        <h2>이런 증상은 바로 119</h2>
        <ul className="plain">
          <li>가슴 가운데가 몇 분 넘게 조이거나 아픔</li>
          <li>숨이 차거나 식은땀, 메스꺼움, 어지러움</li>
          <li>한쪽 얼굴·팔·다리에 힘이 빠지거나 말이 어눌함</li>
          <li>갑자기 앞이 잘 안 보이거나 심한 두통</li>
        </ul>
        <p className="sub" style={{ margin: 0 }}>출처: 질병관리청 심뇌혈관질환 조기증상, 미국심장협회·뇌졸중협회 경고 증상</p>
      </div>
      <div className="notice">
        <span>⏸</span>
        <span>몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요. 의료진이 활동을 다시 해도 된다고 안내하면 기록 탭이나 챌린지 고르기에서 다시 시작할 수 있어요.</span>
      </div>
      <EmergencyUnsentNotice />
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/today")}>홈으로 돌아가기</button>
    </>
  );
}
