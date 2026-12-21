// 로그인 화면 첫머리: 45~50세 여성 페르소나로 앱 흐름(결과지 → 내 위치 → 3년 그래프 → 챌린지)을 한눈에 보여 주고 가입으로 이끈다 (2026-12-21).
// 페르소나는 팀 공용 가상 인물(demoPredict PERSONAS "48세 · 이행기 초기", ai_worker/demo/personas.py와 같음). 실제 기록이 아니다.
// 숫자는 앱과 같은 계산(ldlPercentile·forecastLdl)과 같은 카드(FutureCard 예시 모드)를 쓴다. 3년 확률 숫자는 여기서 보여 주지 않는다(진단처럼 읽히지 않게).
import { FutureCard } from "./futureCard";
import { PERSONAS, STAGE_KO, ldlPercentile, percentileDisplay } from "../logic/demoPredict";
import "./todayViz.css";

const P = PERSONAS.find((p) => p.key === "p48_early_mid")!.data as { age: number; stage: "early"; ldl: number };

export function LoginIntro({ onSignup }: { onSignup: () => void }) {
  const pct = ldlPercentile(P.ldl, P.age);
  const where = pct ? percentileDisplay(pct.pct, pct.table) : null;
  const rank = where && typeof where.rank === "number" ? where.rank : null;
  return (
    <section className="intro" aria-label="WELLOOP 미리 보기">
      <div className="intro-persona">
        <div className="intro-avatar" aria-hidden="true">👩🏻</div>
        <div>
          <p className="intro-who">{P.age}세 · {STAGE_KO[P.stage]} · 가상 인물</p>
          <p className="intro-quote">“건강검진에서 LDL {P.ldl}이 나왔는데, 이게 어느 정도인지, 앞으로 어떻게 될지 궁금했어요.”</p>
        </div>
      </div>

      <ol className="intro-steps">
        <li>
          <span className="intro-no">1</span>
          <div>
            <b>검진 결과지를 올려요</b>
            <p>PDF나 사진을 올리면 숫자를 찾아 채워요. 직접 넣어도 돼요.</p>
            <div className="intro-chips"><span>📄 PDF</span><span>📷 사진</span><span>✍️ 직접 입력</span></div>
          </div>
        </li>
        <li>
          <span className="intro-no">2</span>
          <div>
            <b>같은 나이 여성 중 내 자리를 봐요</b>
            <p>{where ? `${where.label}이에요.` : "같은 나이 한국 여성 가운데 내 위치를 보여 줘요."} 정상·비정상 기준은 아니에요.</p>
            {rank != null && (
              <div className="intro-bar" aria-hidden="true">
                <span className="intro-mark" style={{ left: `${rank}%` }} />
              </div>
            )}
          </div>
        </li>
        <li>
          <span className="intro-no">3</span>
          <div>
            <b>검사일부터 3년, 흐름을 그려 봐요</b>
            <p>나이와 폐경 단계가 비슷한 사람들의 평균 흐름을 AI가 그려요(교육용).</p>
          </div>
        </li>
      </ol>
      <div className="intro-graph">
        <FutureCard age={P.age} stage={P.stage} ldl={P.ldl} example />
      </div>
      <ol className="intro-steps" start={4}>
        <li>
          <span className="intro-no">4</span>
          <div>
            <b>하루 1분 챌린지로 관리해요</b>
            <p>집에서 하는 1분 운동, 식단 확인, 금연 출석부. 실천하면 구슬이 모여요.</p>
            <div className="intro-chips"><span>🏃‍♀️ 1분 운동</span><span>🍱 식단</span><span>🚭 금연</span><span>🔮 구슬</span></div>
          </div>
        </li>
      </ol>

      <button className="primary intro-cta" onClick={onSignup}>무료로 가입하고 내 결과 보기</button>
      <p className="intro-fine">만 19세 이상 · 연구용 참고값 · 진단 아님</p>
    </section>
  );
}
