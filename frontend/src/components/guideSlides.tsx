// 검진 결과 조회·PDF 받기 안내 슬라이드 (REQ-ASMT-010, 2026-12-10 멘토링: "50대 엄마가 보자마자 따라 할 수 있게").
// - 한 화면에 한 단계: 실제 화면 캡처(휴대폰·브라우저 틀) + 누를 곳 동그라미 + 메뉴 경로 + 큰 글씨 한 문장.
// - 내용은 data/checkupGuide.ts, 캡처는 src/assets/guide/<서비스 id>-<단계>.png. 캡처가 없으면 틀만 보이는 자리 표시를 그린다.
// - 실제 화면 확인 전(checkedOn 없음)에는 그 사실을 표시한다.
import { useRef, useState, type KeyboardEvent } from "react";
import { GUIDE_SERVICES, type GuideService } from "../data/checkupGuide";
import "./checkupBig.css";

// 캡처 파일을 이름으로 찾는다: "nhis-app-1.png" → 그 URL
const SHOTS = import.meta.glob("../assets/guide/*.{png,jpg,jpeg,webp}", { eager: true, query: "?url", import: "default" }) as Record<string, string>;
const shotFor = (id: string, n: number): string | undefined => {
  const key = Object.keys(SHOTS).find((k) => new RegExp(`/${id}-${n}\\.(png|jpe?g|webp)$`).test(k));
  return key ? SHOTS[key] : undefined;
};

// 캡처는 자르지 않고 원래 비율 그대로 보여 준다(#173 리뷰). 누를 곳 동그라미는 그림 크기 기준 %라 그림과 함께 커진다.
function Shot({ src, alt, tap }: { src: string; alt: string; tap?: { x: number; y: number } }) {
  return (
    <span className="gs-shot">
      <img src={src} alt={alt} />
      {tap && <span className="gs-tap" style={{ left: `${tap.x}%`, top: `${tap.y}%` }} />}
    </span>
  );
}

function Frame({ svc, n, tap }: { svc: GuideService; n: number; tap?: { x: number; y: number } }) {
  const src = shotFor(svc.id, n);
  const zoom = useRef<HTMLDialogElement>(null);
  const alt = `${svc.name} ${n}단계 화면`;
  const chrome = svc.device === "browser"
    ? <div className="gs-bar"><i /><i /><i /><span>{svc.name}</span></div>
    : <div className="gs-notch" />;

  if (!src) {
    return (
      <div className={`gs-frame dev-${svc.device}`} aria-hidden="true">
        {chrome}
        <div className="gs-screen">
          <div className="gs-empty">
            <span className="gs-empty-n">{n}</span>
            <span>실제 화면 캡처가 들어갈 자리</span>
          </div>
        </div>
      </div>
    );
  }
  return (
    <div className="gs-frame-wrap">
      {/* 작은 틀에서는 글자가 작을 수 있어 누르면 화면 가득 크게 본다 */}
      <button type="button" className={`gs-frame dev-${svc.device} zoomable`} onClick={() => zoom.current?.showModal()} aria-label={`${alt} 크게 보기`}>
        {chrome}
        <span className="gs-screen has-img"><Shot src={src} alt={alt} tap={tap} /></span>
      </button>
      <span className="gs-zoom-hint" aria-hidden="true">눌러서 크게 보기</span>
      <dialog ref={zoom} className="gs-zoom" aria-label={`${alt} 크게 보기`} onClick={(e) => { if (e.target === e.currentTarget) zoom.current?.close(); }}>
        <div className="gs-zoom-body">
          {/* 스크롤은 바깥 상자에만: 동그라미 %가 보이는 상자가 아니라 그림 전체 기준이 되게 (#173 은지님 리뷰) */}
          <div className="gs-zoom-scroll"><Shot src={src} alt={alt} tap={tap} /></div>
          <button type="button" className="primary" onClick={() => zoom.current?.close()}>닫기</button>
        </div>
      </dialog>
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
