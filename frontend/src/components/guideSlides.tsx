// 검진 결과 조회·PDF 받기 안내 슬라이드 (REQ-ASMT-010, 2026-12-10 멘토링: "50대 엄마가 보자마자 따라 할 수 있게").
// - 한 화면에 한 단계: 실제 화면 캡처(휴대폰·브라우저 틀) + 누를 곳 동그라미 + 메뉴 경로 + 큰 글씨 한 문장.
// - 내용은 data/checkupGuide.ts, 캡처는 src/assets/guide/<서비스 id>-<단계>.png. 캡처가 없으면 틀만 보이는 자리 표시를 그린다.
// - 실제 화면 확인 전(checkedOn 없음)에는 그 사실을 표시한다.
import { useState, type KeyboardEvent } from "react";
import { GUIDE_SERVICES, type GuideService } from "../data/checkupGuide";
import "./checkupBig.css";

// 캡처 파일을 이름으로 찾는다: "nhis-app-1.png" → 그 URL
const SHOTS = import.meta.glob("../assets/guide/*.{png,jpg,jpeg,webp}", { eager: true, query: "?url", import: "default" }) as Record<string, string>;
const shotFor = (id: string, n: number): string | undefined => {
  const key = Object.keys(SHOTS).find((k) => new RegExp(`/${id}-${n}\\.(png|jpe?g|webp)$`).test(k));
  return key ? SHOTS[key] : undefined;
};

function Frame({ svc, n, tap }: { svc: GuideService; n: number; tap?: { x: number; y: number } }) {
  const src = shotFor(svc.id, n);
  return (
    <div className={`gs-frame dev-${svc.device}`} aria-hidden={src ? undefined : true}>
      {svc.device === "browser" ? (
        <div className="gs-bar"><i /><i /><i /><span>{svc.name}</span></div>
      ) : (
        <div className="gs-notch" />
      )}
      <div className="gs-screen">
        {src ? (
          <img src={src} alt={`${svc.name} ${n}단계 화면`} />
        ) : (
          <div className="gs-empty">
            <span className="gs-empty-n">{n}</span>
            <span>실제 화면 캡처가 들어갈 자리</span>
          </div>
        )}
        {src && tap && <span className="gs-tap" style={{ left: `${tap.x}%`, top: `${tap.y}%` }} />}
      </div>
    </div>
  );
}

export function GuideSlides({ services = GUIDE_SERVICES }: { services?: GuideService[] }) {
  const [si, setSi] = useState(0);
  const [k, setK] = useState(0);
  const svc = services[si];
  // 서비스를 바꾸면 1단계부터 (단계 수가 달라 이전 번호가 없을 수 있다)
  const step = svc.steps[Math.min(k, svc.steps.length - 1)];
  const last = k === svc.steps.length - 1;

  const go = (d: number) => setK((v) => Math.min(Math.max(v + d, 0), svc.steps.length - 1));
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowRight") { e.preventDefault(); go(1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); go(-1); }
  };

  return (
    <div className="gs" onKeyDown={onKey}>
      <div className="gs-tabs" role="tablist" aria-label="검진 결과를 조회할 곳">
        {services.map((s, i) => (
          <button key={s.id} role="tab" aria-selected={i === si} className={i === si ? "on" : ""} onClick={() => { setSi(i); setK(0); }}>
            {s.name}
            <small>{s.pdf ? "PDF 받기 가능" : "조회만"}</small>
          </button>
        ))}
      </div>
      <p className="gs-can">{svc.can}</p>
      {!svc.checkedOn && <p className="gs-unchecked">메뉴 이름과 화면은 실제 서비스로 확인하는 중이에요. 조금 다를 수 있어요.</p>}

      <div className="gs-stage" key={`${svc.id}-${k}`}>
        <Frame svc={svc} n={k + 1} tap={step.tap} />
        <div className="gs-copy">
          <div className="gs-count" aria-hidden="true">
            {svc.steps.map((_, i) => <i key={i} className={i === k ? "on" : i < k ? "done" : ""} />)}
          </div>
          <p className="gs-text" aria-live="polite">
            <b>{k + 1}단계</b> / {svc.steps.length}<br />{step.text}
          </p>
          <div className="gs-path">
            <span className="gs-path-k">누를 메뉴</span>
            {step.path?.length
              ? step.path.map((p, i) => <span key={p} className="gs-chip">{i > 0 && <i aria-hidden="true">›</i>}{p}</span>)
              : <span className="gs-chip muted">메뉴 이름 확인 중</span>}
          </div>
        </div>
      </div>

      <div className="gs-nav">
        <button className="ghost" onClick={() => go(-1)} disabled={k === 0}>‹ 이전</button>
        <button className="primary" onClick={() => (last ? setK(0) : go(1))}>{last ? "처음부터 다시 보기" : "다음 ›"}</button>
      </div>
    </div>
  );
}
