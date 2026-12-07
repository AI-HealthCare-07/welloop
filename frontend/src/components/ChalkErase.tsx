import { useEffect, useRef, useState } from "react";

// 주번의 칠판 지우기 (ACT-13) — 은지님 카메라 게임 프로토타입(prototype.html)의 손 추적·지우기 방식을 옮겼다.
// - MediaPipe Pose로 양손(손목·검지·새끼 3점 평균) 위치를 기기 안에서 추정하고, 칠판을 그 자리만큼 지운다.
// - 영상과 관절 좌표는 저장·전송하지 않는다. 모델 파일만 CDN에서 받는다(버전 고정).
// - 지운 넓이·점수는 화면 재미용이다. 달성은 1분 타이머로만 정한다 (REQ-CHAL-005, REQ-GAME-004).
// TODO: 배경 분리(SelfieSegmentation)와 교실 배경은 기기 성능 확인 후 추가.

const POSE_VER = "0.5.1675469404";
const POSE_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/pose@${POSE_VER}`;

type Pt = { x: number; y: number; visibility?: number };
type Hand = { x: number; y: number } | null;

declare global {
  interface Window { Pose?: new (o: { locateFile: (f: string) => string }) => PoseLike }
}
interface PoseLike {
  setOptions: (o: Record<string, unknown>) => void;
  onResults: (cb: (r: { poseLandmarks?: Pt[] }) => void) => void;
  send: (i: { image: HTMLVideoElement }) => Promise<void>;
  close?: () => void;
}

let poseScript: Promise<void> | null = null;
function loadPose(): Promise<void> {
  if (window.Pose) return Promise.resolve();
  poseScript ??= new Promise((ok, fail) => {
    const s = document.createElement("script");
    s.src = `${POSE_URL}/pose.js`;
    s.crossOrigin = "anonymous";
    s.onload = () => ok();
    s.onerror = () => fail(new Error("pose.js load failed"));
    document.head.appendChild(s);
  });
  return poseScript;
}

function drawBoard(c: CanvasRenderingContext2D, w: number, h: number) {
  c.globalCompositeOperation = "source-over";
  c.clearRect(0, 0, w, h);
  const mx = w * 0.06, ty = h * 0.12, bw = w * 0.88, bh = h * 0.7;
  c.fillStyle = "#6b4226"; c.fillRect(mx - 10, ty - 10, bw + 20, bh + 20);
  c.fillStyle = "#234a34"; c.fillRect(mx, ty, bw, bh);
  c.textAlign = "center";
  const f = (px: number) => `bold ${Math.max(14, Math.floor(bw * px))}px "Noto Sans KR", sans-serif`;
  c.fillStyle = "#ffffff"; c.font = f(0.06); c.fillText("오늘의 주번 화이팅!", w / 2, ty + bh * 0.22);
  c.fillStyle = "#fff59d"; c.font = f(0.05); c.fillText("숙제: 일기 쓰기", w * 0.32, ty + bh * 0.48);
  c.fillStyle = "#ffccbc"; c.fillText("1 + 1 = 창문", w * 0.68, ty + bh * 0.48);
  c.fillStyle = "#b2dfdb"; c.font = f(0.04); c.fillText("팔을 들어 칠판을 쓱쓱 지워요", w / 2, ty + bh * 0.8);
}

function handCenter(lm: Pt[], ids: [number, number, number], w: number, h: number, prev: Hand): Hand {
  let sx = 0, sy = 0, ws = 0;
  ids.forEach((i, k) => {
    const p = lm[i];
    const wt = k === 0 ? 1 : 1.2;
    if (p && (p.visibility === undefined || p.visibility > 0.3)) { sx += (1 - p.x) * w * wt; sy += p.y * h * wt; ws += wt; }
  });
  if (!ws) return prev;
  const t = { x: sx / ws, y: sy / ws };
  return prev ? { x: prev.x + (t.x - prev.x) * 0.65, y: prev.y + (t.y - prev.y) * 0.65 } : t;
}

export function ChalkErase({ stream, running, roundKey }: { stream: MediaStream | null; running: boolean; roundKey: number }) {
  const wrap = useRef<HTMLDivElement>(null);
  const view = useRef<HTMLCanvasElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const board = useRef<HTMLCanvasElement | null>(null);
  const lm = useRef<Pt[] | null>(null);
  const hands = useRef<{ l: Hand; r: Hand }>({ l: null, r: null });
  const [status, setStatus] = useState<"loading" | "tracking" | "nopose" | "nocam">(stream ? "loading" : "nocam");
  const [erased, setErased] = useState(0);

  // 판마다 칠판 새로 그리기
  useEffect(() => {
    const v = view.current, w = wrap.current;
    if (!v || !w) return;
    v.width = w.clientWidth; v.height = w.clientHeight;
    board.current ??= document.createElement("canvas");
    board.current.width = v.width; board.current.height = v.height;
    drawBoard(board.current.getContext("2d")!, v.width, v.height);
    setErased(0);
  }, [roundKey]);

  // 카메라 + 자세 인식
  useEffect(() => {
    if (!stream || !video.current) return;
    video.current.srcObject = stream;
    let stop = false;
    let pose: PoseLike | null = null;
    loadPose()
      .then(() => {
        if (stop || !window.Pose) return;
        pose = new window.Pose({ locateFile: (f) => `${POSE_URL}/${f}` });
        pose.setOptions({ modelComplexity: 1, smoothLandmarks: true, minDetectionConfidence: 0.45, minTrackingConfidence: 0.45 });
        pose.onResults((r) => { lm.current = r.poseLandmarks ?? null; });
        setStatus("tracking");
        const loop = async () => {
          if (stop) return;
          const vid = video.current;
          if (pose && vid && vid.readyState >= 2) { try { await pose.send({ image: vid }); } catch { /* 프레임 건너뜀 */ } }
          requestAnimationFrame(loop);
        };
        loop();
      })
      .catch(() => setStatus("nopose"));
    return () => { stop = true; pose?.close?.(); };
  }, [stream]);

  // 그리기
  useEffect(() => {
    let raf = 0, lastCount = 0;
    const draw = () => {
      const v = view.current, b = board.current, vid = video.current;
      if (v && b) {
        const c = v.getContext("2d")!;
        const W = v.width, H = v.height;
        c.clearRect(0, 0, W, H);
        if (vid && vid.readyState >= 2) { c.save(); c.translate(W, 0); c.scale(-1, 1); c.drawImage(vid, 0, 0, W, H); c.restore(); }
        else { c.fillStyle = "#2b2620"; c.fillRect(0, 0, W, H); }
        const L = lm.current;
        if (L && running) {
          hands.current.l = handCenter(L, [15, 19, 17], W, H, hands.current.l);
          hands.current.r = handCenter(L, [16, 20, 18], W, H, hands.current.r);
          const bc = b.getContext("2d")!;
          bc.globalCompositeOperation = "destination-out";
          for (const hnd of [hands.current.l, hands.current.r]) if (hnd) { bc.beginPath(); bc.arc(hnd.x, hnd.y, Math.max(40, W * 0.11), 0, Math.PI * 2); bc.fill(); }
          bc.globalCompositeOperation = "source-over";
        }
        c.drawImage(b, 0, 0);
        c.font = "38px sans-serif"; c.textAlign = "center"; c.textBaseline = "middle";
        for (const hnd of [hands.current.l, hands.current.r]) if (hnd) c.fillText("🧽", hnd.x, hnd.y);
        // 지운 비율: 0.5초마다 표본으로 계산 (화면 표시용)
        const now = performance.now();
        if (now - lastCount > 500) {
          lastCount = now;
          const d = b.getContext("2d")!.getImageData(0, 0, W, H).data;
          let clear = 0, n = 0;
          for (let i = 3; i < d.length; i += 4 * 97) { n++; if (d[i] === 0) clear++; }
          setErased(n ? Math.round((clear / n) * 100) : 0);
        }
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [running]);

  return (
    <div ref={wrap} className="chalk-wrap">
      <video ref={video} autoPlay playsInline muted style={{ display: "none" }} />
      <canvas ref={view} />
      <div className="chalk-hud">
        {status === "loading" && "손 인식 준비 중…"}
        {status === "tracking" && `칠판 ${erased}% 지움`}
        {status === "nopose" && "손 인식을 불러오지 못했어요 · 타이머로 계속해요"}
        {status === "nocam" && "카메라 없이 보는 화면이에요"}
      </div>
    </div>
  );
}
