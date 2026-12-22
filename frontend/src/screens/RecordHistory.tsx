import { useNavigate } from "react-router-dom";
import { RecordManager } from "./recordManager";
import { BackBar } from "./challengeHeader";

// 일반 계정의 지난 건강기록 보기·고치기·지우기 (REQ-LOG-005, REQ-LOG-002, SR-037).
// 가정혈압·허리둘레·체중 기록을 기간 제한 없이 고치고 지운다. 새 측정·재측정은 기록 탭의 입력 카드로 넣는다.
// 검진 결과는 검진 결과 넣기 화면에서 고치고 지운다 (같은 검사일로 다시 넣으면 고쳐진다).
export default function RecordHistory() {
  const nav = useNavigate();
  return (
    <>
      {/* 다른 하위 화면처럼 '← 제목' 한 줄 (2026-12-22 UX 점검) */}
      <div className="titleback"><BackBar to="/records" label="기록으로 돌아가기" /><h1>기록 내역</h1></div>
      <div className="notice">
        <span>ⓘ</span>
        <span>잘못 넣은 기록은 날짜와 관계없이 고치거나 지울 수 있어요. 고치거나 지운 기록은 되돌릴 수 없고, 고치기 전 값은 남지 않아요.</span>
      </div>
      <RecordManager kinds={["BP", "BODY"]} canAddNew />
      <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/checkup")}>🩺 검진 결과 고치기·지우기</button>
    </>
  );
}
