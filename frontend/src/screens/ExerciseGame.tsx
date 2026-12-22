import { useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { challenges } from "../mocks/data";
import { glassDailyCap, roundsOnDay, todayMildHighBand, type Code } from "../logic/challenges";
import { todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import { BpHoldCard, pausedText } from "./ChallengePicker";
import { useActiveItem, useChallengeViews } from "../state/views";
import { HOME_EXERCISE } from "../api/challenges";
import { ApiError, errorText, type SafetyAlertLike } from "../api/client";
import { SafetyAlertNotice } from "../components/apiNotice";
import { TenMinBar } from "../components/viz3";
import { BackBar, BackToClass, BoardTitle, ChallengeStatus } from "./Challenges";
import { MotionRound, primeMotion } from "../components/MotionRound";
import type { MotionCode } from "../logic/motionCounter";
import act11Video from "../assets/videos/act11.mp4";
import act12Video from "../assets/videos/act12.mp4";
import act13Video from "../assets/videos/act13.mp4";
import act11Poster from "../assets/videos/act11-poster.jpg";
import act12Poster from "../assets/videos/act12-poster.jpg";
import act13Poster from "../assets/videos/act13-poster.jpg";

// 집 운동 센서 게임 (챌린지 설계서 v0.3 5.2.2·5.2.3).
// - 세 게임 모두 휴대폰 움직임 센서로 세고 소리로 알린다. 제자리 걷기·의자에 앉았다 일어나기는 바지 주머니,
//   앉아서 팔 들기는 손에 쥔 휴대폰(한 손이나 두 손) (5.2.2, 2026-12-14·15). 카메라 게임은 MVP에서 뺐다.
// - 달성은 1분 타이머로만 판정한다. 센 횟수는 달성률·구슬에 쓰지 않는다 (REQ-CHAL-005, REQ-GAME-004).
// - 센서 값은 기기 안에서만 쓰고 저장·전송하지 않는다.
// - 시간 압박·점프 동작 없음. 운동 중에는 길게 눌러 멈추면 바로 "통증·불편함이 있나요?"로 간다.
// - 불편을 고르면 "운동을 멈추고 쉬어요"로 보낸다. 끝낸 판이 없으면 "기록했어요"라고 하지 않는다 (와이어프레임 39, 설계서 4.3).
/** 화면 맨 위 쪽지: 손글씨 메모처럼 큰 한 줄 + 밑줄 친 두 줄 (내용은 mocks/data how와 같다) */
const howMemo: Record<MotionCode, [string, string]> = {
  "ACT-11": ["팔 흔들며 제자리 걷기", "의자 등받이를 잡아도 돼요"],
  "ACT-12": ["튼튼한 의자에 앉았다 일어나기", "무릎을 짚거나 팔걸이를 잡아도 돼요"],
  "ACT-13": ["의자에 앉아 칠판 지우듯 팔 좌우로 움직이기", "어깨 높이까지만 올려도 돼요"],
};

/** 시작 카드 (설계서 5.2.2: 휴대폰 위치·5초 준비·소리·고지·안전).
 *  2026-12-21: 예시 영상을 넣고, 영상을 안 보거나 못 트는 사람도 알 수 있게 ①② 핵심 안내는 글로도 남긴다 (#258 리뷰) */
const START: Record<MotionCode, { name: string; video: string; poster: string; lines: [string, string][] }> = {
  "ACT-11": {
    name: "연탄 부수기", video: act11Video, poster: act11Poster,
    lines: [["①", "시작을 누르고 휴대폰을 바지 주머니에 넣어요"], ["②", "5초 뒤 \"운동을 시작합니다\" 소리가 나면 걸어요"], ["🔊", "소리로 남은 시간을 안내해요"], ["🔒", "움직임 값은 저장·전송하지 않아요"], ["✋", "아프거나 어지러우면 바로 멈추고 쉬어요"]],
  },
  "ACT-12": {
    name: "딱지 치기", video: act12Video, poster: act12Poster,
    lines: [["①", "시작을 누르고 휴대폰을 바지 주머니에 넣어요"], ["②", "5초 뒤 \"운동을 시작합니다\" 소리가 나면 앉았다 일어나요"], ["🔊", "횟수와 남은 시간은 소리로 알려 줘요"], ["🔒", "움직임 값은 저장·전송하지 않아요"], ["✋", "아프거나 어지러우면 바로 멈추고 쉬어요"]],
  },
  "ACT-13": {
    name: "칠판 지우기", video: act13Video, poster: act13Poster,
    lines: [["①", "시작을 누르고 휴대폰을 손에 쥐어요"], ["②", "5초 뒤 \"운동을 시작합니다\" 소리가 나면 팔을 좌우로 크게 움직여요"], ["🔊", "횟수와 남은 시간은 소리로 알려 줘요"], ["🔒", "움직임 값은 저장·전송하지 않아요"], ["✋", "놓치지 않게 꼭 쥐고, 아프거나 어지러우면 바로 멈춰요"]],
  },
};

/** 챌린지 방법 예시 영상. 자동 재생하지 않고, 가운데 재생 버튼이나 기본 컨트롤로 튼다.
 *  preload="none": 화면을 열 때는 표지 이미지만 받고, 재생할 때 영상을 받는다 (데이터 절약) */
function HowVideo({ src, poster, name }: { src: string; poster: string; name: string }) {
  const [playing, setPlaying] = useState(false);
  const ref = useRef<HTMLVideoElement>(null);
  return (
    <div className="howvid">
      <video ref={ref} src={src} poster={poster} preload="none" playsInline controls aria-label={`${name} 방법 영상`}
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
        onEnded={(e) => { setPlaying(false); e.currentTarget.currentTime = 0; }} />
      {!playing && <button className="howvid-play" aria-label="영상 재생" onClick={() => { void ref.current?.play().catch(() => {}); }}>▶</button>}
    </div>
  );
}

/** 한 판 끝에 보여 주는 센 횟수 (게임 그림 단위, 재미용). 제자리 걷기는 세지 않는다 (설계서 5.2.2, 12/15) */
const repText: Record<MotionCode, ((n: number) => string) | null> = {
  "ACT-11": null,
  "ACT-12": (n) => `넘긴 딱지 ${n}번`,
  "ACT-13": (n) => `지운 칠판 ${n}번`,
};

function Lines({ items }: { items: [string, string][] }) {
  return <ul className="steps">{items.map(([i, t]) => <li key={t}><span aria-hidden>{i}</span>{t}</li>)}</ul>;
}

type Phase = "notice" | "manual" | "round" | "between" | "pain" | "rest" | "done";

export default function ExerciseGame() {
  const { code } = useParams<{ code: Code }>();
  const nav = useNavigate();
  const { logs, setLogs, live, sv, server } = useApp();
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
  const postExercise = (source: "TIMER" | "MANUAL", minutes: number, day = todayKey()) => {
    const ex = HOME_EXERCISE[code as keyof typeof HOME_EXERCISE];
    setApiErr(null);
    return sv.logActivity({
      log_date: day, source, exercise_type_id: ex.id, intensity: ex.intensity, minutes,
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

  // 시작 버튼을 눌러야 센서 권한·소리를 켤 수 있어서 항상 시작 카드부터
  const [phase, setPhase] = useState<Phase>("notice");
  const [reps, setReps] = useState<number | null>(null); // 센서로 센 횟수 (재미용)
  const [sensorOff, setSensorOff] = useState<"denied" | "nodata" | null>(null); // 직접 기록으로 온 이유
  const [devNoSensor, setDevNoSensor] = useState(false); // 개발용: 센서 없이 게임 화면 보기
  const [roundSec, setRoundSec] = useState(60);
  const [rounds, setRounds] = useState(0);
  const [gotMarble, setGotMarble] = useState(true);
  // 마지막 판의 저장 상태. 서버가 받은 판만 rounds에 센다. 못 한 판은 그 날짜로 다시 보낸다
  const [save, setSave] = useState<{ state: "saving" | "saved" | "failed"; day: string } | null>(null);
  const [manualMin, setManualMin] = useState("");
  const [manualSaved, setManualSaved] = useState<number | null>(null); // 직접 입력한 분

  /** POST /activity-logs (TIMER, 1판). 구슬 여부는 서버 응답으로 정한다 */
  const saveRound = (day: string) => {
    setSave({ state: "saving", day });
    postExercise("TIMER", 1, day).then((r) => {
      setRounds((n) => n + 1);
      setGotMarble((r.marbles_earned?.earned_count ?? 0) > 0);
      setSave({ state: "saved", day });
    }).catch(() => setSave({ state: "failed", day }));
  };

  /** 1분을 채운 판 하나를 기록한다 */
  const finishRound = () => {
    const day = todayKey();
    if (live) {
      saveRound(day);
      setPhase("between");
      return;
    }
    setRounds((r) => r + 1);
    setGotMarble(roundsOnDay(logs, day) < cap); // 상한에 닿아도 판은 기록하고 구슬만 멈춘다 (6.6)
    setLogs((l) => ({ ...l, rounds: { ...l.rounds, [day]: { ...l.rounds[day], [code!]: (l.rounds[day]?.[code!] ?? 0) + 1 } } }));
    setPhase("between");
  };

  /** 게임 시작: 버튼을 누른 순간 아이폰 센서 권한을 묻고 소리를 켠다 */
  const startRound = () => {
    primeMotion().then((p) => {
      if (p === "granted") { setReps(null); setDevNoSensor(false); setPhase("round"); return; }
      setSensorOff("denied"); setPhase("manual"); // 센서를 못 쓰면 직접 기록 (설계서 5.2.2)
    });
  };

  /** 응급 의심 증상: 119 안내로 보내고 운동 챌린지를 바로 멈춘다 (설계서 v0.3 4.3). 가짜 데이터 모드는 응급 화면이 제한을 건다 */
  const toEmergency = () => {
    if (live) void sv.reportEmergency("EXERCISE_LOG");
    nav("/emergency");
  };

  if (!c || !c.game || !(code! in howMemo)) return <p>챌린지를 찾을 수 없어요.</p>;
  const mc = code as MotionCode;
  if (view?.locked) {
    return (
      <div className="rpage">
        <div className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code={c.code} /></h1></div>
        {/* 응급 안내 뒤 다시 불러오기로 SAFETY_HOLD가 되어도 받은 안내는 계속 보인다 */}
        <SafetyAlertNotice alert={safetyAlert} onEmergency={() => nav("/emergency")} />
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

  const saving = save?.state === "saving";
  const unsaved = save?.state === "failed" ? save : null;
  const unsavedNotice = unsaved && (
    <>
      <div className="notice warn" role="alert" style={{ textAlign: "left" }}><span>!</span><span>마친 1판을 저장하지 못했어요. {apiErr}</span></div>
      <button className="primary" style={{ width: "100%", marginBottom: 8 }} onClick={() => saveRound(unsaved.day)}>다시 저장하기</button>
    </>
  );

  return (
    // 양은 도시락·금연 출석부와 같은 갱지 바탕
    <div className="rpage">
      <div className="titleback"><BackBar /><h1 className="dtitle"><BoardTitle code={c.code} /></h1></div>
      <div className="dnote memo">
        <b className="memolead">1분 = 한 판</b>
        {howMemo[mc].map((t) => <span key={t} className="memoline">{t}</span>)}
      </div>
      {/* 오늘 잰 혈압이 높은 혈압·일반 고혈압이면 막지 않고 한 줄만 (SR-035 세부, 설계서 v0.3 4.3 제안 4) */}
      {mildHigh && phase !== "round" && (
        <div className="notice"><span>ⓘ</span><span>오늘은 무리하지 말고 천천히 해요.</span></div>
      )}
      <SafetyAlertNotice alert={safetyAlert} onEmergency={() => nav("/emergency")} />

      {phase === "notice" && (
        <div className="card">
          <p className="howvid-cap">챌린지 방법을 영상으로 확인해요</p>
          <HowVideo key={mc} src={START[mc].video} poster={START[mc].poster} name={START[mc].name} />
          <Lines items={START[mc].lines} />
          <button className="primary" style={{ width: "100%", marginTop: 10 }} onClick={startRound}>시작하기</button>
          <button className="link" style={{ width: "100%", marginTop: 8 }} onClick={() => setPhase("manual")}>센서 없이 직접 기록하기</button>
        </div>
      )}

      {/* 개발용: 가짜 데이터 모드에서만 보인다 (#222 리뷰) */}
      {!live && (phase === "notice" || phase === "manual" || phase === "between") && (
        <label className="dev-toggle">
          <input type="checkbox" checked={roundSec === 10} onChange={(e) => setRoundSec(e.target.checked ? 10 : 60)} /> 개발용: 한 판을 10초로 줄여 보기
        </label>
      )}

      {phase === "round" && (
        <MotionRound
          code={mc}
          roundSec={roundSec}
          onFinish={(n) => { setReps(n); finishRound(); }}
          onStop={() => setPhase("pain")}
          onNoSensor={devNoSensor ? undefined : () => { setSensorOff("nodata"); setPhase("manual"); }}
        />
      )}

      {phase === "between" && (saving || unsaved) && (
        <div className="card" style={{ textAlign: "center" }}>
          <h2>{saving ? "한 판 끝! 저장하고 있어요…" : "한 판 끝! 아직 저장하지 못했어요"}</h2>
          {unsavedNotice}
          <button className="ghost" style={{ width: "100%" }} onClick={() => setPhase("pain")}>그만하기</button>
        </div>
      )}

      {phase === "between" && !saving && !unsaved && (
        <div className="card" style={{ textAlign: "center" }}>
          <div style={{ fontSize: "calc(28px * var(--ui-scale))" }}>{gotMarble ? "🔵" : "✅"}</div>
          <h2>{gotMarble ? "한 판 끝! 유리구슬 1개를 받았어요" : "한 판 끝! 오늘 구슬은 다 모았어요"}</h2>
          <p className="sub" style={{ margin: "0 0 10px" }}>
            {reps != null && repText[mc] && <>{repText[mc](reps)} (재미용, 기록에는 쓰지 않아요). </>}
            오늘 이 화면에서 {rounds}판 했어요. 오늘 구슬 {glassToday}/{cap}개
            {!gotMarble && " · 더 해도 챌린지 시간에는 들어가요"}. 판 사이에는 원하는 만큼 쉬어도 돼요.
          </p>
          <div className="grid2">
            <button className="primary" onClick={startRound}>한 판 더</button>
            <button className="ghost" onClick={() => setPhase("pain")}>그만하기</button>
          </div>
        </div>
      )}

      {phase === "manual" && (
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
          {sensorOff && <p className="sub" style={{ marginTop: 10, marginBottom: 0 }}>{sensorOff === "denied"
            ? "📱 움직임 센서를 쓸 수 없어서 직접 기록으로 왔어요. 아이폰은 Safari를 완전히 닫았다 열면 다시 물어요."
            : "📱 센서 값이 들어오지 않아서 직접 기록으로 왔어요. 기본 브라우저(Safari·Chrome)에서 다시 해 보세요."}</p>}
          {!live && <button className="link" style={{ padding: 0, marginTop: 6 }} onClick={() => { setReps(null); setDevNoSensor(true); setPhase("round"); }}>개발용: 센서 없이 게임 화면 확인하기</button>}
        </div>
      )}

      {phase === "pain" && (
        <div className="card">
          <h2>통증·불편함이 있나요?</h2>
          <div className="choices">
            <button className="choice" onClick={() => setPhase("done")}>괜찮아요</button>
            <button className="choice" onClick={() => setPhase("rest")}>조금 불편해요</button>
            <button className="choice danger" onClick={toEmergency}>가슴 통증·숨이 참·어지러움·한쪽 팔다리 힘 빠짐</button>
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
          {unsavedNotice}
          <div className="notice"><span>ⓘ</span><span>쉬어도 불편함이 계속되거나 운동할 때마다 반복되면 다음 운동 전에 의료진과 상의해 주세요.</span></div>
          <button className="ghost danger" style={{ width: "100%", marginBottom: 8 }} onClick={toEmergency}>가슴 통증·숨이 참·어지러움이 생겼어요</button>
          <button className="primary" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
        </div>
      )}

      {phase === "done" && (
        <div className="card" style={{ textAlign: "center" }}>
          <h2>{saving ? "운동을 저장하고 있어요…" : recordedText ? "오늘 운동을 기록했어요" : unsaved ? "아직 저장하지 못했어요" : "이번에는 기록할 운동이 없어요"}</h2>
          {(recordedText || !save) && <p className="sub" style={{ margin: "0 0 10px" }}>{recordedText ?? "1분을 채운 판만 챌린지에 들어가요. 다음에 다시 해 봐요."}</p>}
          {unsavedNotice}
          <button className="primary" style={{ width: "100%" }} onClick={() => nav("/challenges")}>교실로 돌아가기</button>
        </div>
      )}
      <ChallengeStatus code={c.code} />
      {/* 쉬기·끝 화면에는 이미 큰 「교실로 돌아가기」가 있다 */}
      {phase !== "rest" && phase !== "done" && <BackToClass />}
    </div>
  );
}
