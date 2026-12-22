// 앱 안에서 뜨는 확인창. 브라우저 확인창(window.confirm·alert)은 사파리에서 알림을 막아 두거나 앱 안 브라우저에서 열면
// 뜨지 않고 바로 "취소"가 되어, 눌러도 아무 일이 없는 것처럼 보인다 (2026-12-22 QA: 일기 지우기).
import { useEffect, useRef, useState } from "react";

interface Ask { message: string; ok: string; cancel: string | null; danger: boolean; done: (yes: boolean) => void }
let show: ((a: Ask) => void) | null = null;

/** 확인을 받는다. 취소·바깥·Esc·뒤로 가기는 false */
export function askConfirm(message: string, { ok = "확인", cancel = "취소", danger = false }: { ok?: string; cancel?: string | null; danger?: boolean } = {}): Promise<boolean> {
  return new Promise((done) => (show ? show({ message, ok, cancel, danger, done }) : done(false)));
}

/** 알리기만 한다 (버튼 하나) */
export const tell = (message: string) => askConfirm(message, { cancel: null });

/** App에 한 번만 둔다 */
export function ConfirmHost() {
  const [ask, setAsk] = useState<Ask | null>(null);
  const cur = useRef<Ask | null>(null);
  const close = (yes: boolean) => { const a = cur.current; cur.current = null; setAsk(null); a?.done(yes); };
  useEffect(() => {
    show = (a) => { cur.current?.done(false); cur.current = a; setAsk(a); };
    const back = () => close(false);
    window.addEventListener("popstate", back);
    return () => { show = null; window.removeEventListener("popstate", back); };
  }, []);
  if (!ask) return null;
  return (
    <div className="sheet-bg center confirm-bg" onClick={() => close(false)}>
      <div className="confirm-box" role="alertdialog" aria-modal="true" aria-labelledby="confirm-msg" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.key === "Escape" && close(false)}>
        <p id="confirm-msg">{ask.message}</p>
        <div className={ask.cancel ? "grid2" : ""}>
          {ask.cancel && <button className="ghost" autoFocus onClick={() => close(false)}>{ask.cancel}</button>}
          <button className={ask.danger ? "ghost danger" : "primary"} autoFocus={!ask.cancel} onClick={() => close(true)}>{ask.ok}</button>
        </div>
      </div>
    </div>
  );
}
