import { MarbleBag } from "./Challenges";

// 커뮤니티(구슬 모으기). 가족 협동 항아리는 P2 미리보기다.
export default function Community() {
  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>구슬 모으기</h1>
        <span className="chip">P2 미리보기</span>
      </div>
      <p className="sub">구슬은 바꾸거나 쓰지 않아요. 다른 사람과 비교하지 않고 함께 모아요.</p>
      <MarbleBag title="내 구슬 주머니" note="나만 볼 수 있어요" />
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <h2>우리 가족 협동 항아리</h2>
          <span className="sub" style={{ margin: 0 }}>4명</span>
        </div>
        <div className="list-row">
          <div className="ico" style={{ width: 64, height: 64, fontSize: 30 }}>🏺</div>
          <div>
            <div className="big-num" style={{ fontSize: 28 }}>87<span className="sub"> %</span></div>
            <div className="d">이번 주 함께 모은 구슬로 채워요. 누가 몇 개 넣었는지는 보이지 않아요. <b>다 채우면 모두에게 기념 도시락 스티커</b></div>
          </div>
        </div>
        <div className="pills" style={{ marginTop: 10 }}>
          {["라임락 (나)", "보라", "달맞이", "수국"].map((n) => <span key={n} className="pill">{n}</span>)}
        </div>
      </div>
    </>
  );
}
