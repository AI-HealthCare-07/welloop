import { useNavigate } from "react-router-dom";
import { marbles } from "../mocks/data";

function today() {
  const d = new Date();
  const w = "일월화수목금토"[d.getDay()];
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${w})`;
}

// "우리 반 교실" 챌린지 홈. 구슬은 다른 사람과 비교하지 않는다.
export default function Challenges() {
  const nav = useNavigate();
  return (
    <>
      <div className="board">
        <h1>우리 반 교실</h1>
        <p style={{ fontSize: 13, opacity: 0.85 }}>오늘 할 일을 칠판에 적어 뒀어요.</p>
        <p style={{ fontWeight: 700 }}>· 오늘의 할 일 · {today()}</p>
        <p style={{ fontSize: 12, opacity: 0.7 }}>아직 고른 챌린지가 없어요.</p>
      </div>
      <MarbleBag />
      <div className="choices">
        <button className="ghost" onClick={() => nav("/community")}>구슬 모으기 (커뮤니티) →</button>
        <button className="ghost">생활통지표 보기 →</button>
        <button className="ghost" onClick={() => nav("/challenges/pick")}>챌린지 고르기·바꾸기 →</button>
        <button className="ghost">챌린지 안내서 (근거·설명) →</button>
      </div>
    </>
  );
}

export function MarbleBag({ title = "구슬 주머니", note = "모으기만 해요" }: { title?: string; note?: string }) {
  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <h2>{title}</h2>
        <span className="sub" style={{ margin: 0 }}>{note}</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, textAlign: "center" }}>
        {marbles.map((m) => (
          <div key={m.kind}>
            <div style={{ background: "var(--board)", border: "4px solid var(--board-frame)", borderRadius: 6, height: 64, display: "grid", placeItems: "center" }}>
              <span style={{ width: 28, height: 28, borderRadius: "50%", background: m.color, display: "block" }} />
            </div>
            <div style={{ fontSize: 18, fontFamily: "Georgia, serif" }}>{m.count}</div>
            <div style={{ fontSize: 11, fontWeight: 600 }}>{m.kind}</div>
            <div style={{ fontSize: 10, color: "var(--muted)" }}>{m.desc}</div>
          </div>
        ))}
      </div>
      <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>구슬은 바꾸거나 쓰지 않고, 다른 사람과 비교하지 않아요.</p>
    </div>
  );
}
