import { challenges } from "../mocks/data";
import { useApp } from "../state/AppState";

const ico = { DIET: "🍴", ACTIVITY: "🏃", SMOKING: "🚭", OUTDOOR: "☀", REST: "☾" } as const;

// 맞춤 챌린지 고르기. 추천 순서는 기존 안전 기준·문진 기반이며 모델 값을 쓰지 않는다 (REQ-CHAL-001).
export default function ChallengePicker() {
  const { assessment, selectedChallenges, toggleChallenge } = useApp();
  const list = challenges.filter((c) => c.category !== "SMOKING" || assessment.smoking); // SMK-10은 흡연자만

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>맞춤 챌린지</h1>
        <span className="chip">{selectedChallenges.length}개 선택</span>
      </div>
      <p className="sub">원하면 모두 함께 할 수 있어요.</p>
      {list.map((c) => {
        const on = selectedChallenges.includes(c.code);
        return (
          <div key={c.code} className="card list-row">
            <div className="ico">{ico[c.category]}</div>
            <div>
              <div className="t">{c.title}</div>
              <div className="d">{c.goal}</div>
              {c.reason && <div className="d">{c.reason}</div>}
              {!c.suggested && <span className="chip sage" style={{ marginTop: 4, display: "inline-block" }}>함께 해 볼까요?</span>}
            </div>
            <button className={`check ${on ? "on" : ""}`} aria-label={`${c.title} 선택`} onClick={() => toggleChallenge(c.code)} />
          </div>
        );
      })}
    </>
  );
}
