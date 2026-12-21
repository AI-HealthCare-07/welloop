import { useEffect, useRef, useState } from "react";
import { createMotionCounter, MOTION_RULES, type MotionCode, type Vec3 } from "../logic/motionCounter";
import "./motionRound.css";
import act11Loop from "../assets/videos/act11-loop.mp4";
import act12Loop from "../assets/videos/act12-loop.mp4";
import act13Loop from "../assets/videos/act13-loop.mp4";
import act11Still from "../assets/videos/act11-loop-poster.jpg";
import act12Still from "../assets/videos/act12-loop-poster.jpg";
import act13Still from "../assets/videos/act13-loop-poster.jpg";

// 잠금 화면 배경: 방법 영상(act1x.mp4) 앞 5초를 자막 없이 잘라 소리 없이 반복한다 (2026-12-21).
// 영상이 못 뜨면(저전력 모드·동작 줄이기·불러오기 실패) 뒤에 깐 멈춘 그림이 보인다
const LOOP: Record<MotionCode, [string, string]> = { "ACT-11": [act11Loop, act11Still], "ACT-12": [act12Loop, act12Still], "ACT-13": [act13Loop, act13Still] };
/** React는 muted를 HTML 속성으로 안 써서 아이폰 자동 재생이 막힐 수 있어 직접 켠다. 움직임 줄이기 설정이면 첫 장면에서 멈춰 둔다 */
function bgPlay(v: HTMLVideoElement | null) {
  if (!v) return;
  v.defaultMuted = v.muted = true;
  if (!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) void v.play().catch(() => {});
}

// 집 운동 센서 게임 한 판 (챌린지 설계서 v0.3 5.2.2):
// 제자리 걷기(ACT-11)·의자에 앉았다 일어나기(ACT-12)는 휴대폰을 바지 주머니에, 앉아서 팔 들기(ACT-13)는 손에 쥐고(한 손이나 두 손). 횟수는 소리로.
// 순서: 5초 준비 → "운동을 시작합니다" → 1분 → 끝.
// 운동 중에는 잠금 화면으로 덮고 1.5초 길게 눌러야 멈춘다 (주머니 속 잘못 눌림 방지).
// 소리는 지금은 브라우저 음성 읽기. 서비스에서는 녹음 파일로 바꾼다 (설계서 P1).

let audio: AudioContext | null = null;
let wake: { release: () => Promise<void> } | null = null;

type MotionPermission = "granted" | "denied" | "unsupported";

/** 시작 버튼을 누른 순간(사용자 동작 안)에 불러야 한다: 아이폰 센서 권한·소리 잠금 풀기 */
export async function primeMotion(): Promise<MotionPermission> {
  try {
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    audio = audio ?? new Ctx();
    void audio.resume();
  } catch { /* 소리 없이도 판은 진행된다 */ }
  if ("speechSynthesis" in window) {
    const u = new SpeechSynthesisUtterance(" ");
    u.volume = 0;
    speechSynthesis.speak(u);
  }
  if (typeof DeviceMotionEvent === "undefined") return "unsupported";
  const ask = (DeviceMotionEvent as unknown as { requestPermission?: () => Promise<string> }).requestPermission;
  if (typeof ask !== "function") return "granted";
  try {
    return (await ask()) === "granted" ? "granted" : "denied";
  } catch {
    return "denied";
  }
}

const ONES = ["", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉"];
const TENS = ["", "열", "스물", "서른", "마흔", "쉰", "예순", "일흔", "여든", "아흔"];
const countWord = (n: number) => (n >= 100 ? String(n) : TENS[Math.floor(n / 10)] + ONES[n % 10]);
/** "세 번"처럼 횟수 앞에 붙는 꼴 */
const countAdj = (n: number) => countWord(n).replace(/하나$/, "한").replace(/둘$/, "두").replace(/셋$/, "세").replace(/넷$/, "네").replace(/^스물$/, "스무");

function say(text: string) {
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "ko-KR";
  u.rate = 0.95;
  const ko = speechSynthesis.getVoices().find((v) => v.lang?.startsWith("ko"));
  if (ko) u.voice = ko;
  speechSynthesis.cancel();
  speechSynthesis.speak(u);
}

function tone(freq: number, sec: number, type: OscillatorType = "square", vol = 0.25) {
  if (!audio) return;
  const o = audio.createOscillator();
  const gain = audio.createGain();
  o.type = type;
  o.frequency.value = freq;
  gain.gain.setValueAtTime(vol, audio.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + sec);
  o.connect(gain).connect(audio.destination);
  o.start();
  o.stop(audio.currentTime + sec);
}

/** 동작마다 다른 것: 준비 자세, 시작 말, 셀 때 소리, 숫자를 셀지 */
const MOTION: Record<MotionCode, { ready: string; cue: string; hit: () => void; counts: boolean }> = {
  "ACT-11": {
    ready: "주머니에 넣고 바로 서 주세요",
    cue: "제자리에서 걸어 주세요",
    counts: false, // 걸음 수는 세지 않고 밟는 소리와 응원 말만 (설계서 5.2.2, 12/15)
    hit: () => { tone(120, 0.08, "sawtooth", 0.35); setTimeout(() => tone(70, 0.12, "square", 0.3), 40); }, // 연탄재 "바삭"
  },
  "ACT-12": {
    ready: "주머니에 넣고 서 주세요",
    cue: "의자에 앉았다 일어나세요",
    counts: true,
    hit: () => { tone(180, 0.12, "triangle", 0.5); setTimeout(() => tone(90, 0.1), 30); }, // 딱지 "딱"
  },
  "ACT-13": {
    ready: "휴대폰을 무릎 위에 두고 가만히 있어 주세요",
    cue: "팔을 좌우로 크게 움직여 주세요",
    counts: true,
    hit: () => { tone(900, 0.1, "triangle", 0.15); setTimeout(() => tone(700, 0.12, "triangle", 0.12), 90); }, // 칠판 "쓱싹"
  },
};

const BOARD_STEPS = 10; // 칠판 한 장을 다 지우는 횟수 (화면 재미용)

function Prop({ code, reps }: { code: MotionCode; reps: number }) {
  if (code === "ACT-11") {
    return (
      <div key={reps} className={`prop-coal${reps ? " hit" : ""}`} aria-hidden>
        <div className="c" />
        <span className="k" style={{ left: "10%", ["--dx" as string]: "-20px" }} />
        <span className="k" style={{ left: "45%", ["--dx" as string]: "4px" }} />
        <span className="k" style={{ right: "10%", ["--dx" as string]: "22px" }} />
      </div>
    );
  }
  if (code === "ACT-13") {
    const wiped = ((reps % BOARD_STEPS) / BOARD_STEPS) * 100;
    return (
      <div className="prop-board" aria-hidden>
        <svg viewBox="0 0 200 120">
          <g fill="none" stroke="#f4ece0" strokeWidth="3" strokeLinecap="round" opacity=".85">
            <path d="M14 30q20-18 40 0t40 0 40 0 40 0" />
            <path d="M20 62l30 18 26-30 30 24 28-20 30 26" />
            <path d="M16 96h70M100 92q20 10 40-2t40 4" />
          </g>
        </svg>
        <div className="wipe" style={{ width: `${wiped}%` }} />
        <div className="ers" style={{ left: `${Math.max(wiped, 6)}%` }} />
      </div>
    );
  }
  return <div className={`prop-ddakji${reps % 2 ? " flip" : ""}`} aria-hidden />;
}

const SETTLE_SEC = 5;
const IDLE_SEC = 8;
const HOLD_MS = 1500;

type Props = {
  code: MotionCode;
  roundSec: number;
  /** 시간을 다 채움 */
  onFinish: (reps: number) => void;
  /** 길게 눌러 중간에 멈춤 (판으로 세지 않는다) */
  onStop: () => void;
  /** 5초 준비가 끝날 때까지 센서 값이 하나도 없음. 주면 판을 시작하지 않고 부른다 (직접 기록으로 보내기).
   *  움직였는지 확인할 수 없는 판에 구슬을 주지 않기 위해서다 (설계서 5.2.2·6.6, #195 시윤님 리뷰) */
  onNoSensor?: () => void;
};

export function MotionRound({ code, roundSec, onFinish, onStop, onNoSensor }: Props) {
  const m = MOTION[code];
  const [settle, setSettle] = useState(SETTLE_SEC);
  const [left, setLeft] = useState(roundSec);
  const [reps, setReps] = useState(0);
  const [spoken, setSpoken] = useState("");
  const [hold, setHold] = useState(0);
  const counter = useRef(createMotionCounter(MOTION_RULES[code]));
  const playing = settle === 0;
  const lastRep = useRef(0);
  const gotMotion = useRef(false);
  const repsRef = useRef(0);
  const playingRef = useRef(false); // 센서 콜백에서 읽는 "지금 세는 중"

  const speak = (t: string) => { setSpoken(t); say(t); };

  // 센서
  useEffect(() => {
    const onMotion = (e: DeviceMotionEvent) => {
      const a = e.accelerationIncludingGravity;
      if (a?.x == null || a.y == null || a.z == null) return;
      gotMotion.current = true;
      const ev = counter.current.push([a.x, a.y, a.z] as Vec3, performance.now());
      if (ev?.kind !== "rep" || !playingRef.current) return;
      repsRef.current += 1;
      lastRep.current = performance.now();
      setReps(repsRef.current);
      m.hit();
      if (m.counts) speak(countWord(repsRef.current));
    };
    window.addEventListener("devicemotion", onMotion);
    return () => window.removeEventListener("devicemotion", onMotion);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // 화면 켜 두기
  useEffect(() => {
    const req = () => (navigator as unknown as { wakeLock?: { request: (t: "screen") => Promise<typeof wake> } })
      .wakeLock?.request("screen").then((w) => { wake = w; }).catch(() => {});
    req();
    const onVis = () => { if (document.visibilityState === "visible") req(); };
    document.addEventListener("visibilitychange", onVis);
    return () => { document.removeEventListener("visibilitychange", onVis); void wake?.release().catch(() => {}); wake = null; }; // 음성은 끊지 않는다: 끝 안내("한 판 끝!")가 화면이 닫히며 잘리지 않게
  }, []);

  // 5초 준비: 주머니에 넣고 서기 / 무릎 위에 두기
  useEffect(() => {
    if (settle === SETTLE_SEC) speak(`오 초 뒤에 시작해요. ${m.ready}`);
    if (settle <= 3 && settle >= 1) speak(["", "하나", "둘", "셋"][settle]);
    if (settle === 0) {
      if (!gotMotion.current && onNoSensor) { speak("센서가 느껴지지 않아서 직접 기록으로 넘어갈게요"); onNoSensor(); return; }
      counter.current.resetRest(); // 마지막 순간의 자세를 기준으로 (이후로는 직전 자세 기준)
      playingRef.current = true;
      lastRep.current = performance.now();
      tone(660, 0.15);
      speak(gotMotion.current ? `운동을 시작합니다. ${m.cue}` : "개발용: 센서 없이 진행해요");
      return;
    }
    const t = setTimeout(() => setSettle(settle - 1), 1000);
    return () => clearTimeout(t);
  }, [settle]); // eslint-disable-line react-hooks/exhaustive-deps

  // 1분 한 판
  useEffect(() => {
    // 준비 효과가 판을 시작했을 때만 (센서 값이 없어 직접 기록으로 넘어가는 순간에는 돌지 않게, #195 태은님 리뷰)
    if (!playing || !playingRef.current) return;
    if (left === 0) {
      playingRef.current = false;
      tone(523, 0.15); setTimeout(() => tone(784, 0.25), 160);
      speak(m.counts && repsRef.current ? `한 판 끝! ${countAdj(repsRef.current)} 번 하셨어요` : "한 판 끝! 수고하셨어요");
      onFinish(repsRef.current);
      return;
    }
    if (left === 30 && roundSec > 30) speak("삼십 초 남았어요");
    else if (left === 10 && roundSec > 10) speak("십 초 남았어요");
    else if (!m.counts && roundSec >= 60 && left === roundSec - 15) speak("잘하고 있어요"); // 숫자 대신 응원 (제자리 걷기)
    else if (!m.counts && roundSec >= 60 && left === 20) speak("조금만 더 힘내요");
    else if (left > 3 && performance.now() - lastRep.current > IDLE_SEC * 1000) {
      lastRep.current = performance.now(); // 다음 안내까지 다시 기다린다
      speak("천천히 해도 괜찮아요"); // 못 셀 때 틀린 숫자 대신
    }
    const t = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(t);
  }, [playing, left]); // eslint-disable-line react-hooks/exhaustive-deps

  // 길게 눌러 멈추기
  const holdTimer = useRef<number | null>(null);
  const holdStart = (e: React.PointerEvent) => {
    e.preventDefault();
    const t0 = performance.now();
    holdTimer.current = window.setInterval(() => {
      const p = Math.min(1, (performance.now() - t0) / HOLD_MS);
      setHold(p);
      if (p >= 1) { holdEnd(); playingRef.current = false; window.speechSynthesis?.cancel(); onStop(); } // 멈출 때만 하던 말을 끊는다. window.을 붙여 음성 기능 없는 브라우저에서도 오류 없이
    }, 30);
  };
  const holdEnd = () => { if (holdTimer.current) clearInterval(holdTimer.current); holdTimer.current = null; setHold(0); };
  useEffect(() => holdEnd, []);

  const mm = Math.floor(left / 60), ss = String(left % 60).padStart(2, "0");
  return (
    <div className="motion-lock" role="dialog" aria-label="운동 중 잠금 화면" onContextMenu={(e) => e.preventDefault()}>
      <div className="motion-bg" style={{ backgroundImage: `url(${LOOP[code][1]})` }} aria-hidden>
        <video src={LOOP[code][0]} poster={LOOP[code][1]} muted loop playsInline preload="auto" tabIndex={-1} ref={bgPlay} />
      </div>
      <span className="motion-pill">운동 중 · 화면이 눌려도 멈추지 않아요</span>
      <Prop code={code} reps={reps} />
      {playing ? (
        <>
          {m.counts ? (
            <>
              <div className="motion-num" aria-live="polite">{reps}</div>
              <div className="motion-left">{mm}:{ss} 남음</div>
            </>
          ) : (
            <>
              <div className="motion-num">{mm}:{ss}</div>
              <div className="motion-left">남음</div>
            </>
          )}
        </>
      ) : (
        <>
          <div className="motion-num">{settle}</div>
          <div className="motion-left">초 뒤 시작 · {m.ready}</div>
        </>
      )}
      {spoken && <div className="motion-say">🔊 "{spoken}"</div>}
      <button className="motion-hold" onPointerDown={holdStart} onPointerUp={holdEnd} onPointerLeave={holdEnd} onPointerCancel={holdEnd}>
        <i style={{ width: `${hold * 100}%` }} />길게 눌러 멈추기
      </button>
      <div className="motion-tip">1.5초 누르고 있으면 멈춰요 · 불편하면 언제든 멈춰요</div>
    </div>
  );
}
