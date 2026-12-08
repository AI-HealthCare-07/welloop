import { useNavigate } from "react-router-dom";
import { challengeIcon } from "./ChallengePicker";
import { challenges, weeklyRates } from "../mocks/data";
import { marbleCounts, recommend, weeklyProgress } from "../logic/challenges";
import { useApp } from "../state/AppState";

// 생활통지표 (설계서 v0.3 5.8, 6.6). 내 기록만 보여주고 다른 사람과 비교하지 않는다 (REQ-GAME-003).
export function ReportCard() {
  const nav = useNavigate();
  const { assessment, profile, selectedChallenges, logs } = useApp();
  const views = recommend(assessment, profile, logs).filter((v) => selectedChallenges.includes(v.code) && !v.locked);
  const m = marbleCounts(logs);
  const recorded = weeklyRates.filter((w) => w.rate != null).length;

  return (
    <>
      <div className="paper">
        <div className="paper-head">
          <span>생 활 통 지 표</span>
          {m.total > 0 && <span className="stamp">참 잘했어요</span>}
        </div>
        <table className="ledger">
          <thead><tr><th>챌린지</th><th>이번 주</th><th>단계</th></tr></thead>
          <tbody>
            {views.map((v) => {
              const p = weeklyProgress(v.code, logs);
              return (
                <tr key={v.code}>
                  <td>{challengeIcon[v.category]} {v.title}</td>
                  <td>{p.rate == null ? (v.code === "SMK-10" ? p.label : "기록 없음") : `${Math.round(p.rate * 100)}%`}</td>
                  <td>{v.levels ? "1단계" : "-"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p className="paper-line">지난 5주 중 {recorded}주를 기록했어요. 기록하지 않은 주는 0점이 아니라 빈칸으로 남겨요.</p>
        <p className="paper-line">지금까지 모은 구슬 <b>{m.total}개</b> (유리 {m.glass} · 사이다 {m.cider} · 호박색 {m.amber})</p>
        <p className="paper-line">담임 한마디: {views.length ? "이번 주도 자기 속도로 잘 이어 가고 있어요." : "하고 싶은 챌린지를 골라 보세요."}</p>
      </div>
      <p className="sub">단계 조정(3단계 100% 4주 → 유지 모드 등)은 주간 판정 로직이 연결되면 여기에 보여요.</p>
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
    </>
  );
}

// 챌린지 안내서: 근거와 방법. 화면의 추천 이유에는 출처를 쓰지 않고 여기에 둔다 (설계서 1.2).
export function ChallengeGuide() {
  const nav = useNavigate();
  return (
    <>
      <h1>챌린지 안내서</h1>
      <p className="sub">챌린지는 생활습관 실천을 돕는 도구예요. 질병을 예방하거나 치료한다는 뜻은 아니에요.</p>
      {challenges.map((c) => (
        <div key={c.code} className="card">
          <div className="list-row" style={{ marginBottom: 8 }}>
            <div className="ico">{challengeIcon[c.category]}</div>
            <div><div className="t">{c.title}</div><div className="d">{c.levels ? `주 ${c.levels.join(" → ")}${c.unit} (1→3단계)` : "단계 없음 · 매일"}</div></div>
          </div>
          <p style={{ fontSize: 13, margin: "0 0 6px", lineHeight: 1.6 }}>{c.how}</p>
          {c.game && <p className="sub" style={{ margin: "0 0 6px" }}>게임: {c.game.name} · {c.game.posture === "SEATED" ? "앉아서" : "서서 (의자 잡기 허용)"} · 1분 한 판은 따라 하기 쉽게 정한 서비스 기준이에요</p>}
          <p className="sub" style={{ margin: 0 }}>근거: {c.evidence}</p>
        </div>
      ))}
      <div className="card">
        <h2>출처</h2>
        <p className="sub" style={{ margin: 0, lineHeight: 1.7 }}>
          G1 한국지질·동맥경화학회, 이상지질혈증 진료지침 제5판(2022) · G2 보건복지부·한국영양학회, 한국인 영양소 섭취기준(2020) ·
          G5~G7 신체활동 지침 · 자세한 목록은 챌린지 설계서 11장
        </p>
      </div>
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
    </>
  );
}

// 응급 안내. 재측정하거나 기다리라고 하지 않는다 (설계서 4.3).
export function Emergency() {
  const nav = useNavigate();
  return (
    <>
      <div className="emergency">
        <div style={{ fontSize: 42, fontWeight: 800 }}>119</div>
        <h1 style={{ color: "inherit" }}>지금 바로 119에 전화하세요</h1>
        <p style={{ margin: "0 0 14px" }}>운동을 멈추고 편한 자세로 쉬면서 도움을 요청하세요.</p>
        <a className="primary call" href="tel:119">119 전화하기</a>
        <p style={{ fontSize: 12, marginTop: 8, opacity: .85 }}>전화 버튼이 동작하지 않으면 휴대폰에서 직접 119를 눌러 주세요.</p>
      </div>
      <div className="card">
        <h2>이런 증상은 바로 119</h2>
        <ul className="plain">
          <li>가슴 가운데가 몇 분 넘게 조이거나 아픔</li>
          <li>숨이 차거나 식은땀, 메스꺼움, 어지러움</li>
          <li>한쪽 얼굴·팔·다리에 힘이 빠지거나 말이 어눌함</li>
          <li>갑자기 앞이 잘 안 보이거나 심한 두통</li>
        </ul>
        <p className="sub" style={{ margin: 0 }}>출처: 질병관리청 심뇌혈관질환 조기증상, 미국심장협회·뇌졸중협회 경고 증상 (설계서 G14~G16)</p>
      </div>
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/today")}>홈으로 돌아가기</button>
    </>
  );
}
