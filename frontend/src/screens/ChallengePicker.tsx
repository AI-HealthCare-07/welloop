import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { recommend } from "../logic/challenges";
import { useApp } from "../state/AppState";

export const challengeIcon = { DIET: "🍱", ACTIVITY: "🏃", SMOKING: "🚭" } as const;

// 맞춤 챌린지 고르기 (설계서 v0.3 4.1). 안전 제외는 직접 고를 때도 똑같이 적용한다 (REQ-CHAL-002).
// 동시에 하는 챌린지 수는 제한하지 않는다 (v0.3, TBD-012 제안).
export default function ChallengePicker() {
  const nav = useNavigate();
  const { assessment, profile, selectedChallenges, toggleChallenge, setSelected, logs } = useApp();
  const list = recommend(assessment, profile, logs);

  // 잠긴 챌린지는 선택에서 뺀다 (운동 범위·혈압이 바뀐 경우)
  useEffect(() => {
    const ok = selectedChallenges.filter((c) => list.some((v) => v.code === c && !v.locked));
    if (ok.length !== selectedChallenges.length) setSelected(ok);
  }, [assessment]); // eslint-disable-line react-hooks/exhaustive-deps

  const allRecommended = list.filter((v) => v.recommended && !v.locked).map((v) => v.code);

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>맞춤 챌린지</h1>
        <span className="chip">{selectedChallenges.length}개 선택</span>
      </div>
      <p className="sub">원하면 모두 함께 할 수 있어요. 모든 챌린지는 1단계부터 시작해요.</p>
      {list.map((c) => {
        const on = selectedChallenges.includes(c.code);
        return (
          <div key={c.code} className={`card list-row ${c.locked ? "locked" : ""}`}>
            <div className="ico">{c.locked ? "🔒" : challengeIcon[c.category]}</div>
            <div style={{ minWidth: 0 }}>
              <div className="t">{c.title}</div>
              <div className="d">
                {c.levels ? `주 ${c.levels[0]}${c.unit}부터` : "매일 하루 한 번 기록"}
                {c.game && ` · ${c.game.name} (1분 한 판)`}
              </div>
              {c.locked ? (
                <div className="d" style={{ color: "var(--warn-ink)" }}>{c.locked}</div>
              ) : (
                c.reason && <div className="d">{c.reason}</div>
              )}
              {!c.locked && !c.preselect && c.recommended && <span className="chip sage" style={{ marginTop: 4, display: "inline-block" }}>함께 해 볼까요?</span>}
              {c.helpFirst && (
                <button className="link" style={{ padding: 0, marginTop: 4, color: "var(--accent)" }} onClick={() => nav("/challenges/smoking-help")}>금연 도움말 먼저 보기 ›</button>
              )}
            </div>
            <button
              className={`check ${on ? "on" : ""}`}
              aria-label={`${c.title} ${on ? "선택 해제" : "선택"}`}
              disabled={!!c.locked}
              onClick={() => toggleChallenge(c.code)}
            />
          </div>
        );
      })}
      <div className="choices">
        {allRecommended.some((c) => !selectedChallenges.includes(c)) && (
          <button className="ghost" onClick={() => setSelected([...new Set([...selectedChallenges, ...allRecommended])])}>추천 모두 함께 하기</button>
        )}
        <button className="primary" disabled={!selectedChallenges.length} onClick={() => nav("/challenges")}>이대로 시작할게요</button>
      </div>
    </>
  );
}
