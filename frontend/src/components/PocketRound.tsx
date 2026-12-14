import { useEffect, useRef, useState } from "react";
import { createSitStandCounter, type Vec3 } from "../logic/sitStandCounter";
import "./pocketRound.css";

// 의자에 앉았다 일어나기(ACT-12) 한 판: 휴대폰은 바지 주머니에, 횟수는 소리로 (챌린지 설계서 v0.3 5.2.2).
// 순서: 5초 동안 주머니에 넣고 서기 → "운동을 시작합니다" → 1분 → 끝.
// 운동 중에는 잠금 화면으로 덮고 1.5초 길게 눌러야 멈춘다 (주머니 속 잘못 눌림 방지).
// 소리는 지금은 브라우저 음성 읽기. 서비스에서는 녹음 파일로 바꾼다 (설계서 P1).

let audio: AudioContext | null = null;
let wake: { release: () => Promise<void> } | null = null;

type MotionPermission = "granted" | "denied" | "unsupported";

/** 시작 버튼을 누른 순간(사용자 동작 안)에 불러야 한다: 아이폰 센서 권한·소리 잠금 풀기 */
export async function primePocket(): Promise<MotionPermission> {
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

/** 딱지 넘어가는 "딱" */
const slap = () => { tone(180, 0.12, "triangle", 0.5); setTimeout(() => tone(90, 0.1), 30); };

const SETTLE_SEC = 5;
const IDLE_SEC = 8;
const HOLD_MS = 1500;

type Props = {
  roundSec: number;
  /** 시작 안내 마지막 말 */
  cue: string;
  /** 시간을 다 채움 */
  onFinish: (reps: number) => void;
  /** 길게 눌러 중간에 멈춤 (판으로 세지 않는다) */
  onStop: () => void;
  /** 5초 준비가 끝날 때까지 센서 값이 하나도 없음. 주면 판을 시작하지 않고 부른다 (직접 기록으로 보내기).
   *  움직였는지 확인할 수 없는 판에 구슬을 주지 않기 위해서다 (설계서 5.2.2·6.6, #195 시윤님 리뷰) */
  onNoSensor?: () => void;
};

export function PocketRound({ roundSec, cue, onFinish, onStop, onNoSensor }: Props) {
  const [settle, setSettle] = useState(SETTLE_SEC);
  const [left, setLeft] = useState(roundSec);
  const [reps, setReps] = useState(0);
  const [flip, setFlip] = useState(false);
  const [spoken, setSpoken] = useState("");
  const [hold, setHold] = useState(0);
  const counter = useRef(createSitStandCounter());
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
      setFlip((f) => !f);
      slap();
      speak(countWord(repsRef.current));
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

  // 5초 준비: 주머니에 넣고 서기
  useEffect(() => {
    if (settle === SETTLE_SEC) speak("오 초 뒤에 시작해요. 주머니에 넣고 서 주세요");
    if (settle <= 3 && settle >= 1) speak(["", "하나", "둘", "셋"][settle]);
    if (settle === 0) {
      if (!gotMotion.current && onNoSensor) { speak("센서가 느껴지지 않아서 직접 기록으로 넘어갈게요"); onNoSensor(); return; }
      counter.current.resetStanding(); // 마지막 순간의 선 자세를 기준으로 (이후로는 직전 자세 기준)
      playingRef.current = true;
      lastRep.current = performance.now();
      tone(660, 0.15);
      speak(gotMotion.current ? `운동을 시작합니다. ${cue}` : "개발용: 센서 없이 진행해요");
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
      speak(repsRef.current ? `한 판 끝! ${countAdj(repsRef.current)} 번 하셨어요` : "한 판 끝! 수고하셨어요");
      onFinish(repsRef.current);
      return;
    }
    if (left === 30 && roundSec > 30) speak("삼십 초 남았어요");
    else if (left === 10 && roundSec > 10) speak("십 초 남았어요");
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
    <div className="pocket-lock" role="dialog" aria-label="운동 중 잠금 화면" onContextMenu={(e) => e.preventDefault()}>
      <span className="pocket-pill">운동 중 · 화면이 눌려도 멈추지 않아요</span>
      <div className={`pocket-ddakji${flip ? " flip" : ""}`} aria-hidden />
      {playing ? (
        <>
          <div className="pocket-num" aria-live="polite">{reps}</div>
          <div className="pocket-left">{mm}:{ss} 남음</div>
        </>
      ) : (
        <>
          <div className="pocket-num">{settle}</div>
          <div className="pocket-left">초 뒤 시작 · 주머니에 넣고 서 주세요</div>
        </>
      )}
      {spoken && <div className="pocket-say">🔊 "{spoken}"</div>}
      <button className="pocket-hold" onPointerDown={holdStart} onPointerUp={holdEnd} onPointerLeave={holdEnd} onPointerCancel={holdEnd}>
        <i style={{ width: `${hold * 100}%` }} />길게 눌러 멈추기
      </button>
      <div className="pocket-tip">1.5초 누르고 있으면 멈춰요 · 불편하면 언제든 멈춰요</div>
    </div>
  );
}
