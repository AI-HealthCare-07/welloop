import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PasswordInput, Segmented } from "../components/ui";
import { bpSeries, records, weeklyRates } from "../mocks/data";
import { checkBody, checkBpPair, checkExamDate, checkRange, parseNum, summarize, withHistory } from "../logic/judgeInput";
import { addDays, todayKey } from "../logic/dates";
import { useApp } from "../state/AppState";
import type { Checkup, TgStatus } from "../types";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { GuideStepper, ReadScope, ResultSheetHint, TgPath } from "../components/checkupViz";
import { ART, MethodBody, StageBar, fileCardKeys } from "../components/checkupBig";
import type { IconKey } from "../components/vizIcons";
import { tgFromDto } from "../api/assessment";
import { createReport } from "../api/engagement";
import type { ReportDetail } from "../api/types";
import { SAMPLE_SHEET, SampleSheet } from "../components/sampleSheet";

// TG 상태 표시는 입력·확인·리포트 모두 '미확인'으로 맞춘다 (IN-032)
export const TG_LABEL: Record<TgStatus, string> = { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" };

/** 입력 중인 값. 확인 전에는 문자열로만 들고 있고 저장하지 않는다 (REQ-ASMT-009, §2 '미확인 값 저장 금지'). */
export interface CheckupDraft { ldl: string; exam_date: string; tg_status: TgStatus; waist: string; sbp: string; dbp: string }

export const toDraft = (c: Checkup | null): CheckupDraft => ({
  ldl: c?.ldl != null ? String(c.ldl) : "",
  exam_date: c?.exam_date ?? "",
  tg_status: c?.tg_status ?? "UNKNOWN",
  waist: c?.waist_cm != null ? String(c.waist_cm) : "",
  sbp: c?.sbp != null ? String(c.sbp) : "",
  dbp: c?.dbp != null ? String(c.dbp) : "",
});

/** §3.6·IN-033 검증. reject가 있으면 확인 화면으로 못 간다. confirm은 사용자가 '맞아요'를 눌러야 넘어간다. */
export function validateDraft(d: CheckupDraft, prevExamDate: string | null, heightCm?: number | null) {
  const ldl = parseNum(d.ldl);
  const waist = parseNum(d.waist);
  const sbp = parseNum(d.sbp);
  const dbp = parseNum(d.dbp);
  const isNew = !d.exam_date || d.exam_date !== prevExamDate; // 기존 기록 수정에는 신규 입력 기간 제한을 두지 않는다
  const r = summarize([
    checkRange("ldl", ldl),
    checkExamDate(ldl, d.exam_date || null, isNew, sbp != null || dbp != null),
    checkRange("waist", waist),
    checkRange("sbp", sbp),
    checkRange("dbp", dbp),
    checkBpPair(sbp, dbp),
    checkBody(heightCm ?? null, null, waist),
  ]);
  const value: Checkup = { ldl, exam_date: d.exam_date || null, tg_status: d.tg_status, waist_cm: waist, sbp, dbp };
  return { ...r, value };
}

export function CheckupFields({ draft, setDraft }: { draft: CheckupDraft; setDraft: (d: CheckupDraft) => void }) {
  return (
    <>
      <div className="grid2">
        <label className="field">LDL 콜레스테롤 (mg/dL)<input inputMode="numeric" value={draft.ldl} onChange={(e) => setDraft({ ...draft, ldl: e.target.value })} /></label>
        <label className="field">검사일{draft.ldl.trim() ? " (필수)" : ""}<input type="date" max={todayKey()} value={draft.exam_date} onChange={(e) => setDraft({ ...draft, exam_date: e.target.value })} /></label>
      </div>
      <p className="sub" style={{ margin: "12px 0 6px" }}>같은 검사의 중성지방</p>
      <Segmented<TgStatus>
        options={[{ value: "LT_400", label: TG_LABEL.LT_400 }, { value: "GE_400", label: TG_LABEL.GE_400 }, { value: "UNKNOWN", label: TG_LABEL.UNKNOWN }]}
        value={draft.tg_status} onChange={(v) => setDraft({ ...draft, tg_status: v })}
      />
      {draft.ldl.trim() && <TgPath value={draft.tg_status} />}
      <div className="grid2" style={{ marginTop: 12 }}>
        <label className="field">허리둘레 (cm)<input inputMode="decimal" value={draft.waist} onChange={(e) => setDraft({ ...draft, waist: e.target.value })} /></label>
      </div>
      {/* 검진 혈압: 선택이지만 넣으면 두 값 모두, 검사일을 측정일로 저장 (IN-064, REQ-ASMT-004) */}
      <div className="grid2" style={{ marginTop: 12 }}>
        <label className="field">수축기 혈압 (위, mmHg)<input inputMode="numeric" value={draft.sbp} onChange={(e) => setDraft({ ...draft, sbp: e.target.value })} /></label>
        <label className="field">이완기 혈압 (아래, mmHg)<input inputMode="numeric" value={draft.dbp} onChange={(e) => setDraft({ ...draft, dbp: e.target.value })} /></label>
      </div>
      <p className="sub" style={{ margin: "6px 0 0" }}>혈압은 결과지에 있을 때만, 두 값을 함께 넣어요. 검사일을 잰 날로 저장해요.</p>
    </>
  );
}

/** 오류·재확인 메시지와 '확인하기' 버튼 */
export function DraftChecks({ reject, confirm, ack, onAck }: { reject: string[]; confirm: string[]; ack: boolean; onAck: (v: boolean) => void }) {
  return (
    <>
      {reject.map((m) => <div key={m} className="notice warn" style={{ marginTop: 8 }}><span>!</span><span>{m}</span></div>)}
      {reject.length === 0 && confirm.length > 0 && (
        <div className="notice" style={{ marginTop: 8, flexDirection: "column" }}>
          {confirm.map((m) => <span key={m}>{m}</span>)}
          <label style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 4 }}>
            <input type="checkbox" checked={ack} onChange={(e) => onAck(e.target.checked)} /> 값을 다시 봤고 맞아요
          </label>
        </div>
      )}
    </>
  );
}

/** 확인 화면 (REQ-ASMT-009). 직접 입력·인식 모두 이 화면을 거친 뒤에만 저장한다. */
export function CheckupConfirm({ value, onSave, onEdit }: { value: Checkup; onSave: () => void; onEdit: () => void }) {
  return (
    <div className="card">
      <h2>이 값이 맞나요?</h2>
      <table className="ledger plain-table">
        <tbody>
          <tr><td>LDL 콜레스테롤</td><td>{value.ldl != null ? `${value.ldl} mg/dL` : "입력 안 함"}</td></tr>
          <tr><td>검사일</td><td>{value.exam_date ?? "입력 안 함"}</td></tr>
          <tr><td>같은 검사의 중성지방</td><td>{TG_LABEL[value.tg_status]}</td></tr>
          <tr><td>허리둘레</td><td>{value.waist_cm != null ? `${value.waist_cm} cm` : "입력 안 함"}</td></tr>
          <tr><td>검진 혈압</td><td>{value.sbp != null && value.dbp != null ? `${value.sbp}/${value.dbp} mmHg` : "입력 안 함"}</td></tr>
        </tbody>
      </table>
      {value.ldl != null && value.tg_status === "UNKNOWN" && (
        <div className="notice" style={{ marginTop: 8 }}>
          <span>ⓘ</span>
          <span>연구용 모델 계산에는 같은 검사의 중성지방 400 미만 확인이 필요해요. 미확인이어도 저장하고 챌린지·기록은 그대로 쓸 수 있어요.</span>
        </div>
      )}
      <p className="sub" style={{ margin: "8px 0 0" }}>허리둘레·혈압은 건강 기록용이고 연구용 계산에는 쓰지 않아요.</p>
      <div className="grid2" style={{ marginTop: 10 }}>
        <button className="primary" onClick={onSave}>맞아요, 저장</button>
        <button className="ghost" onClick={onEdit}>고치기</button>
      </div>
    </div>
  );
}

/** icons: 단계마다 보여 줄 그림(components/vizIcons). 단계 문구를 바꾸면 그림도 같이 맞춘다. */
export type CheckupGuideItem = { title: string; note: string; icons: IconKey[]; steps: string[] };
const GUIDES: CheckupGuideItem[] = [
  {
    title: "국민건강보험공단 누리집",
    note: "검진 결과 조회 · PDF 받기 가능",
    icons: ["login", "menu", "pdf", "upload"],
    steps: [
      "컴퓨터나 휴대폰 브라우저로 국민건강보험공단 누리집에 들어가 본인 인증으로 로그인해요.",
      "건강검진 결과 조회 메뉴에서 등록할 검진 회차를 골라요.",
      "결과지를 PDF로 저장해요. 비밀번호가 걸려 있으면 보통 생년월일 6자리예요.",
      "WELLOOP에서 '결과지 PDF 올리기'로 올리거나, 결과지를 보며 '직접 입력하기'로 넣어요.",
    ],
  },
  {
    title: "건강보험25시 앱 (국민건강보험공단)",
    note: "검진 결과 조회 · PDF 받기 가능",
    icons: ["login", "menu", "pdf", "upload"],
    steps: [
      "건강보험25시 앱을 열고 간편인증 등으로 로그인해요.",
      "건강검진 결과 조회 메뉴에서 등록할 검진 회차를 골라요.",
      "결과지를 PDF로 내려받아요.",
      "WELLOOP에서 '결과지 PDF 올리기'로 올리거나 '직접 입력하기'로 넣어요.",
    ],
  },
  {
    title: "나의건강기록 앱 (보건복지부)",
    note: "검진 결과 조회만 · PDF 받기 안 돼요",
    icons: ["login", "menu", "look", "type"],
    steps: [
      "나의건강기록 앱을 열고 로그인해요.",
      "건강검진 이력에서 등록할 검진을 골라요.",
      "LDL 콜레스테롤(mg/dL), 중성지방, 검사일을 확인해요.",
      "WELLOOP에서 '직접 입력하기'로 확인한 값을 넣어요.",
    ],
  },
];

/** 검진 결과 조회·발급·등록 안내 (REQ-ASMT-010). 초기 평가와 검진 결과 입력 화면에서 같이 쓰고, 언제든 다시 펼쳐 볼 수 있다. */
export function CheckupGuide() {
  return (
    <div className="card" style={{ marginTop: 12 }}>
      <h2>결과지가 없나요?</h2>
      <p className="sub" style={{ margin: "0 0 8px", lineHeight: 1.6 }}>
        이미 쓰고 있는 곳에서 조회하면 돼요. 검사 결과가 없어도 챌린지와 기록은 모두 쓸 수 있어요.
      </p>
      {/* 2026-12-10 인터페이스 개선 2단계: 서비스별 접힌 글 목록 → 서비스를 고르면 단계 그림으로 보여 준다 */}
      <GuideStepper guides={GUIDES} />
      {/* 2026-12-10: 결과지에서 볼 칸은 접지 않고 그림으로 보여 준다 */}
      <p style={{ margin: "12px 0 0", fontWeight: 700, fontSize: 13 }}>결과지에서 볼 칸</p>
      <ResultSheetHint />
      <details style={{ borderTop: "1px dashed var(--line)", padding: "8px 0 0", marginTop: 8 }}>
        <summary style={{ cursor: "pointer" }}><b>올리기가 안 될 때</b></summary>
        <ul className="plain" style={{ margin: "8px 0 0" }}>
          <li>암호가 걸린 PDF는 비밀번호를 넣어야 열려요. 비밀번호는 파일을 여는 데만 쓰고 저장하지 않아요.</li>
          <li>사진·PDF로 읽은 값은 확인 화면에서 고칠 수 있고, 읽지 못하면 직접 입력으로 넘어가요.</li>
        </ul>
      </details>
      <p className="sub" style={{ margin: "8px 0 0" }}>메뉴 이름은 각 서비스 사정에 따라 바뀔 수 있어요.</p>
    </div>
  );
}

// 검진 결과 입력 (REQ-ASMT-004·008·009·010, REQ-LOG-003·004, 시윤님 PoC #91).
// - 사진·PDF 인식은 POST /api/v1/checkups/ocr-extract 연결 전. 인식 실패 시처럼 직접 입력으로 넘어간다.
// - 인식 결과든 직접 입력이든 검증(§3.6)과 확인 화면을 거친 뒤에만 저장한다. 원본 파일은 보관하지 않는다.
// - 새 검사일로 저장하면 이전 검사는 이력으로 남긴다(REQ-LOG-003).
// - PDF 비밀번호는 요청 본문으로만 보낸다 (쿼리스트링 금지).
export function CheckupInput() {
  const nav = useNavigate();
  const { assessment, update, setAssessment, live, sv, server } = useApp();
  const req = useAsync();
  const [saved, setSaved] = useState<string | null>(null);
  const [step, setStep] = useState<"pick" | "imgconsent" | "pdfpw" | "sample" | "form" | "confirm">("pick");
  const [note, setNote] = useState<string | null>(null);
  const [pdfPw, setPdfPw] = useState("");
  const [draft, setDraftRaw] = useState<CheckupDraft>(toDraft(assessment.checkup));
  const [ack, setAck] = useState(false);
  const [tried, setTried] = useState(false);
  const setDraft = (d: CheckupDraft) => { setDraftRaw(d); setAck(false); };
  const v = validateDraft(draft, assessment.checkup?.exam_date ?? null, assessment.height_cm);

  const recognize = (kind: "photo" | "pdf") => {
    // TODO(시윤·승환): ocr-extract 응답 { ldl, exam_date, tg_status, waist_cm, sbp, dbp }로 draft 채우기
    setNote(`${kind === "photo" ? "사진" : "PDF"} 인식은 아직 연결 전이에요. 값을 직접 넣어 주세요. 올린 파일은 저장하지 않았어요.`);
    setStep("form");
  };
  const toConfirm = () => {
    setTried(true);
    if (v.reject.length || (v.confirm.length && !ack)) return;
    setStep("confirm");
  };
  const save = (confirm = ack) => {
    if (live) {
      // POST /checkups(새 검사일) 또는 PATCH /checkups/{id}(같은 검사일). 서버 검증 문구·재확인을 그대로 보여 준다.
      req.run(async () => {
        const r = await sv.saveCheckup(v.value, confirm);
        if (r.safety_alert?.message) setSaved(r.safety_alert.message); // 의료기관 상담 안내(SR-014)를 먼저 보여 준다
        else nav("/today");
      });
      return;
    }
    setAssessment({
      ...assessment,
      checkup: v.value,
      checkup_history: withHistory(assessment.checkup, assessment.checkup_history, v.value),
    });
    nav("/today");
  };

  if (!assessment.consent_health_data) {
    return (
      <>
        <h1>검진 결과 넣기</h1>
        <div className="notice"><span>ⓘ</span><span>검사 결과를 저장하려면 건강정보 수집·이용 동의가 필요해요. 설정 › 동의 관리에서 바꿀 수 있어요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정으로 가기</button>
      </>
    );
  }

  // 확인 화면은 아직 저장 전이라 "값 확인", 저장을 마치면 세 칸 모두 ✓ (#171 명석님 리뷰)
  const stage: 0 | 1 | 2 | 3 = saved ? 3 : step === "confirm" || step === "form" ? 1 : 0;
  return (
    <div className="ck-big">
      <h1>검진 결과 넣기</h1>
      <StageBar at={stage} />
      {step === "pick" && (
        <>
          {/* 2026-12-10 멘토링: 50·60대가 보기 쉽게 큰 그림 카드 + 순서대로 켜지는 단계. 흐름·저장은 그대로 */}
          <p className="ck-lead">건강검진 결과지의 <b>LDL 콜레스테롤</b>과 같은 검사의 <b>중성지방</b>(400 미만인지)을 확인해 주세요. 편한 방법을 골라요.</p>
          <div className="ck-methods">
            {assessment.consent_image_processing ? (
              <>
                <label className="ck-method main" {...fileCardKeys}>
                  <MethodBody art={ART.photo} title="결과지 사진 찍기" desc="종이 결과지를 찍거나 사진을 올려요" steps={["찍기", "자동으로 읽기", "값 확인"]} />
                  <input type="file" accept="image/*" capture="environment" hidden onChange={(e) => { if (e.target.files?.length) recognize("photo"); e.target.value = ""; }} />
                </label>
                <label className="ck-method" {...fileCardKeys}>
                  <MethodBody art={ART.pdf} title="결과지 PDF 올리기" desc="공단에서 받은 PDF 파일을 올려요" steps={["PDF 고르기", "비밀번호", "자동으로 읽기", "값 확인"]} />
                  <input type="file" accept="application/pdf" hidden onChange={(e) => { if (e.target.files?.length) setStep("pdfpw"); e.target.value = ""; }} />
                </label>
              </>
            ) : (
              <button className="ck-method main" onClick={() => setStep("imgconsent")}>
                <MethodBody art={ART.photo} title="사진·PDF로 넣기" desc="결과지를 찍거나 PDF를 올리면 자동으로 읽어요" steps={["올리기", "자동으로 읽기", "값 확인"]} />
              </button>
            )}
            <button className="ck-method" onClick={() => setStep("form")}>
              <MethodBody art={ART.type} title="직접 적기" desc="결과지를 보면서 숫자를 칸에 적어요" steps={["숫자 적기", "값 확인"]} />
            </button>
            {/* 시연용: 결과지 인식 연결 전에도 흐름을 보여 준다. 가짜 데이터 모드에서만 보인다. */}
            {!live && (
              <button className="ck-method" onClick={() => setStep("sample")}>
                <MethodBody art={ART.sample} title="예시 결과지로 해 보기" badge="시연용" desc="가상 결과지로 어떻게 읽는지 미리 봐요" steps={["예시 보기", "읽은 값 채우기", "값 확인"]} />
              </button>
            )}
          </div>
          {/* 읽는 범위 칩 (결과지 처리 동의와 같은 범위, REQ-ASMT-008) */}
          <div style={{ marginTop: 14 }}><ReadScope /></div>
          <CheckupGuide />
          {live ? (
            server.checkupItems.length > 0 && (
              // 서버 모드: 등록한 검사 전부 (최신 포함). 잘못 넣은 기록은 지울 수 있다 (DELETE /checkups/{id}, 변경 이력은 서버가 남김)
              <div className="card">
                <h2>등록한 검사 기록</h2>
                {server.checkupItems.map((r) => (
                  <div key={r.record_id} className="diet-row">
                    <div className="t">{r.checkup_date} · LDL {r.ldl_cholesterol ?? "-"} mg/dL · 중성지방 {TG_LABEL[tgFromDto(r.tg_status)]}</div>
                    <button className="link" disabled={req.busy} onClick={() => req.run(() => sv.deleteCheckup(r.record_id))}>지우기</button>
                  </div>
                ))}
                <ApiNotice error={req.error} />
              </div>
            )
          ) : (assessment.checkup_history?.length ?? 0) > 0 && (
            <div className="card">
              <h2>이전 검사 기록</h2>
              <ul className="plain" style={{ margin: 0 }}>
                {assessment.checkup_history!.map((h) => (
                  <li key={h.exam_date ?? ""}>{h.exam_date} · LDL {h.ldl} mg/dL · 중성지방 {TG_LABEL[h.tg_status]}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      {step === "sample" && (
        <div className="card">
          <h2>예시 결과지로 해 보기</h2>
          <p className="sub" style={{ margin: "0 0 8px" }}>결과지를 올리면 이렇게 필요한 칸만 읽어요. 그림과 수치는 모두 가상이에요.</p>
          <SampleSheet />
          <div className="grid2" style={{ marginTop: 10 }}>
            <button className="primary" onClick={() => {
              setDraft({ ...draft, ...SAMPLE_SHEET });
              setNote("예시 결과지에서 읽은 값이에요(가상). 실제 결과지라면 여기서 값이 맞는지 확인해요.");
              setStep("form");
            }}>읽은 값 채우기</button>
            <button className="ghost" onClick={() => setStep("pick")}>돌아가기</button>
          </div>
        </div>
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
            <button className="primary" onClick={() => {
              if (live) { req.run(async () => { await sv.setConsent("IMAGE_PROCESSING", true); setStep("pick"); }); return; }
              update("consent_image_processing", true); setStep("pick");
            }}>동의하고 올리기</button>
            <button className="ghost" onClick={() => setStep("form")}>직접 입력할게요</button>
          </div>
        </div>
      )}

      {step === "pdfpw" && (
        <div className="card">
          <h2>PDF에 비밀번호가 있나요?</h2>
          <p className="sub" style={{ margin: "0 0 8px" }}>공단에서 받은 PDF는 보통 생년월일 6자리예요. 비밀번호는 파일을 여는 데만 쓰고 저장하지 않아요.</p>
          <PasswordInput inputMode="numeric" value={pdfPw} onChange={setPdfPw} aria-label="PDF 비밀번호" />
          <div className="grid2" style={{ marginTop: 10 }}>
            <button className="primary" onClick={() => { setPdfPw(""); recognize("pdf"); }}>읽기</button>
            <button className="ghost" onClick={() => { setPdfPw(""); recognize("pdf"); }}>비밀번호 없음</button>
          </div>
        </div>
      )}

      {step === "form" && (
        <div className="card">
          {note && <div className="notice" style={{ marginBottom: 10 }}><span>ⓘ</span><span>{note}</span></div>}
          <CheckupFields draft={draft} setDraft={setDraft} />
          {tried && <DraftChecks reject={v.reject} confirm={v.confirm} ack={ack} onAck={setAck} />}
          <button className="primary" style={{ width: "100%", marginTop: 12 }} onClick={toConfirm}>확인하기</button>
        </div>
      )}

      {step === "confirm" && !saved && <CheckupConfirm value={v.value} onSave={() => save()} onEdit={() => setStep("form")} />}
      {step === "confirm" && <ApiNotice error={req.error} onConfirm={() => save(true)} />}
      {saved && (
        <div className="card">
          <div className="notice warn"><span>ⓘ</span><span>{saved}</span></div>
          <button className="primary" style={{ width: "100%" }} onClick={() => nav("/today")}>저장했어요 · 오늘 화면으로</button>
        </div>
      )}
    </div>
  );
}

// 건강관리 리포트 (REQ-RPT-001·002). AI 예측 결과는 넣지 않는다. 미입력은 0·정상으로 쓰지 않는다.
export function Report() {
  const { assessment, live } = useApp();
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
      {live ? <LiveReport period={period} /> : <div className="card">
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
      </div>}
      <button className="ghost" style={{ width: "100%" }} disabled title="REQ-RPT-003 P2 · TBD-024">PDF로 받기 (P2, 준비 중)</button>
    </>
  );
}

const PERIOD_DAYS = { "1M": 30, "3M": 91, "6M": 182, "1Y": 365 } as const;

/** 서버 모드 리포트: POST /reports (기간) → 요약. 미입력 항목은 서버 unrecorded_label("미입력")로 보여 준다 (REQ-RPT-002). */
function LiveReport({ period }: { period: keyof typeof PERIOD_DAYS }) {
  const { live } = useApp();
  const req = useAsync();
  const [r, setR] = useState<ReportDetail | null>(null);
  useEffect(() => {
    if (!live) return;
    const t = todayKey();
    req.run(async () => setR(await createReport(addDays(t, -PERIOD_DAYS[period]), t)));
  }, [period]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!r) return <><ApiNotice error={req.error} />{req.busy && <p className="sub">리포트를 만드는 중…</p>}</>;
  const none = r.unrecorded_label;
  const s = r.summary;
  const lip = s.lipid_summary, bp = s.home_bp_summary, body = s.body_composition_summary, life = s.lifestyle_summary;
  const med = s.medication_summary?.lipid_lowering_med;
  return (
    <div className="card">
      <table className="ledger plain-table">
        <tbody>
          <tr><td>LDL 콜레스테롤</td><td>{lip?.ldl_cholesterol != null ? `${lip.ldl_cholesterol} mg/dL (${lip.latest_checkup_date})` : none}</td></tr>
          <tr><td>중성지방</td><td>{lip ? TG_LABEL[tgFromDto(lip.tg_status)] : none}</td></tr>
          <tr><td>혈압 (기록 {bp?.measured_days ?? 0}일)</td><td>{bp?.avg_systolic != null ? `평균 ${Math.round(bp.avg_systolic)}/${Math.round(bp.avg_diastolic ?? 0)} mmHg` : none}</td></tr>
          <tr><td>허리둘레</td><td>{body?.latest_waist_cm != null ? `${body.latest_waist_cm} cm${body.waist_change_cm != null ? ` (${body.waist_change_cm > 0 ? "+" : ""}${body.waist_change_cm} cm)` : ""}` : none}</td></tr>
          <tr><td>폐경 증상 (MRS)</td><td>{none} (준비 중)</td></tr>
          <tr><td>콜레스테롤 약</td><td>{med ? { YES: "복용 중", NO: "복용 안 함", UNKNOWN: "모름" }[med] : none}</td></tr>
          <tr><td>챌린지 (기록한 주)</td><td>{life?.avg_weekly_challenge_rate != null ? `${life.rated_weeks}주 · 평균 ${Math.round(life.avg_weekly_challenge_rate)}%` : none}</td></tr>
        </tbody>
      </table>
      <p className="sub" style={{ margin: "8px 0 0" }}>{r.disclaimer}</p>
    </div>
  );
}
