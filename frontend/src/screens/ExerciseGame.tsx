import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { challenges } from "../mocks/data";
import { glassDailyCap, roundsOnDay, todayMildHighBand, type Code } from "../logic/challenges";
import { todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import { ChalkErase } from "../components/ChalkErase";
import { BpHoldCard, pausedText } from "./ChallengePicker";
import { useActiveItem, useChallengeViews } from "../state/views";
import { HOME_EXERCISE } from "../api/challenges";
import { ApiError, errorText, type SafetyAlertLike } from "../api/client";
import { SafetyAlertNotice } from "../components/apiNotice";
import { TenMinBar } from "../components/viz3";
import { BackBar, BackToClass, BoardTitle, ChallengeStatus } from "./Challenges";
import { PocketRound, primePocket } from "../components/PocketRound";

// 집 운동 카메라 게임 (챌린지 설계서 v0.3 5.2.2·5.2.3).
// - 의자에 앉았다 일어나기(ACT-12)는 카메라 대신 주머니 속 휴대폰 움직임 센서로 세고 소리로 알린다 (5.2.2, 2026-12-14).
// - 달성은 1분 타이머로만 판정한다. 카메라 횟수·점수는 달성률·구슬에 쓰지 않는다 (REQ-CHAL-005, REQ-GAME-004).
// - 영상은 기기 안에서만 보여 주고 저장·전송하지 않는다. 자세 인식(MediaPipe Pose 등)은 TODO.
// - 시간 압박·점프 동작 없음. "통증·불편함이 있어요" 버튼은 항상 보인다.
// - 불편을 고르면 "운동을 멈추고 쉬어요"로 보낸다. 끝낸 판이 없으면 "기록했어요"라고 하지 않는다 (와이어프레임 39, 설계서 4.3).
/** 화면 맨 위 쪽지: 손글씨 메모처럼 큰 한 줄 + 밑줄 친 두 줄 (내용은 mocks/data how와 같다) */
const howMemo: Record<string, [string, string]> = {
  "ACT-11": ["팔 흔들며 제자리 걷기", "의자 등받이를 잡아도 돼요"],
  "ACT-12": ["튼튼한 의자에 앉았다 일어나기", "무릎을 짚거나 팔걸이를 잡아도 돼요"],
  "ACT-13": ["의자에 앉아 팔 올렸다 내리기", "팔 움직임이 불편해도 할 수 있어요"],
};

function Lines({ items }: { items: [string, string][] }) {
  return <ul className="steps">{items.map(([i, t]) => <li key={t}><span aria-hidden>{i}</span>{t}</li>)}</ul>;
}

type Phase = "notice" | "camera" | "nocamera" | "countdown" | "playing" | "pocket" | "between" | "pain" | "rest" | "done";

export default function ExerciseGame() {
  const { code } = useParams<{ code: Code }>();
  const nav = useNavigate();
  const { cameraNoticeSeen, markCameraNotice, logs, setLogs, live, sv, server } = useApp();
  const c = challenges.find((x) => x.code === code);
  const view = useChallengeViews().find((v) => v.code === code);
  const active = useActiveItem(code as Code);
  const mildHigh = todayMildHighBand(logs, todayKey());
  // 서버 모드: 오늘 유리구슬 수·상한은 POST /activity-logs 응답(marbles_earned)과 GET /marbles 에서
  const [liveGlass, setLiveGlass] = useState<{ count: number; limit: number } | null>(null);
  const [apiErr, setApiErr] = useState<string | null>(null);
  // 서버 safety_alert (SR-033·035): 응답·400 본문에 오면 진행 단계와 관계없이 맨 위에 바로 보여 준다
  const [safetyAlert, setSafetyAlert] = useState<SafetyAlertLike | null>(null);
  const cap = liveGlass?.limit ?? server.marbles?.today_glass_status.daily_limit ?? glassDailyCap();
  const glassToday = live ? (liveGlass?.count ?? server.marbles?.today_glass_status.earned_today ?? 0) : Math.min(roundsOnDay(logs, todayKey()), cap);
  /** 서버 모드 운동 기록. TIMER는 끝낸 판(1판=1분), MANUAL은 직접 입력 분. 강도는 종목 기본값 */
  const postExercise = (source: "TIMER" | "MANUAL", minutes: number) => {
    const ex = HOME_EXERCISE[code as keyof typeof HOME_EXERCISE];
    setApiErr(null);
    return sv.logActivity({
      log_date: todayKey(), source, exercise_type_id: ex.id, intensity: ex.intensity, minutes,
      ...(source === "TIMER" ? { rounds: minutes } : {}),
      user_challenge_id: active?.user_challenge_id ?? null,
    }).then((r) => {
      if (r.safety_alert) setSafetyAlert(r.safety_alert);
      const m = r.marbles_earned;
      if (m?.today_glass_count != null) setLiveGlass({ count: m.today_glass_count, limit: m.today_glass_limit ?? cap });
      return r;
    }).catch((e) => {
      if (e instanceof ApiError && e.safetyAlert) setSafetyAlert(e.safetyAlert);
      setApiErr(errorText(e));
      throw e;
    });
  };

  const pocket = code === "ACT-12"; // 주머니 센서 게임
  // 주머니 게임은 시작 버튼을 눌러야 센서 권한·소리를 켤 수 있어서 항상 시작 카드부터
  const [phase, setPhase] = useState<Phase>(pocket || !cameraNoticeSeen ? "notice" : "camera");
  const [reps, setReps] = useState<number | null>(null); // 주머니 게임에서 센 횟수 (재미용)
  const [sensorOff, setSensorOff] = useState<"denied" | "nodata" | null>(null); // 직접 기록으로 온 이유
  const [devNoSensor, setDevNoSensor] = useState(false); // 개발용: 센서 없이 게임 화면 보기
  const [roundSec, setRoundSec] = useState(60);
  const [left, setLeft] = useState(60);
  const [count, setCount] = useState(3);
  const [rounds, setRounds] = useState(0);
  const [gotMarble, setGotMarble] = useState(true);
  const [manualMin, setManualMin] = useState("");
  const [manualSaved, setManualSaved] = useState<number | null>(null); // 직접 입력한 분
  const [stream, setStream] = useState<MediaStream | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);

  /** 1분을 채운 판 하나를 기록한다 (카메라·주머니 게임 공통) */
  const finishRound = () => {
    setRounds((r) => r + 1);
    const day = todayKey();
    if (live) {
      // POST /activity-logs (TIMER, 1판). 구슬 여부는 서버 응답으로 정한다.
      postExercise("TIMER", 1).then((r) => setGotMarble((r.marbles_earned?.earned_count ?? 0) > 0)).catch(() => setGotMarble(false));
      setPhase("between");
      return;
    }
    setGotMarble(roundsOnDay(logs, day) < cap); // 상한에 닿아도 판은 기록하고 구슬만 멈춘다 (6.6)
    setLogs((l) => ({ ...l, rounds: { ...l.rounds, [day]: { ...l.rounds[day], [code!]: (l.rounds[day]?.[code!] ?? 0) + 1 } } }));
    setPhase("between");
  };

  /** 주머니 게임 시작: 버튼을 누른 순간 아이폰 센서 권한을 묻고 소리를 켠다 */
  const startPocket = () => {
    primePocket().then((p) => {
      if (p === "granted") { setReps(null); setDevNoSensor(false); setPhase("pocket"); return; }
      setSensorOff("denied"); setPhase("nocamera"); // 센서를 못 쓰면 직접 기록 (설계서 5.2.2)
    });
  };

  const stopCamera = () => { streamRef.current?.getTracks().forEach((t) => t.stop()); streamRef.current = null; };
  useEffect(() => stopCamera, []);

  // 카메라 켜기
  useEffect(() => {
    if (phase !== "camera") return;
    if (!navigator.mediaDevices?.getUserMedia) { setPhase("nocamera"); return; }
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "user" }, audio: false })
      .then((s) => { streamRef.current = s; setStream(s); if (videoRef.current) videoRef.current.srcObject = s; setPhase("countdown"); })
      .catch(() => setPhase("nocamera"));
  }, [phase]);

  useEffect(() => { if (videoRef.current && streamRef.current) videoRef.current.srcObject = streamRef.current; });

  // 카운트다운 → 1분 한 판
  useEffect(() => {
    if (phase === "countdown") {
      if (count === 0) { setLeft(roundSec); setPhase("playing"); return; }
      const t = setTimeout(() => setCount(count - 1), 1000);
      return () => clearTimeout(t);
    }
    if (phase === "playing") {
      if (left === 0) { finishRound(); return; }
      const t = setTimeout(() => setLeft(left - 1), 1000);
      return () => clearTimeout(t);
    }
  }, [phase, count, left]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!c || !c.game) return <p>챌린지를 찾을 수 없어요.</p>;
  if (view?.locked) {
    return (
      <div className="rpage">
        <div className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code={c.code} /></h1></div>
        {/* 응급 안내 뒤 다시 불러오기로 SAFETY_HOLD가 되어도 받은 안내는 계속 보인다 */}
        <SafetyAlertNotice alert={safetyAlert} onEmergency={() => { stopCamera(); nav("/emergency"); }} />
        <div className="notice warn"><span>🔒</span><span>{view.locked}. {pausedText(view)}</span></div>
        {view.lockKind === "BP" && <BpHoldCard />}
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
      </div>
    );
  }

  // 끝낸 판이나 직접 입력이 있을 때만 "기록했어요"라고 말한다
  const recordedText = rounds
    ? `끝낸 ${rounds}판 · ${rounds}분은 이번 주 챌린지에 들어갔어요.`
    : manualSaved == null ? null
    : manualSaved >= 10 ? "입력한 운동은 이번 주 챌린지에 들어갔어요." : "입력한 운동을 기록했어요. 10분 미만이라 챌린지 시간에는 들어가지 않아요.";

  const painButton = (
    <button className="ghost danger" onClick={() => { stopCamera(); setPhase("pain"); }}>통증·불편함이 있어요</button>
  );

  return (
    // 양은 도시락·금연 출석부와 같은 갱지 바탕
    <div className="rpage">
      <div className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code={c.code} /></h1></div>
      {howMemo[c.code] ? (
        <div className="dnote memo">
          <b className="memolead">1분 = 한 판</b>
          {howMemo[c.code].map((t) => <span key={t} className="memoline">{t}</span>)}
        </div>
      ) : <p className="dnote">{c.how}</p>}
      {/* 오늘 잰 혈압이 높은 혈압·일반 고혈압이면 막지 않고 한 줄만 (SR-035 세부, 설계서 v0.3 4.3 제안 4) */}
      {mildHigh && phase !== "playing" && (
        <div className="notice"><span>ⓘ</span><span>오늘은 무리하지 말고 천천히 해요.</span></div>
      )}
      <SafetyAlertNotice alert={safetyAlert} onEmergency={() => { stopCamera(); nav("/emergency"); }} />

      {phase === "notice" && pocket && (
        <div className="card">
          <h2>📱 주머니에 넣고 한 판</h2>
          <Lines items={[["①", "시작을 누르고 휴대폰을 바지 앞주머니에"], ["②", "5초 뒤 \"운동을 시작합니다\" 소리가 나면 시작"], ["🔊", "횟수와 남은 시간은 소리로 알려 줘요"], ["🔒", "움직임 값은 저장·전송하지 않아요"], ["✋", "아프거나 어지러우면 바로 멈추고 쉬어요"]]} />
          <button className="primary" style={{ width: "100%", marginTop: 10 }} onClick={startPocket}>시작하기</button>
          <button className="link" style={{ width: "100%", marginTop: 8 }} onClick={() => setPhase("nocamera")}>센서 없이 직접 기록하기</button>
        </div>
      )}
      {phase === "notice" && !pocket && (
        <div className="card">
          <h2>📷 카메라 켜고 한 판</h2>
          <Lines items={[["🔒", "영상은 저장·전송하지 않아요"], ["⏱", "1분을 채우면 한 판 인정"], ["✋", "힘들면 언제든 멈춰요"]]} />
          <button className="primary" style={{ width: "100%", marginTop: 10 }} onClick={() => { markCameraNotice(); setPhase("camera"); }}>카메라 켜기</button>
          <button className="link" style={{ width: "100%", marginTop: 8 }} onClick={() => { markCameraNotice(); setPhase("nocamera"); }}>카메라 없이 직접 기록하기</button>
        </div>
      )}

      {code === "ACT-13" && (phase === "countdown" || phase === "playing" || phase === "between") ? (
        <div className="game-stage">
          <ChalkErase stream={stream} running={phase === "playing"} roundKey={rounds} />
          {phase === "countdown" && <div className="game-center big">{count || "시작"}</div>}
          {phase === "playing" && <div className="game-timer">{left}초</div>}
        </div>
      ) : !pocket && (phase === "camera" || phase === "countdown" || phase === "playing" || phase === "between") && (
        <div className="game-stage">
          <video ref={videoRef} autoPlay playsInline muted className="mirror" />
          <div className="silhouette">{c.game.posture === "SEATED" ? "🪑 의자에 앉아 화면 안에 상체가 보이게" : "🧍 몸 전체가 화면에 보이게"}</div>
          <div className="game-prop">{c.game.prop.repeat(phase === "playing" ? Math.max(1, Math.ceil(left / 12)) : 5)}</div>
          {phase === "camera" && <div className="game-center">카메라를 켜는 중…</div>}
          {phase === "countdown" && <div className="game-center big">{count || "시작"}</div>}
          {phase === "playing" && <div className="game-timer">{left}초</div>}
        </div>
      )}

      {(phase === "notice" || phase === "nocamera" || phase === "countdown" || phase === "between") && (
        <label className="dev-toggle">
          <input type="checkbox" checked={roundSec === 10} onChange={(e) => setRoundSec(e.target.checked ? 10 : 60)} /> 개발용: 한 판을 10초로 줄여 보기
        </label>
      )}

      {phase === "playing" && <div className="choices">{painButton}</div>}

      {phase === "pocket" && (
        <PocketRound
          roundSec={roundSec}
          cue="의자에 앉았다 일어나세요"
          onFinish={(n) => { setReps(n); finishRound(); }}
          onStop={() => setPhase("pain")}
          onNoSensor={devNoSensor ? undefined : () => { setSensorOff("nodata"); setPhase("nocamera"); }}
        />
      )}

      {phase === "between" && (
        <div className="card" style={{ textAlign: "center" }}>
          <div style={{ fontSize: "calc(28px * var(--ui-scale))" }}>{gotMarble ? "🔵" : "✅"}</div>
          <h2>{gotMarble ? "한 판 끝! 유리구슬 1개를 받았어요" : "한 판 끝! 오늘 구슬은 다 모았어요"}</h2>
          <p className="sub" style={{ margin: "0 0 10px" }}>
            {pocket && reps != null && <>넘긴 딱지 {reps}번 (재미용, 기록에는 쓰지 않아요). </>}
            오늘 이 화면에서 {rounds}판 했어요. 오늘 구슬 {glassToday}/{cap}개
            {!gotMarble && " · 더 해도 챌린지 시간에는 들어가요"}. 판 사이에는 원하는 만큼 쉬어도 돼요.
          </p>
          {apiErr && <div className="notice warn"><span>!</span><span>{apiErr}</span></div>}
          <div className="grid2">
            <button className="primary" onClick={() => { if (pocket) startPocket(); else { setCount(3); setPhase("countdown"); } }}>한 판 더</button>
            <button className="ghost" onClick={() => { stopCamera(); setPhase("pain"); }}>그만하기</button>
          </div>
        </div>
      )}

      {phase === "nocamera" && (
        <div className="card">
          <h2>✍️ 직접 기록하기</h2>
          <Lines items={[["⏱", "운동한 시간을 적어요"], ["✅", "10분 이상만 챌린지에 들어가요"], ["⚪", "직접 기록은 구슬이 없어요"]]} />
          <label className="field" style={{ marginTop: 10 }}>운동한 시간 (분)
            <input inputMode="numeric" value={manualMin} onChange={(e) => setManualMin(e.target.value.replace(/\D/g, ""))} placeholder="예: 20" />
          </label>
          {code === "ACT-11" && <TenMinBar minutes={Number(manualMin || 0)} />}
          <button
            className="primary" style={{ width: "100%", marginTop: 10 }} disabled={!manualMin}
            onClick={() => {
              if (live) { postExercise("MANUAL", Number(manualMin)).then(() => { setManualSaved(Number(manualMin)); setPhase("pain"); }).catch(() => {}); return; }
              const day = todayKey();
              const kind = code === "ACT-11" ? "AEROBIC" : code === "ACT-12" ? "STRENGTH" : "SEATED";
              setLogs((l) => ({ ...l, manualExercise: { ...l.manualExercise, [day]: [...(l.manualExercise[day] ?? []), { kind, minutes: Number(manualMin) }] } }));
              setManualSaved(Number(manualMin));
              setPhase("pain");
            }}
          >기록하기</button>
          {apiErr && <div className="notice warn" style={{ marginTop: 8 }}><span>!</span><span>{apiErr}</span></div>}
          {pocket ? (
            <>
              {sensorOff && <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>{sensorOff === "denied"
                ? "📱 움직임 센서를 쓸 수 없어서 직접 기록으로 왔어요. 아이폰은 Safari를 완전히 닫았다 열면 다시 물어요."
                : "📱 센서 값이 들어오지 않아서 직접 기록으로 왔어요. 기본 브라우저(Safari·Chrome)에서 다시 해 보세요."}</p>}
              {!live && <button className="link" style={{ padding: 0, marginTop: 6 }} onClick={() => { setReps(null); setDevNoSensor(true); setPhase("pocket"); }}>개발용: 센서 없이 게임 화면 확인하기</button>}
            </>
          ) : (
            <>
              <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>💬 카카오톡에서 열면 카메라가 안 켜져요 → 기본 브라우저로 열어 주세요</p>
              <button className="link" style={{ padding: 0, marginTop: 6 }} onClick={() => { setCount(3); setPhase("countdown"); }}>개발용: 카메라 없이 게임 화면 확인하기</button>
            </>
          )}
        </div>
      )}

      {phase === "pain" && (
        <div className="card">
          <h2>통증·불편함이 있나요?</h2>
          <div className="choices">
            <button className="choice" onClick={() => setPhase("done")}>괜찮아요</button>
            <button className="choice" onClick={() => setPhase("rest")}>조금 불편해요</button>
            <button className="choice danger" onClick={() => nav("/emergency")}>가슴 통증·숨이 참·어지러움·한쪽 팔다리 힘 빠짐</button>
          </div>
        </div>
      )}

      {phase === "rest" && (
        <div className="card">
          <h2>운동을 멈추고 쉬어요</h2>
          <p className="sub" style={{ margin: "0 0 8px", lineHeight: 1.6 }}>
            편한 자세로 앉아 천천히 숨을 고르세요. 오늘은 더 하지 않아도 괜찮아요.
            {recordedText && <><br />{recordedText}</>}
          </p>
          <div className="notice"><span>ⓘ</span><span>쉬어도 불편함이 계속되거나 운동할 때마다 반복되면 다음 운동 전에 의료진과 상의해 주세요.</span></div>
          <button className="ghost danger" style={{ width: "100%", marginBottom: 8 }} onClick={() => nav("/emergency")}>가슴 통증·숨이 참·어지러움이 생겼어요</button>
          <button className="primary" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
        </div>
      )}

      {phase === "done" && (
        <div className="card" style={{ textAlign: "center" }}>
          <h2>{recordedText ? "오늘 운동을 기록했어요" : "이번에는 기록할 운동이 없어요"}</h2>
          <p className="sub" style={{ margin: "0 0 10px" }}>{recordedText ?? "1분을 채운 판만 챌린지에 들어가요. 다음에 다시 해 봐요."}</p>
          <button className="primary" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
        </div>
      )}
      <ChallengeStatus code={c.code} />
      {/* 쉬기·끝 화면에는 이미 큰 「교실로 돌아가기」가 있다 */}
      {phase !== "rest" && phase !== "done" && <BackToClass />}
    </div>
  );
}
