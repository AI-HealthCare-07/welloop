// 검진 결과 조회·PDF 받기 안내 슬라이드 (REQ-ASMT-010, 2026-12-10 멘토링: "50대 엄마가 보자마자 따라 할 수 있게").
// - 한 화면에 한 단계: 실제 화면 캡처(휴대폰·브라우저 틀) + 누를 곳 동그라미 + 메뉴 경로 + 큰 글씨 한 문장.
// - 내용은 data/checkupGuide.ts, 캡처는 src/assets/guide/<서비스 id>-<단계>.webp(png·jpg도 됨). 캡처가 없으면 틀만 보이는 자리 표시를 그린다.
import { useRef, useState, type KeyboardEvent } from "react";
import { GUIDE_SERVICES, type GuideMark, type GuideService } from "../data/checkupGuide";
import { ResultSheetHint } from "./checkupViz";
import "./checkupBig.css";

type Step = GuideService["steps"][number];
// 그림 가장자리(%)에 붙은 표시는 번호를 안쪽에 둔다. tools/welloop-guide-editor.html의 EDGE와 같게
const EDGE = 7;

// 캡처 파일을 이름으로 찾는다: "nhis-app-1.png" → 그 URL
const SHOTS = import.meta.glob("../assets/guide/*.{png,jpg,jpeg,webp}", { eager: true, query: "?url", import: "default" }) as Record<string, string>;
const shotFor = (id: string, n: number): string | undefined => {
  const key = Object.keys(SHOTS).find((k) => new RegExp(`/${id}-${n}\\.(png|jpe?g|webp)$`).test(k));
  return key ? SHOTS[key] : undefined;
};

// 강조 표시 하나: 위치·크기 모두 그림 기준 %라 해상도·비율이 달라도 같은 자리에 놓인다
function Mark({ m, n }: { m: GuideMark; n?: number }) {
  const shape = m.shape === "circle" ? "circle" : "rect";
  const edge = m.x < EDGE || m.y < EDGE ? " edge" : "";
  return (
    <span className={`gs-mark ${shape}${edge}`} style={{ left: `${m.x}%`, top: `${m.y}%`, width: `${m.w}%`, height: `${m.h}%` }}>
      {n !== undefined && <b className="gs-mark-n">{n}</b>}
    </span>
  );
}

// 캡처는 자르지 않고 원래 비율 그대로 보여 준다(#173 리뷰). 표시는 그림 크기 기준 %라 그림과 함께 커진다.
// marks가 있으면 여러 표시(번호는 생략 시 2개 이상일 때만), 없으면 예전 tap 동그라미 하나.
function Shot({ src, alt, step }: { src: string; alt: string; step: Step }) {
  const marks = step.marks ?? [];
  const numbered = step.numbered ?? marks.length > 1;
  return (
    <span className="gs-shot">
      <img src={src} alt={alt} />
      {marks.length > 0 && (
        <span aria-hidden="true">
          {marks.map((m, i) => <Mark key={i} m={m} n={numbered ? i + 1 : undefined} />)}
        </span>
      )}
      {marks.length === 0 && step.tap && <span className="gs-tap" style={{ left: `${step.tap.x}%`, top: `${step.tap.y}%` }} />}
    </span>
  );
}

function Frame({ svc, n, step }: { svc: GuideService; n: number; step: Step }) {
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
        <span className="gs-screen has-img"><Shot src={src} alt={alt} step={step} /></span>
      </button>
      <span className="gs-zoom-hint" aria-hidden="true">눌러서 크게 보기</span>
      <dialog ref={zoom} className="gs-zoom" aria-label={`${alt} 크게 보기`} onClick={(e) => { if (e.target === e.currentTarget) zoom.current?.close(); }}>
        <div className="gs-zoom-body">
          {/* 스크롤은 바깥 상자에만: 동그라미 %가 보이는 상자가 아니라 그림 전체 기준이 되게 (#173 은지님 리뷰) */}
          <div className="gs-zoom-scroll"><Shot src={src} alt={alt} step={step} /></div>
          <button type="button" className="primary" onClick={() => zoom.current?.close()}>닫기</button>
        </div>
      </dialog>
    </div>
  );
}

// 결과지에서 볼 칸(나의건강기록 탭, 직접 적기 화면, 온보딩 검사 입력): 한꺼번에 정보가 많지 않게 접어 두고, 펼칠 때 그림을 그린다(펼칠 때마다 칸이 차례로 켜짐)
export function SheetHint() {
  const [open, setOpen] = useState(false);
  return (
    <details className="gs-sheet" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary><b>결과지에서 볼 칸</b></summary>
      {open && <ResultSheetHint />}
    </details>
  );
}

// 올리기가 안 될 때: PDF를 받아 올리는 경로(svc.pdf)에서만
function UploadHelp() {
  return (
    <details className="gs-sheet">
      <summary><b>올리기가 안 될 때</b></summary>
      <ul className="plain" style={{ margin: "0 0 4px" }}>
        <li>암호가 걸린 PDF는 비밀번호를 넣어야 열려요. 비밀번호는 파일을 여는 데만 쓰고 저장하지 않아요.</li>
        <li>사진·PDF로 읽은 값은 확인 화면에서 고칠 수 있고, 읽지 못하면 직접 입력으로 넘어가요.</li>
      </ul>
    </details>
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
            <small>{s.pdf ? "조회 · PDF 받기" : "조회만"}</small>
          </button>
        ))}
      </div>

      <div className="gs-stage" key={`${svc.id}-${k}`}>
        <Frame svc={svc} n={k + 1} step={step} />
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
      {svc.sheetHint && <SheetHint key={svc.id} />}
      {svc.pdf && <UploadHelp key={`up-${svc.id}`} />}
    </div>
  );
}
