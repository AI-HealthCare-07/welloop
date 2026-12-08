import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Segmented } from "../components/ui";
import { bpSeries, records, weeklyRates } from "../mocks/data";
import { useApp } from "../state/AppState";
import type { Checkup, TgStatus } from "../types";

// 검진 결과 입력 (REQ-ASMT-008·009, 시윤님 PoC #91).
// - 사진·PDF 인식은 POST /api/v1/checkups/ocr-extract 연결 전. 인식 실패 시처럼 직접 입력으로 넘어간다.
// - 인식 결과든 직접 입력이든 확인 화면을 거친 뒤에만 저장한다. 원본 파일은 보관하지 않는다.
// - PDF 비밀번호는 요청 본문으로만 보낸다 (쿼리스트링 금지).
export function CheckupInput() {
  const nav = useNavigate();
  const { assessment, update } = useApp();
  const [step, setStep] = useState<"pick" | "imgconsent" | "pdfpw" | "form" | "confirm">("pick");
  const [note, setNote] = useState<string | null>(null);
  const [pdfPw, setPdfPw] = useState("");
  const [draft, setDraft] = useState<Checkup>(assessment.checkup ?? { ldl: null, exam_date: null, tg_status: "UNKNOWN", waist_cm: null, sbp: null });
  const num = (v: string) => (v ? Number(v) : null);

  const recognize = (kind: "photo" | "pdf") => {
    // TODO(시윤·승환): ocr-extract 응답 { ldl, exam_date, tg_status, waist_cm, sbp }로 draft 채우기
    setNote(`${kind === "photo" ? "사진" : "PDF"} 인식은 아직 연결 전이에요. 값을 직접 넣어 주세요. 올린 파일은 저장하지 않았어요.`);
    setStep("form");
  };

  if (!assessment.consent_health_data) {
    return (
      <>
        <h1>검진 결과 입력</h1>
        <div className="notice"><span>ⓘ</span><span>검사 결과를 저장하려면 건강정보 수집·이용 동의가 필요해요. 설정 › 동의 관리에서 바꿀 수 있어요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정으로 가기</button>
      </>
    );
  }

  return (
    <>
      <h1>검진 결과 입력</h1>
      {step === "pick" && (
        <>
          <p className="sub">건강검진 결과지에서 LDL 콜레스테롤·중성지방·허리둘레·혈압·검사일만 읽어요. 이름·주민번호 같은 정보는 쓰지 않아요.</p>
          <div className="choices">
            {assessment.consent_image_processing ? (
              <>
                <label className="choice upload">📷 결과지 사진 찍기·올리기
                  <input type="file" accept="image/*" capture="environment" hidden onChange={(e) => { if (e.target.files?.length) recognize("photo"); e.target.value = ""; }} />
                </label>
                <label className="choice upload">📄 결과지 PDF 올리기
                  <input type="file" accept="application/pdf" hidden onChange={(e) => { if (e.target.files?.length) setStep("pdfpw"); e.target.value = ""; }} />
                </label>
              </>
            ) : (
              <button className="choice" onClick={() => setStep("imgconsent")}>📷 결과지 사진·PDF로 넣기</button>
            )}
            <button className="choice" onClick={() => setStep("form")}>⌨ 직접 입력하기</button>
          </div>
          <div className="card" style={{ marginTop: 12 }}>
            <h2>결과지가 없나요?</h2>
            <p className="sub" style={{ margin: 0, lineHeight: 1.6 }}>
              이미 쓰고 있는 곳에서 조회하면 돼요. 검사 결과가 없어도 챌린지와 기록은 모두 쓸 수 있어요.
            </p>
            <ul className="plain" style={{ margin: "8px 0 0" }}>
              <li><b>국민건강보험공단 누리집</b> · 검진 결과 조회, PDF로 받아 올리거나 직접 입력</li>
              <li><b>건강보험25시 앱</b> · 검진 결과 조회, PDF로 받아 올리거나 직접 입력</li>
              <li><b>나의건강기록 앱</b> · 검진 결과 조회 후 값을 직접 입력 (PDF 받기는 안 돼요)</li>
            </ul>
          </div>
        </>
      )}

      {step === "imgconsent" && (
        <div className="card">
          <h2>결과지 사진·PDF 처리 동의</h2>
          <ul className="plain">
            <li>LDL 콜레스테롤·중성지방·허리둘레·혈압·검사일만 읽어요.</li>
            <li>이름·주민번호·주소 같은 정보는 쓰지 않아요. 필요한 부분만 고를 수 있어요.</li>
            <li>원본 파일은 값을 확인하거나 취소하면 바로 지우고 보관하지 않아요.</li>
          </ul>
          <p className="sub" style={{ margin: "0 0 10px" }}>동의하지 않아도 직접 입력은 쓸 수 있어요. 설정 › 동의 관리에서 철회할 수 있어요.</p>
          <div className="grid2">
            <button className="primary" onClick={() => { update("consent_image_processing", true); setStep("pick"); }}>동의하고 올리기</button>
            <button className="ghost" onClick={() => setStep("form")}>직접 입력할게요</button>
          </div>
        </div>
      )}

      {step === "pdfpw" && (
        <div className="card">
          <h2>PDF에 비밀번호가 있나요?</h2>
          <p className="sub" style={{ margin: "0 0 8px" }}>공단에서 받은 PDF는 보통 생년월일 6자리예요. 비밀번호는 파일을 여는 데만 쓰고 저장하지 않아요.</p>
          <input type="password" inputMode="numeric" value={pdfPw} onChange={(e) => setPdfPw(e.target.value)} aria-label="PDF 비밀번호" />
          <div className="grid2" style={{ marginTop: 10 }}>
            <button className="primary" onClick={() => { setPdfPw(""); recognize("pdf"); }}>읽기</button>
            <button className="ghost" onClick={() => { setPdfPw(""); recognize("pdf"); }}>비밀번호 없음</button>
          </div>
        </div>
      )}

      {step === "form" && (
        <div className="card">
          {note && <div className="notice" style={{ marginBottom: 10 }}><span>ⓘ</span><span>{note}</span></div>}
          <div className="grid2">
            <label className="field">LDL 콜레스테롤 (mg/dL)<input inputMode="numeric" value={draft.ldl ?? ""} onChange={(e) => setDraft({ ...draft, ldl: num(e.target.value) })} /></label>
            <label className="field">검사일<input type="date" value={draft.exam_date ?? ""} onChange={(e) => setDraft({ ...draft, exam_date: e.target.value || null })} /></label>
          </div>
          <p className="sub" style={{ margin: "12px 0 6px" }}>중성지방</p>
          <Segmented<TgStatus>
            options={[{ value: "LT_400", label: "400 미만" }, { value: "GE_400", label: "400 이상" }, { value: "UNKNOWN", label: "모름" }]}
            value={draft.tg_status} onChange={(v) => setDraft({ ...draft, tg_status: v })}
          />
          <div className="grid2" style={{ marginTop: 12 }}>
            <label className="field">허리둘레 (cm)<input inputMode="decimal" value={draft.waist_cm ?? ""} onChange={(e) => setDraft({ ...draft, waist_cm: num(e.target.value) })} /></label>
            <label className="field">수축기 혈압 (mmHg)<input inputMode="numeric" value={draft.sbp ?? ""} onChange={(e) => setDraft({ ...draft, sbp: num(e.target.value) })} /></label>
          </div>
          <button className="primary" style={{ width: "100%", marginTop: 12 }} onClick={() => setStep("confirm")}>확인하기</button>
        </div>
      )}

      {step === "confirm" && (
        <div className="card">
          <h2>이 값이 맞나요?</h2>
          <table className="ledger plain-table">
            <tbody>
              <tr><td>LDL 콜레스테롤</td><td>{draft.ldl != null ? `${draft.ldl} mg/dL` : "입력 안 함"}</td></tr>
              <tr><td>검사일</td><td>{draft.exam_date ?? "입력 안 함"}</td></tr>
              <tr><td>중성지방</td><td>{{ LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" }[draft.tg_status]}</td></tr>
              <tr><td>허리둘레</td><td>{draft.waist_cm != null ? `${draft.waist_cm} cm` : "입력 안 함"}</td></tr>
              <tr><td>수축기 혈압</td><td>{draft.sbp != null ? `${draft.sbp} mmHg` : "입력 안 함"}</td></tr>
            </tbody>
          </table>
          {draft.tg_status === "UNKNOWN" && <div className="notice" style={{ marginTop: 8 }}><span>ⓘ</span><span>중성지방 수치도 확인해 두면 좋아요.</span></div>}
          <div className="grid2" style={{ marginTop: 10 }}>
            <button className="primary" onClick={() => { update("checkup", draft); nav("/today"); }}>맞아요, 저장</button>
            <button className="ghost" onClick={() => setStep("form")}>고치기</button>
          </div>
        </div>
      )}
    </>
  );
}

// 건강관리 리포트 (REQ-RPT-001·002). AI 예측 결과는 넣지 않는다. 미입력은 0·정상으로 쓰지 않는다.
export function Report() {
  const { assessment } = useApp();
  const [period, setPeriod] = useState<"1M" | "3M" | "6M" | "1Y">("1Y");
  const c = assessment.checkup;
  const bp = bpSeries.filter((d) => d.sbp != null);
  const avg = (xs: number[]) => Math.round(xs.reduce((s, x) => s + x, 0) / xs.length);
  const rated = weeklyRates.filter((w) => w.rate != null);

  return (
    <>
      <h1>건강관리 리포트</h1>
      <Segmented options={[{ value: "1M", label: "1개월" }, { value: "3M", label: "3개월" }, { value: "6M", label: "6개월" }, { value: "1Y", label: "1년" }]} value={period} onChange={setPeriod} />
      <div className="notice" style={{ marginTop: 10 }}><span>ⓘ</span><span>내가 기록한 내용을 모은 의료진 상담용 참고 자료예요. 진단이나 평가가 아니에요.</span></div>
      <div className="card">
        <table className="ledger plain-table">
          <tbody>
            <tr><td>LDL 콜레스테롤</td><td>{c?.ldl != null ? `${c.ldl} mg/dL (${c.exam_date ?? "검사일 미입력"})` : "미입력"}</td></tr>
            <tr><td>중성지방</td><td>{c ? { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" }[c.tg_status] : "미입력"}</td></tr>
            <tr><td>혈압 (기록 {bp.length}일)</td><td>{bp.length ? `평균 ${avg(bp.map((d) => d.sbp!))}/${avg(bp.map((d) => d.dbp!))} mmHg` : "미입력"}</td></tr>
            <tr><td>허리둘레</td><td>{records.waist_cm} cm ({records.waist_delta > 0 ? "+" : ""}{records.waist_delta} cm)</td></tr>
            <tr><td>폐경 증상 (MRS)</td><td>{records.mrs_total} / 44</td></tr>
            <tr><td>콜레스테롤 약</td><td>{{ YES: "복용 중", NO: "복용 안 함", UNKNOWN: "모름" }[assessment.lipid_med]}</td></tr>
            <tr><td>챌린지 (기록한 주)</td><td>{rated.length}주 · 평균 {avg(rated.map((w) => w.rate!))}%</td></tr>
          </tbody>
        </table>
      </div>
      <button className="ghost" style={{ width: "100%" }} disabled title="REQ-RPT-003 P2 · TBD-024">PDF로 받기 (P2, 준비 중)</button>
    </>
  );
}
