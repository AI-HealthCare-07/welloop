import { useState } from "react";
import { useLocation } from "react-router-dom";
import { useApp } from "../state/AppState";

// 서버 상태를 확인하지 못했을 때의 공통 안내 (SR-035, SR-036). MainLayout이 모든 화면 위에 보여 주므로
// 동의가 필요한 화면 가드(RequireHealthConsent)나 제한 계정 화면에 가려지지 않는다.
// - 동의 조회 실패는 철회가 아니고, 안전 제한 조회 실패는 제한 없음이 아니다 (logic/hydrateSafety.ts).
export function SyncStatusNotice() {
  const { pathname } = useLocation();
  // 119 안내 화면에서는 전화 버튼보다 앞서지 않게 화면 안쪽에 따로 보여 준다 (ChallengeExtras.tsx Emergency)
  return <>{pathname !== "/emergency" && <EmergencyUnsentNotice />}<CheckStatusNotice /></>;
}

/** 응급 제한을 서버에 보내지 못했을 때 (SR-035, #286 시윤 리뷰). 이 기기에서는 계속 잠겨 있다 */
export function EmergencyUnsentNotice() {
  const { live, server, sv } = useApp();
  const [busy, setBusy] = useState(false);
  if (!live || !server.emergencyUnsent) return null;
  const retry = async () => { setBusy(true); try { await sv.retryEmergency(); } finally { setBusy(false); } };
  return (
    <div className="notice warn" role="alert" style={{ marginBottom: 12 }}>
      <span>!</span>
      <span>
        <b>운동을 쉬어야 한다는 기록을 아직 서버에 저장하지 못했어요.</b> 이 기기에서는 운동 챌린지를 계속 쉬어요. 연결되면 자동으로 다시 보내요.
        <button className="ghost" style={{ width: "100%", marginTop: 8 }} disabled={busy} onClick={retry}>{busy ? "보내는 중…" : "다시 보내기"}</button>
      </span>
    </div>
  );
}

function CheckStatusNotice() {
  const { live, server, sv } = useApp();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!live || server.booting) return null;
  const { consentStatus: c, holdStatus: h } = server;
  if (c === "ok" && h === "ok") return null;
  const retry = async () => {
    if (busy) return;
    setBusy(true);
    try { await sv.reload(); setFailed(false); } catch { setFailed(true); } finally { setBusy(false); }
  };
  return (
    <div className="notice warn" role="alert" style={{ marginBottom: 12 }}>
      <span>!</span>
      <span>
        {c === "stale" && <>건강정보 동의 상태를 새로 확인하지 못해 마지막으로 확인한 상태를 보여 주고 있어요. 저장·조회할 수 있는지는 서버가 다시 확인해요.<br /></>}
        {c === "unknown" && <>건강정보 동의 상태를 확인하지 못했어요. 동의가 필요하다는 안내가 보여도 동의가 철회된 것은 아닐 수 있어요.<br /></>}
        {h === "stale" && <>혈압 안전 제한 상태를 새로 확인하지 못해 마지막으로 확인한 제한 상태를 그대로 유지하고 있어요.<br /></>}
        {h === "unknown" && <><b>혈압 안전 제한 여부를 확인하지 못했어요.</b> 제한이 없다는 뜻이 아니에요. 몸을 움직이는 활동 전에 몸 상태를 살펴 주세요.<br /></>}
        {failed && <>다시 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.<br /></>}
        <button className="ghost" style={{ width: "100%", marginTop: 8 }} disabled={busy} onClick={retry}>{busy ? "불러오는 중…" : "다시 불러오기"}</button>
      </span>
    </div>
  );
}
