import { useNavigate } from "react-router-dom";
import { useApp } from "../state/AppState";
import { EmergencyInfoCard } from "../components/emergencyCard";
import { RecordManager } from "./recordManager";

// 제한 계정 (REQ-AUTH-004): 생년월일 정정으로 만 19세 미만이 확인되면 개인 기능(오늘 결과·챌린지·게임·기록 입력·내 건강·리포트)을 멈춘다.
// 정보주체 권리(SR-037)는 계속 보장한다: 본인 기록 열람·삭제, 동의 철회, 회원 탈퇴, 로그아웃.
// 서버는 개인 기능에 403 USER_RESTRICTED를 주고, 화면은 users/me status === "RESTRICTED"로 이 안내를 띄운다.

/** 개인 기능 화면 대신 보여 주는 안내 카드 */
export function RestrictedNotice({ name }: { name?: string }) {
  const nav = useNavigate();
  const { server } = useApp();
  return (
    <>
      <h1>{name ?? "이용 제한"}</h1>
      <div className="notice warn" role="alert">
        <span>!</span>
        <span>
          <b>만 19세 미만으로 확인되어 개인 기능을 쓸 수 없어요.</b> WELLOOP은 만 19세 이상만 이용할 수 있어요.
          건강정보는 더 받지 않고, AI 판정·예측도 하지 않아요.
          {server.restrictedMsg && <><br />{server.restrictedMsg}</>}
        </span>
      </div>
      <div className="card">
        <h2>계속 할 수 있는 것</h2>
        <ul className="plain" style={{ margin: "0 0 10px" }}>
          <li>내 기록 보기·고치기·지우기 (기록 탭)</li>
          <li>건강정보 동의 철회 (설정 › 동의 관리)</li>
          <li>회원 탈퇴 (설정 › 회원 탈퇴)</li>
          <li>로그아웃</li>
        </ul>
        <div className="grid2">
          <button className="ghost" onClick={() => nav("/records")}>내 기록 보기</button>
          <button className="primary" onClick={() => nav("/settings")}>설정으로 가기</button>
        </div>
        <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>생년월일을 잘못 넣었다면 설정 › 회원정보 수정에서 고칠 수 있어요.</p>
      </div>
      <EmergencyInfoCard />
    </>
  );
}

/** 라우트 가드: 제한 계정이면 개인 기능 화면 대신 안내를 보여 준다 */
export function RequireActive({ children, name }: { children: React.ReactNode; name?: string }) {
  const { restricted } = useApp();
  return restricted ? <RestrictedNotice name={name} /> : <>{children}</>;
}

/** 제한 계정의 기록 탭: 새 입력 폼 없이 본인 기록 열람·정정·삭제만 (SR-037). 목록·정정·삭제는 일반 계정과 같은 RecordManager */
export function RestrictedRecords() {
  return (
    <>
      <h1>기록</h1>
      <div className="notice warn">
        <span>!</span>
        <span>만 19세 미만으로 확인되어 새 기록은 넣을 수 없어요. 이미 남긴 내 기록은 보고, 고치고, 지울 수 있어요.</span>
      </div>
      <RecordManager kinds={["BP", "BODY", "CHECKUP"]} canAddNew={false} />
      <p className="sub">지운 기록은 되돌릴 수 없어요. 건강정보 전체를 지우려면 설정 › 동의 관리에서 철회하거나 회원 탈퇴를 해 주세요.</p>
    </>
  );
}
