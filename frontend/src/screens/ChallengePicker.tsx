import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { type ChallengeView, type Code } from "../logic/challenges";
import { shortLabel, todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import { useBpHold, useChallengeViews } from "../state/views";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { HoldFlow } from "../components/viz3";
import { BackBar, BoardTitle, boardName, ChallengeIcon } from "./challengeHeader";


/** 안내서의 해당 챌린지 근거로 바로 이동 (REQ-CHAL-010). 양은 도시락은 근거를 보여 주지 않아 링크도 없다. MemoryRouter에서도 되도록 hash 대신 navigate state를 쓴다. */
export function EvidenceLink({ code }: { code: Code }) {
  const nav = useNavigate();
  if (code === "DIT-10") return null;
  return (
    <button
      className="link"
      style={{ padding: 0, color: "var(--accent)" }}
      aria-label="근거 보기"
      onClick={(e) => { e.stopPropagation(); nav("/challenges/guide", { state: { focus: code } }); }}
    >ⓘ 근거 보기</button>
  );
}

/** 선택했지만 지금 잠긴 챌린지 안내 (REQ-CHAL-008). 조용히 빼지 않고 쉬는 이유를 보여 준다. */
export function pausedText(v: ChallengeView): string {
  return v.lockKind === "BP"
    ? "지금은 쉬어요 · 미달성으로 치지 않아요"
    : "운동 범위가 바뀌어 멈췄어요 · 미달성으로 치지 않아요";
}

/**
 * 혈압 안전 제한 안내 (REQ-CHAL-002, SR-035). 다음 날이 되어도 저절로 풀리지 않는다.
 * 비응급 제한은 다시 잰 혈압으로만 풀고, "의료진에게 재개 확인했어요"는 응급 제한에만 둔다 (#179, ERD CLINICIAN_CONFIRMED).
 * 확인 버튼은 의료진 판단이나 면책 근거가 아니다.
 */
export function BpHoldCard() {
  const nav = useNavigate();
  const onBpEntry = useLocation().pathname === "/records/bp"; // 혈압 기록 화면에서는 바로 아래 칸에 넣으면 된다
  const { setLogs, live, sv } = useApp();
  const req = useAsync();
  const [asking, setAsking] = useState(false);
  const hold = useBpHold(); // 서버 모드: GET /safety/hold
  if (!hold) return null;
  const why = {
    HIGH: "매우 높은 혈압을 기록해서",
    LOW: "낮은 혈압을 기록해서",
    EMERGENCY: "응급 의심 증상을 알려 주셔서",
    CHECKUP: "검진 혈압이 기준 밖이라",
  }[hold.reason];
  const since = hold.since ? ` (${shortLabel(hold.since)}부터)` : "";
  const resume = () => {
    if (live) { req.run(async () => { await sv.resumeHold(); setAsking(false); }); return; } // POST /safety/hold/resume-confirm
    setLogs((l) => ({ ...l, bpHold: null, bpResumeConfirmedOn: todayKey() })); setAsking(false);
  };

  return (
    <div className="card">
      <div className="notice warn">
        <span>⏸</span>
        <span>{why} 몸을 움직이는 챌린지와 실천 독려를 쉬고 있어요{since}. 다음 날이 되어도 저절로 풀리지 않아요.</span>
      </div>
      <HoldFlow emergency={hold.reason === "EMERGENCY"} />
      <p className="sub" style={{ margin: "0 0 8px" }}>
        {hold.reason === "EMERGENCY"
          ? "의료진이 활동을 다시 해도 된다고 안내했다면 아래 버튼을 눌러 주세요. 증상이 이어지면 119나 진료가 먼저예요."
          : "1~2분 쉬고 다시 재서 '다시 잰 값'으로 기록하면 다시 확인해요. 매우 높거나 낮지 않으면 다시 할 수 있어요. 다시 재도 같으면 오늘 의료진 상담이나 진료를 받아 보세요."}
      </p>
      {hold.reason !== "EMERGENCY" ? (
        !onBpEntry && <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/records/bp?remeasure=1")}>혈압 다시 재서 기록하기</button>
      ) : asking ? (
        <>
          <p style={{ margin: "0 0 6px", fontWeight: 700, fontSize: "var(--fs-xs)" }}>의료진에게 활동을 다시 해도 된다는 안내를 받으셨나요?</p>
          <div className="grid2">
            <button className="primary" onClick={resume}>네, 안내받았어요</button>
            <button className="ghost" onClick={() => setAsking(false)}>아직이에요</button>
          </div>
        </>
      ) : (
        <button className="ghost" style={{ width: "100%" }} onClick={() => setAsking(true)}>의료진에게 재개 확인했어요</button>
      )}
      <ApiNotice error={req.error} />
      {hold.reason === "EMERGENCY" && <p className="sub" style={{ margin: "8px 0 0" }}>이 버튼은 사용자가 확인했다는 표시일 뿐, 의료진의 판단을 대신하거나 책임을 면제하는 확인이 아니에요.</p>}
    </div>
  );
}

// 맞춤 챌린지 고르기 (설계서 v0.3 4.1). 안전 제외는 직접 고를 때도 똑같이 적용한다 (REQ-CHAL-002).
// 동시에 하는 챌린지 수는 제한하지 않는다 (v0.3, TBD-012 제안).
export default function ChallengePicker() {
  const nav = useNavigate();
  const { selectedChallenges, toggleChallenge, setSelected, challengeNoticeSeen, markChallengeNotice, live, sv, server } = useApp();
  const list = useChallengeViews(); // 서버 모드: GET /challenges/recommendations (잠금 사유·근거 포함)
  const req = useAsync();
  // 서버 모드: 고른 대로 배정(POST /challenges/active)·뺀 것은 중단(PATCH STOP). SMK-10은 금연 출석부 시작 화면에서 배정한다.
  const start = () => {
    markChallengeNotice();
    if (!live) { nav("/challenges"); return; }
    req.run(async () => { await sv.commitChallenges(selectedChallenges); nav("/challenges"); });
  };

  // 잠긴 챌린지는 조용히 빼지 않는다. 선택은 남겨 두고 "지금은 쉬어요"로 안내한다 (REQ-CHAL-008).
  // 잠긴 동안은 달성률·독려에서 빠지고, 제한이 풀리면 다시 이어 간다.
  const active = selectedChallenges.filter((c) => list.some((v) => v.code === c && !v.locked));
  const allRecommended = list.filter((v) => v.recommended && !v.locked).map((v) => v.code);
  // 모두 선택: 지금 고를 수 있는(잠기지 않은) 챌린지 전부. 해제해도 잠긴 채 골라 둔 챌린지는 남긴다 (REQ-CHAL-008)
  const selectable = list.filter((v) => !v.locked).map((v) => v.code);
  const allOn = selectable.length > 0 && selectable.every((c) => selectedChallenges.includes(c));
  const toggleAll = () => setSelected(allOn
    ? selectedChallenges.filter((c) => !selectable.includes(c))
    : [...new Set([...selectedChallenges, ...selectable])]);

  // 고를 챌린지를 못 받았으면 빈 목록 대신 이유를 알린다: 초기 평가를 아직 안 했거나, 불러오지 못했거나
  if (live && !list.length) {
    return (
      <div className="rpage readable">
        <div className="dhead"><span className="titleback"><BackBar /><h1 className="dtitle">맞춤 챌린지</h1></span></div>
        {server.booting ? <p className="sub" style={{ margin: 0 }}>불러오는 중…</p> : (
          <div className="card">
            <div className="notice"><span>ⓘ</span><span>{server.needsAssessment
              ? "초기 평가를 마치면 나에게 맞는 챌린지를 고를 수 있어요."
              : "챌린지 목록을 불러오지 못했어요. 잠시 뒤 다시 불러와 주세요."}</span></div>
            {server.needsAssessment
              ? <button className="primary" style={{ width: "100%" }} onClick={() => nav("/signup")}>초기 평가 하기</button>
              : <button className="ghost" style={{ width: "100%" }} disabled={req.busy} onClick={() => req.run(() => sv.reload())}>다시 불러오기</button>}
            <ApiNotice error={req.error} />
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="rpage readable">
      <div className="dhead">
        <span className="titleback"><BackBar /><h1 className="dtitle">맞춤 챌린지</h1></span>
        <span className="chip">{active.length}개 선택</span>
      </div>
      {/* 챌린지 첫 시작 안내 (REQ-CHAL-009, 비의료 건강관리서비스 가이드라인 "반드시 안내") */}
      {!challengeNoticeSeen && (
        <div className="card">
          <div className="notice">
            <span>ⓘ</span>
            <span><b>WELLOOP은 치료가 아닌 생활습관 관리를 돕는 서비스예요.</b> 질환이 있으시면 의사와 상담 후 이용해 주세요.</span>
          </div>
          <button className="primary" style={{ width: "100%" }} onClick={markChallengeNotice}>확인했어요</button>
        </div>
      )}
      <BpHoldCard />
      <p className="sub" style={{ margin: 0 }}>원하면 모두 함께 할 수 있어요. 모든 챌린지는 1단계부터 시작해요.</p>
      <label className="selall">
        <input type="checkbox" checked={allOn} disabled={!selectable.length} onChange={toggleAll} />
        모두 선택
      </label>
      {list.map((c) => {
        const on = selectedChallenges.includes(c.code);
        return (
          <div key={c.code} className={`card list-row ${c.locked ? "locked" : ""}`}>
            <div className="ico">{c.locked ? "🔒" : <ChallengeIcon code={c.code} />}</div>
            <div style={{ minWidth: 0, flex: 1 }}>
              <div className="t"><BoardTitle code={c.code} /></div>
              {/* 설명은 • 한 줄씩 (2026-12-21): 처음 목표 → 하는 방법 → 권하는 이유(또는 잠긴 이유). 게임 이름은 제목에 있어 빼요 */}
              <ul className="pick-lines">
                <li>{c.levels ? `처음엔 일주일에 ${c.levels[0]}${c.unit}만 해도 돼요` : "매일 하루 한 번 기록해요"}</li>
                {c.game && <li>1분이 한 판, 하고 싶은 만큼 해요</li>}
                {c.locked ? <li className="warn">{c.locked}</li> : c.reason && <li>{c.reason}</li>}
                {c.locked && on && <li className="warn strong">고른 챌린지예요. {pausedText(c)}</li>}
              </ul>
              <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 4, flexWrap: "wrap" }}>
                {!c.locked && !c.preselect && c.recommended && <span className="chip sage">함께 해 볼까요?</span>}
                <EvidenceLink code={c.code} />
              </div>
            </div>
            <button
              className={`check ${on ? "on" : ""}`}
              aria-label={`${boardName[c.code].join(" ")} ${on ? "선택 해제" : "선택"}`}
              disabled={!!c.locked && !on}
              onClick={() => toggleChallenge(c.code)}
            />
          </div>
        );
      })}
      <div className="choices">
        {allRecommended.some((c) => !selectedChallenges.includes(c)) && (
          <button className="ghost" onClick={() => setSelected([...new Set([...selectedChallenges, ...allRecommended])])}>추천 모두 함께 하기</button>
        )}
        <button className="primary" disabled={!active.length || req.busy} onClick={start}>이대로 시작할게요</button>
      </div>
      <ApiNotice error={req.error} />
    </div>
  );
}
