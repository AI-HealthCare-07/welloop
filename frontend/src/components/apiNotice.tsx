// 서버 오류를 기존 notice 모양으로 보여 준다. CONFIRM_REQUIRED면 "맞아요, 그대로 저장"으로 confirm 플래그를 켜고 다시 보낸다.
import { useState } from "react";
import { ApiError, errorText } from "../api/client";

export function ApiNotice({ error, onConfirm, style }: { error: unknown; onConfirm?: () => void; style?: React.CSSProperties }) {
  if (!error) return null;
  const confirm = error instanceof ApiError && error.needsConfirm && onConfirm;
  return (
    <div className={`notice ${confirm ? "" : "warn"}`} style={{ marginTop: 8, ...style }} role="alert">
      <span>{confirm ? "?" : "!"}</span>
      <span>
        {errorText(error)}
        {confirm && (
          <span className="choices" style={{ marginTop: 6 }}>
            <button className="choice" onClick={onConfirm}>맞아요, 그대로 저장</button>
          </span>
        )}
      </span>
    </div>
  );
}

/** 비동기 동작 실행 + 오류·진행 상태 (로딩 표시는 최소: 버튼만 잠깐 막는다) */
export function useAsync() {
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const run = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e);
      return undefined;
    } finally {
      setBusy(false);
    }
  };
  return { error, setError, busy, run };
}
