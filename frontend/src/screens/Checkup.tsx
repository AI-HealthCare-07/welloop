import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useNavigate } from "react-router-dom";
import { PasswordInput, Segmented } from "../components/ui";
import { weeklyRates } from "../mocks/data";
import { checkBody, checkBpPair, checkExamDate, checkRange, mergeCheckup, parseNum, summarize } from "../logic/judgeInput";
import { addDays, todayKey, weekKeys } from "../logic/dates";
import { isExpired } from "../logic/judgeUser";
import { hasHistoryBefore, overallWeekRate } from "../logic/notiStreak";
import { averageBp, dayReadings } from "../logic/bpStats";
import { waistSeries } from "../logic/bodyTrends";
import { useApp } from "../state/AppState";
import type { Checkup, TgStatus } from "../types";
import { ApiNotice, useAsync } from "../components/apiNotice";
import { GuideSlides, SheetHint } from "../components/guideSlides";
import { ART, MethodBody, fileCardKeys } from "../components/checkupBig";
import { parseCheckup, postConsents, tgFromDto } from "../api/assessment";
import { ApiError, errorText } from "../api/client";
import { createReport } from "../api/engagement";
import { exportReportPdf } from "../logic/reportExport";
import type { CheckupParseField, CheckupParseResponse, ReportDetail } from "../api/types";

// TG 상태 표시는 입력·확인·리포트 모두 '미확인'으로 맞춘다 (IN-032)
const TG_LABEL: Record<TgStatus, string> = { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" };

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

/** 결과지 인식(16-1) 응답 → 입력 칸. 읽지 못한 칸은 비워 둔다(TG는 '미확인'). 저장은 사용자가 확인한 뒤에만 (REQ-ASMT-009) */
export function draftFromParse(r: CheckupParseResponse): CheckupDraft {
  const e = r.extracted;
  const str = (n: number | null) => (n != null ? String(n) : "");
  return {
    ldl: str(e.ldl_cholesterol), exam_date: e.checkup_date ?? "", tg_status: tgFromDto(e.tg_status),
    waist: str(e.waist_size), sbp: str(e.pressure_systolic), dbp: str(e.pressure_diastolic),
  };
}

const PARSE_LABEL: Record<CheckupParseField, string> = {
  checkup_date: "검사일", ldl_cholesterol: "LDL 콜레스테롤", tg_status: "중성지방",
  waist_size: "허리둘레", pressure_systolic: "수축기 혈압", pressure_diastolic: "이완기 혈압",
};

/** 마지막 글자 받침에 맞춰 은/는 */
const eunNeun = (word: string) => {
  const c = word.charCodeAt(word.length - 1) - 0xac00;
  return c >= 0 && c <= 11171 && c % 28 !== 0 ? "은" : "는";
};
const joinLabels = (keys: CheckupParseField[]) => {
  const s = keys.map((k) => PARSE_LABEL[k]).join("·");
  return `${s}${eunNeun(s)}`;
};

/**
 * 인식 결과 안내: 서버 고정 문구 + 칸별 상태.
 * - 못 읽음(not_found·invalid_value)과 결과지에 검사 안 함·해당 없음(not_performed·not_applicable)을 나눠 말한다 (#225 명석님 리뷰).
 * - 중성지방은 따로 한 줄. 서버의 tg_confirm_recommended는 TG를 못 읽었을 때(UNKNOWN) 켜지므로 같은 말을 두 번 하지 않는다 (#225 도엽님 리뷰).
 */
export function parseNote(r: CheckupParseResponse): string {
  const st = r.extraction_statuses;
  const others = (Object.keys(PARSE_LABEL) as CheckupParseField[]).filter((k) => k !== "tg_status");
  const missed = others.filter((k) => st[k] === "not_found" || st[k] === "invalid_value");
  const skipped = others.filter((k) => st[k] === "not_performed" || st[k] === "not_applicable");
  const parts = [r.notice];
  // 비워 둬도 되는 칸(허리둘레·혈압)이 필수처럼 읽히지 않게 (#228 명석님·시윤님 리뷰). 검사일은 LDL을 넣으면 확인 단계에서 따로 묻는다
  if (missed.length) parts.push(`${joinLabels(missed)} 읽지 못했어요. 결과지를 확인해 입력해 주세요. 확인할 수 없는 항목은 비워 두셔도 돼요.`);
  if (skipped.length) parts.push(`${joinLabels(skipped)} 결과지에 검사하지 않은 항목으로 나와 있어 비워 두었어요.`);
  if (st.tg_status === "not_performed" || st.tg_status === "not_applicable") {
    parts.push("중성지방은 결과지에 검사하지 않은 항목으로 나와 있어 '미확인'으로 두었어요.");
  } else if (st.tg_status !== "extracted") {
    parts.push("중성지방은 읽지 못해 '미확인'으로 두었어요. 결과지에서 400\u00a0mg/dL 미만인지 확인해 골라 주세요.");
  } else if (r.tg_confirm_recommended) {
    parts.push("중성지방이 400\u00a0mg/dL 미만인지 결과지에서 한 번 더 확인해 주세요.");
  }
  return parts.join(" ");
}

const PDF_STEPS = ["PDF 선택", "비밀번호 입력", "결과 확인", "등록"];
const PHOTO_STEPS = ["사진 찍기·고르기", "결과 확인", "등록"];

/** 결과지 파일 상한 (API 16-1). 서버·nginx에 닿기 전에 막아 큰 파일을 보내지 않는다 */
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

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

/** "결과지가 없거나 모르는 경우" 버튼: 누르면 조회 방법 화면으로 (검진 결과 넣기·초기 평가 공통) */
export function NoSheetLink({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="ck-nosheet" onClick={onClick}>
      <span className="ck-nosheet-t">결과지가 없거나 모르는 경우</span>
      <span className="ck-nosheet-d">건강검진 결과 조회하는 방법을 알려 드려요</span>
      <span className="ck-nosheet-go" aria-hidden="true">›</span>
    </button>
  );
}

/**
 * 검진 결과 넣기 첫 화면 안내 (2026-12-18). 새 검사는 최근 2년만 입력(§3.6), 검사일부터 2년 이내만 AI 예측에 사용(REQ-PRED-001, IN-033).
 * 예측 조건 미충족만으로 새 검사를 권하지 않는다(REQ-PRED-003) → "넣으면 예측을 받는다"는 약속·검사 권유 문구는 쓰지 않는다.
 */
function TwoYearNote() {
  const [open, setOpen] = useState(false);
  return (
    <div className="ck-lead-box" style={{ marginBottom: 14 }}>
      <p className="ck-lead-sub" style={{ marginTop: 0 }}>
        몇 년 전 검진까지 넣을 수 있나요?
        <button type="button" className="help-q" aria-label={`몇 년 전 검진까지 넣을 수 있는지 설명 ${open ? "닫기" : "보기"}`} aria-expanded={open} onClick={() => setOpen((v) => !v)}>?</button>
      </p>
      {open && (
        <p className="help-tip" role="note" style={{ wordBreak: "keep-all" }}>
          검진은 2년 안에 받은 것만 넣을 수 있어요.<br />AI 예측에도 2년 안의 결과만 써요.<br />2년이 지나도 건강 기록과 리포트에는 그대로 남아요.
        </p>
      )}
    </div>
  );
}

/** 직접 적기 맨 위 안내 (2026-12-17: 공통 안내 + 선택 칸 안내. 자세한 설명은 ? 를 누르면 펼침) */
export function CheckupLead() {
  const [open, setOpen] = useState(false);
  return (
    <div className="ck-lead-box">
      <p className="ck-lead" style={{ fontSize: "var(--fs-md)", margin: 0 }}>해당 <b>검진 날짜</b>의 결과지 수치만 그대로 옮겨 적어요.</p>
      <p className="ck-lead-sub">
        허리둘레·혈압은 선택이에요.
        <button type="button" className="help-q" aria-label={`허리둘레·혈압 설명 ${open ? "닫기" : "보기"}`} aria-expanded={open} onClick={() => setOpen((v) => !v)}>?</button>
      </p>
      {open && <p className="help-tip" role="note">결과지에 있을 때만 넣고, 혈압은 두 값을 함께 넣어요. 검사일에 잰 값으로 저장해요.</p>}
    </div>
  );
}

export function CheckupFields({ draft, setDraft }: { draft: CheckupDraft; setDraft: (d: CheckupDraft) => void }) {
  return (
    <>
      {/* 2026-12-17: 종이 결과지 위에서 아래 순서(검사일·허리둘레 → 혈압 → 중성지방 → LDL)로. "결과지에서 볼 칸" 그림과 같은 순서 */}
      <div className="grid2">
        <label className="field">검사일{draft.ldl.trim() ? " (필수)" : ""}<input type="date" max={todayKey()} value={draft.exam_date} onChange={(e) => setDraft({ ...draft, exam_date: e.target.value })} /></label>
        <label className="field">허리둘레 (cm)<input inputMode="decimal" value={draft.waist} onChange={(e) => setDraft({ ...draft, waist: e.target.value })} /></label>
      </div>
      {/* 검진 혈압: 선택이지만 넣으면 두 값 모두, 검사일을 측정일로 저장 (IN-064, REQ-ASMT-004) */}
      <div className="grid2" style={{ marginTop: 12 }}>
        <label className="field">수축기 혈압<input inputMode="numeric" placeholder="예: 120" value={draft.sbp} onChange={(e) => setDraft({ ...draft, sbp: e.target.value })} /></label>
        <label className="field">이완기 혈압<input inputMode="numeric" placeholder="예: 80" value={draft.dbp} onChange={(e) => setDraft({ ...draft, dbp: e.target.value })} /></label>
      </div>
      {/* 2026-12-17: "같은 날" 설명은 카드 맨 위 공통 문장(검사일과 그날 수치만)으로. 중성지방은 숫자 대신 고른다는 짧은 문구만 */}
      <div className="ck-pair" role="group" aria-label="중성지방과 LDL 콜레스테롤">
        <div className="field">
          <span>중성지방 <span className="field-note">숫자는 적지 않고, 아래에서 골라요</span></span>
          <Segmented<TgStatus>
            options={[{ value: "LT_400", label: TG_LABEL.LT_400 }, { value: "GE_400", label: TG_LABEL.GE_400 }, { value: "UNKNOWN", label: TG_LABEL.UNKNOWN }]}
            value={draft.tg_status} onChange={(v) => setDraft({ ...draft, tg_status: v })}
          />
        </div>
        <div className="grid2" style={{ marginTop: 12 }}>
          <label className="field">LDL 콜레스테롤 (mg/dL)<input inputMode="numeric" value={draft.ldl} onChange={(e) => setDraft({ ...draft, ldl: e.target.value })} /></label>
        </div>
      </div>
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
          <tr><td>중성지방</td><td>{TG_LABEL[value.tg_status]}</td></tr>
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

/** 검진 결과 저장 항목 안내 (검진 결과 넣기 화면 하단). checkup_records 저장 칸과 같게 유지한다 (SR-039, REQ-ASMT-008) */
function StoreScope() {
  return (
    <div className="ck-store" role="note">
      <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 3 4.5 6v5.5c0 4.6 3.1 8.3 7.5 9.5 4.4-1.2 7.5-4.9 7.5-9.5V6L12 3Z" />
        <path d="m8.8 12.2 2.2 2.2 4.3-4.4" />
      </svg>
      <div>
        <b>검진 결과 저장 항목 안내</b>
        <p>LDL 콜레스테롤, 중성지방(400&nbsp;mg/dL 미만 여부), 허리둘레, 혈압, 검사일만 저장해요.</p>
        <p>이름, 주민등록번호, 주소, 병원 정보는 저장하지 않아요.</p>
      </div>
    </div>
  );
}

/** 검진 결과 조회·발급·등록 안내 (REQ-ASMT-010). 초기 평가와 검진 결과 입력 화면에서 같이 쓰고, 언제든 다시 펼쳐 볼 수 있다. */
export function CheckupGuide() {
  return (
    <div className="card" style={{ marginTop: 12 }}>
      <h2>결과지가 없는 경우</h2>
      <p className="sub" style={{ margin: "0 0 8px", lineHeight: 1.6 }}>
        아래 중 편한 곳에서 조회해요. 검사 결과가 없어도 챌린지와 기록은 모두 쓸 수 있어요.
      </p>
      {/* 한 화면에 한 단계: 실제 화면 캡처 자리 + 누를 메뉴 + 큰 글씨 (내용은 data/checkupGuide.ts, 시윤님 정리 예정) */}
      <GuideSlides />
      {/* 결과지에서 볼 칸은 나의건강기록 탭에서만 접힌 상태로 보여 준다(guideSlides.tsx SheetHint) */}
      {/* "올리기가 안 될 때"는 PDF를 받는 탭(홈페이지·25시)에서만 보여 준다(guideSlides.tsx UploadHelp) */}
      <p className="sub" style={{ margin: "8px 0 0" }}>메뉴 이름은 각 서비스 사정에 따라 바뀔 수 있어요.</p>
    </div>
  );
}

type UploadResult = { draft: CheckupDraft; note: string; source: "DIRECT" | "OCR_CONFIRMED" };

/**
 * 결과지 PDF·사진 올리기 흐름 (검진 결과 넣기·초기 평가 공통, 2026-12-17).
 * - cards: "PDF 올리기 / 사진 올리기" 카드. 동의 전이면 동의 화면을 거쳐 그 자리에서 바로 파일을 고른다.
 * - panel: 동의 화면·PDF 비밀번호 단계. stage가 idle이 아니면 화면은 panel만 보여 준다.
 * - 서버 모드: PDF는 POST /api/v1/checkups/parse(16-1, #223)로 읽는다. 비밀번호 오류면 비밀번호 단계에 머물고,
 *   그 밖의 실패(사진 인식 준비 중 501 포함)는 안내와 함께 빈 칸 직접 입력으로. 고른 파일은 메모리에만 두고 끝나면 버린다.
 * - 가짜 데이터 모드: 인식 연결 전처럼 직접 입력으로 넘어간다.
 * - 동의(IMAGE_PROCESSING)는 POST /consents만 보내고 다시 불러오지(hydrate) 않는다. 초기 평가 도중 답이 지워지지 않게.
 */
export function useCheckupUpload(onResult: (r: UploadResult) => void, onDirect: () => void) {
  const { assessment, update, live } = useApp();
  const [stage, setStage] = useState<"idle" | "consent" | "pdfpw">("idle");
  const [pdfPw, setPdfPw] = useState("");
  const pdfFile = useRef<File | null>(null); // 고른 결과지. 상태·저장소에 두지 않는다
  const [parsing, setParsing] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);
  const [consentFor, setConsentFor] = useState<"pdf" | "photo">("pdf");
  const [consentErr, setConsentErr] = useState<string | null>(null);
  const consentReq = useRef<Promise<boolean> | null>(null); // 서버 모드: 저장 중인 동의. 끝나면 true(저장됨)/false(실패)로 풀리고 비워진다
  const consented = !!assessment.consent_image_processing;

  const reset = () => { setStage("idle"); setPdfPw(""); setPwError(null); setConsentErr(null); pdfFile.current = null; };
  const done = (r: UploadResult) => { reset(); onResult(r); };
  /** 읽지 못했을 때: 안내와 함께 빈 칸 직접 입력으로 (이전 값을 채워 두면 잘못 읽은 것처럼 보인다) */
  const fail = (msg: string) => done({ draft: toDraft(null), note: `${msg} 올린 파일은 저장하지 않았어요.`, source: "DIRECT" });
  const recognizeMock = (kind: "photo" | "pdf") =>
    done({ draft: toDraft(null), note: `${kind === "photo" ? "사진" : "PDF"} 인식은 아직 연결 전이에요. 값을 직접 넣어 주세요. 올린 파일은 저장하지 않았어요.`, source: "DIRECT" });
  /** 서버 모드 인식 (16-1). 비밀번호는 이 호출에만 쓰고 들고 있지 않는다 */
  const readLive = async (file: File, password?: string) => {
    if (file.size > MAX_UPLOAD_BYTES) { fail("파일 크기는 10MB 이하여야 해요. 결과지를 보고 직접 넣어 주세요."); return; }
    setParsing(true);
    setPwError(null);
    try {
      const r = await parseCheckup(file, password);
      done({ draft: draftFromParse(r), note: parseNote(r), source: "OCR_CONFIRMED" });
    } catch (e) {
      if (e instanceof ApiError && (e.code === "PDF_PASSWORD_REQUIRED" || e.code === "PDF_INVALID_PASSWORD")) {
        setPwError(e.detail); // 파일은 그대로 두고 비밀번호만 다시 받는다
        setStage("pdfpw");
        return;
      }
      // nginx 업로드 상한(413)은 JSON이 아니라서 문구를 따로 둔다
      fail(e instanceof ApiError && e.status === 413 ? "파일 크기가 너무 커요. 결과지를 보고 직접 넣어 주세요." : errorText(e));
    } finally {
      setParsing(false);
    }
  };
  /** 동의 전: 고른 방법(PDF·사진)을 기억하고 동의 화면으로 */
  const askConsent = (kind: "pdf" | "photo") => { setConsentFor(kind); setConsentErr(null); setStage("consent"); window.scrollTo(0, 0); };
  /**
   * "동의하고 … 고르기"를 누른 순간 동의를 저장한다. 파일 창은 같은 클릭으로 열린다.
   * 서버 저장이 끝나면 파일을 고르지 않고 창을 닫았어도 바로 기기 상태에 반영한다. 안 그러면 서버는 동의, 설정·방법 카드는 미동의로 어긋난다.
   * 실패도 여기서 받아 안내한다(받는 곳 없는 거부 Promise를 남기지 않는다).
   */
  const grantConsent = () => {
    if (consented || consentReq.current) return;
    setConsentErr(null);
    if (!live) { update("consent_image_processing", true); return; }
    const req = postConsents([{ type: "IMAGE_PROCESSING", agreed: true }]).then(
      () => { update("consent_image_processing", true); return true; },
      (err: unknown) => { setConsentErr(errorText(err)); return false; },
    );
    consentReq.current = req;
    void req.then(() => { if (consentReq.current === req) consentReq.current = null; });
  };
  /** 고른 파일 처리 (카드·동의 화면 공통). PDF는 비밀번호 단계로, 사진은 바로 읽기 */
  const takeFile = async (e: ChangeEvent<HTMLInputElement>, kind: "pdf" | "photo") => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    // 동의 저장이 아직 진행 중이면 기다리고, 실패했으면(안내는 grantConsent가 띄움) 파일을 넘기지 않는다
    const pending = consentReq.current;
    if (pending ? !(await pending) : !consented) return;
    if (kind === "pdf") { pdfFile.current = f; setPwError(null); setStage("pdfpw"); window.scrollTo(0, 0); return; }
    // 서버 모드: 서버가 사진 인식 준비 중(501)이면 그 안내로 직접 입력에 넘어간다
    if (live) readLive(f); else recognizeMock("photo");
  };
  const readPdf = (withPw: boolean) => {
    const pw = withPw ? pdfPw : "";
    setPdfPw("");
    if (live && pdfFile.current) readLive(pdfFile.current, pw || undefined);
    else recognizeMock("pdf");
  };

  // 사진 인식은 서버 연결 전이라 누를 수 없게만 둔다 (모양·문구는 그대로, '준비 중' 표시)
  const photoCard = (
    <div className="ck-method off" aria-disabled="true">
      <MethodBody art={ART.photo} title="결과지 사진 올리기" badge="준비 중" desc="종이 결과지를 찍거나, 찍어 둔 사진을 골라요" steps={PHOTO_STEPS} />
    </div>
  );
  const cards = consented ? (
    <>
      <label className="ck-method main" {...fileCardKeys}>
        <MethodBody art={ART.pdf} title="결과지 PDF 올리기" desc="공단에서 받은 PDF 파일을 올려요" steps={PDF_STEPS} />
        <input type="file" accept="application/pdf" hidden onChange={(e) => takeFile(e, "pdf")} />
      </label>
      {photoCard}
    </>
  ) : (
    <>
      <button className="ck-method main" onClick={() => askConsent("pdf")}>
        <MethodBody art={ART.pdf} title="결과지 PDF 올리기" desc="공단에서 받은 PDF 파일을 올려요" steps={PDF_STEPS} />
      </button>
      {photoCard}
    </>
  );

  const panel = stage === "consent" ? (
    <div className="card">
      <h2>결과지 사진·PDF 처리 동의</h2>
      <ul className="plain">
        <li>LDL 콜레스테롤·중성지방·허리둘레·혈압·검사일만 읽어요.</li>
        <li>이름·주민번호·주소 같은 정보는 쓰지 않아요. 필요한 부분만 고를 수 있어요.</li>
        <li>원본 파일은 값을 확인하거나 취소하면 바로 지우고 보관하지 않아요.</li>
      </ul>
      <p className="sub" style={{ margin: "0 0 10px" }}>동의하지 않아도 직접 입력은 쓸 수 있어요. 설정 › 동의 관리에서 철회할 수 있어요.</p>
      {consentErr && <div className="notice warn" style={{ marginBottom: 10 }} role="alert"><span>!</span><span>{consentErr}</span></div>}
      <div style={{ display: "grid", gap: 10 }}>
        {/* 이 버튼이 곧 파일 고르기: 누르면 동의를 저장하고 파일 창이 바로 열린다 (IN-005 동의는 따로, 화면은 한 번만) */}
        <label className="primary ck-consent-go" {...fileCardKeys} onClick={grantConsent}>
          {consentFor === "pdf" ? "동의하고 PDF 고르기" : "동의하고 사진 고르기"}
          <input type="file" accept={consentFor === "pdf" ? "application/pdf" : "image/*"} hidden onChange={(e) => takeFile(e, consentFor)} />
        </label>
        <button className="ghost" onClick={() => { reset(); onDirect(); }}>직접 입력할게요</button>
      </div>
      <button className="link" style={{ marginTop: 10, display: "block" }} onClick={reset}>‹ 다른 방법 고르기</button>
    </div>
  ) : stage === "pdfpw" ? (
    <div className="card">
      <h2>PDF에 비밀번호가 있나요?</h2>
      {/* 받은 곳마다 비밀번호가 다름: 건강보험25시 앱 PDF는 생년월일 6자리, 국민건강보험 홈페이지 PDF는 비밀번호 없음 */}
      <ul className="plain" style={{ margin: "0 0 6px" }}>
        <li><b>앱에서 받았다면</b> → 생년월일 6자리 입력</li>
        <li><b>홈페이지에서 받았다면</b> → '비밀번호 없음' 누르기</li>
      </ul>
      <PasswordInput inputMode="numeric" value={pdfPw} onChange={setPdfPw} aria-label="PDF 비밀번호" />
      {pwError && <div className="notice warn" style={{ marginTop: 8 }} role="alert"><span>!</span><span>{pwError}</span></div>}
      <div className="grid2" style={{ marginTop: 10 }}>
        <button className="primary" disabled={parsing} onClick={() => readPdf(true)}>{parsing ? "읽는 중이에요…" : "읽기"}</button>
        <button className="ghost" disabled={parsing} onClick={() => readPdf(false)}>비밀번호 없음</button>
      </div>
      {pwError && <button className="link" style={{ marginTop: 10 }} disabled={parsing} onClick={() => fail("PDF를 열지 못했어요. 결과지를 보고 직접 넣어 주세요.")}>결과지를 보고 직접 넣을게요 ›</button>}
      <button className="link" style={{ marginTop: 10, display: "block" }} disabled={parsing} onClick={reset}>‹ 다른 방법 고르기</button>
      {/* 저장 여부는 궁금한 사람만 펼쳐 보도록 작고 흐리게 */}
      <details className="pw-note">
        <summary>비밀번호는 저장되나요?</summary>
        <p>아니요. 파일을 여는 데만 쓰고 저장하지 않아요.</p>
      </details>
    </div>
  ) : null;

  return { stage, cards, panel, reset };
}

/** "직접 적기" 방법 카드 (검진 결과 넣기·초기 평가 공통) */
export function DirectMethodCard({ onClick }: { onClick: () => void }) {
  return (
    <button className="ck-method" onClick={onClick}>
      <MethodBody art={ART.type} title="직접 적기" desc="결과지를 보면서 숫자를 칸에 적어요" steps={["수치 입력", "결과 확인", "등록"]} />
    </button>
  );
}

// 검진 결과 입력 (REQ-ASMT-004·008·009·010, REQ-LOG-003·004, 시윤님 PoC #91).
// - 사진·PDF 올리기는 useCheckupUpload (위). 인식 값을 확인해 새로 저장하면 input_source = OCR_CONFIRMED (17번).
// - 인식 결과든 직접 입력이든 검증(§3.6)과 확인 화면을 거친 뒤에만 저장한다. 원본 파일은 보관하지 않는다.
// - 새 검사일로 저장하면 이전 검사는 이력으로 남긴다(REQ-LOG-003).
// - PDF 비밀번호는 요청 본문으로만 보낸다 (쿼리스트링 금지).
/** 초기 평가 마지막 단계에서 쓸 때 (2026-12-17: 같은 화면을 그대로 쓰고 저장·건너뛰기만 초기 평가가 맡는다) */
export type OnboardingCheckupProps = {
  onSave: (value: Checkup, confirm: boolean, source: "DIRECT" | "OCR_CONFIRMED") => void;
  onSkip: () => void;
  busy?: boolean;
  /** 방법 카드 첫 화면이 아닐 때 true. 안쪽 화면엔 자체 뒤로 가기가 있어 초기 평가의 "이전"을 숨긴다 */
  onInnerChange?: (inner: boolean) => void;
};

export function CheckupInput({ onboarding }: { onboarding?: OnboardingCheckupProps } = {}) {
  const nav = useNavigate();
  const { assessment, setAssessment, live, sv, server } = useApp();
  const req = useAsync();
  const [saved, setSaved] = useState<string | null>(null);
  const [step, setStep] = useState<"pick" | "guide" | "direct" | "form" | "confirm">("pick");
  const [note, setNote] = useState<string | null>(null);
  const [source, setSource] = useState<"DIRECT" | "OCR_CONFIRMED">("DIRECT");
  const [draft, setDraftRaw] = useState<CheckupDraft>(toDraft(null));
  const [ack, setAck] = useState(false);
  const [tried, setTried] = useState(false);
  /** 검사 기록 지우기 전 확인 중인 기록 (REQ-LOG-005 확인 절차) */
  const [delAsk, setDelAsk] = useState<number | null>(null);
  const setDraft = (d: CheckupDraft) => { setDraftRaw(d); setAck(false); };
  // 지난 기록 중 어느 하나와 검사일이 같으면 그 기록 수정 → 신규 입력 기간(최근 2년) 제한을 두지 않는다 (§3.6)
  const knownDates = [assessment.checkup, ...(assessment.checkup_history ?? [])].map((c) => c?.exam_date).filter(Boolean);
  const editDate = draft.exam_date && knownDates.includes(draft.exam_date) ? draft.exam_date : (assessment.checkup?.exam_date ?? null);
  const v = validateDraft(draft, editDate, assessment.height_cm);
  const up = useCheckupUpload(
    (r) => { setDraft(r.draft); setNote(r.note); setSource(r.source); setTried(false); setStep("form"); window.scrollTo(0, 0); },
    () => startDirect(),
  );
  const prev = assessment.checkup; // 지난(가장 최근) 검사
  // 초기 평가 다시 하기에서 보여 줄 지난 검사: 가장 최근 하나만 (2026-12-18).
  // 문진만 다시 하고 검진 값은 그대로 쓰고 싶을 때 불러오는 용도. 예전 검사는 예측·오늘 화면에 쓰이지 않아 목록에서 뺀다
  const records = prev ? [prev] : [];
  /** 검사일로부터 2년이 지났는지: 예측 판정과 같은 함수(judgeUser.isExpired, #233 도엽님 리뷰). 기록 보관·수정과는 별개 */
  const over2y = (date: string | null) => !!date && isExpired(date);
  /**
   * 직접 적기 (2026-12-18 수정)
   * - 초기 평가(다시 하기): 지난 검사가 있으면 새로 넣을지·지난 값을 고칠지 먼저 묻는다
   * - 검진 결과 수정·추가: 늘 빈 칸. 같은 검사일로 넣으면 그 기록을 고친다(서버 PATCH / mergeCheckup)
   */
  const startDirect = () => {
    setSource("DIRECT");
    setNote(null);
    setTried(false);
    if (onboarding && prev) { setStep("direct"); window.scrollTo(0, 0); return; }
    setDraft(toDraft(null));
    setStep("form");
  };
  const openForm = (rec: Checkup | null) => { setDraft(toDraft(rec)); setStep("form"); window.scrollTo(0, 0); };
  // 초기 평가: 방법 카드 첫 화면이 아니면(조회 안내·동의·PDF 비밀번호·입력 칸·확인) 알려서 아래 "이전"을 숨기게 한다 (#233 리뷰)
  const inner = step !== "pick" || up.stage !== "idle";
  const onInnerChange = onboarding?.onInnerChange;
  useEffect(() => { onInnerChange?.(inner); }, [inner, onInnerChange]);
  useEffect(() => () => onInnerChange?.(false), [onInnerChange]);

  const toConfirm = () => {
    setTried(true);
    if (v.reject.length || (v.confirm.length && !ack)) return;
    setStep("confirm");
  };
  const save = (confirm = ack) => {
    if (onboarding) return onboarding.onSave(v.value, confirm, source); // 초기 평가: 문진과 함께 저장
    if (live) {
      // POST /checkups(새 검사일) 또는 PATCH /checkups/{id}(같은 검사일). 서버 검증 문구·재확인을 그대로 보여 준다.
      req.run(async () => {
        const r = await sv.saveCheckup(v.value, confirm, source);
        if (r.safety_alert?.message) setSaved(r.safety_alert.message); // 의료기관 상담 안내(SR-014)를 먼저 보여 준다
        else nav("/today");
      });
      return;
    }
    setAssessment({
      ...assessment,
      ...mergeCheckup(assessment.checkup, assessment.checkup_history, v.value),
    });
    nav("/today");
  };

  if (!onboarding && !assessment.consent_health_data && live && server.consentStatus === "unknown") {
    // 동의 조회 실패(이전 상태 없음)는 미동의가 아니다 — 공통 안내(MainLayout)에서 다시 불러온다
    return (
      <>
        <h1>검진 결과 넣기</h1>
        <div className="notice"><span>ⓘ</span><span>건강정보 동의 상태를 확인하지 못해 검진 결과 화면을 열지 않았어요. 위 안내에서 다시 불러와 주세요.</span></div>
      </>
    );
  }
  if (!onboarding && !assessment.consent_health_data) {
    return (
      <>
        <h1>검진 결과 넣기</h1>
        <div className="notice"><span>ⓘ</span><span>검사 결과를 저장하려면 건강정보 수집·이용 동의가 필요해요. 설정 › 동의 관리에서 바꿀 수 있어요.</span></div>
        <button className="ghost" style={{ width: "100%" }} onClick={() => nav("/settings")}>설정으로 가기</button>
      </>
    );
  }

  return (
    <div className="ck-big">
      <h1>검진 결과 넣기</h1>
      {step === "pick" && up.panel}
      {step === "pick" && !up.panel && (
        <>
          {/* 2026-12-10 멘토링: 50·60대가 보기 쉽게 큰 그림 카드 + 순서대로 켜지는 단계. 흐름·저장은 그대로 */}
          <p className="ck-lead" style={{ marginBottom: 6 }}>건강검진 결과를 등록해 주세요.<br />편한 방법을 선택해 주세요.</p>
          <TwoYearNote />
          {/* 초기 평가 다시 하기: 이미 등록한 검사가 있으면 기록이 그대로 남는다는 것을 알린다 */}
          {onboarding && prev?.exam_date && (
            <div className="notice" style={{ marginBottom: 14 }}>
              <span>ⓘ</span>
              <span>
                <b>이미 등록한 검사가 있어요</b>
                <br />{prev.exam_date} 검사{prev.ldl != null ? ` · LDL ${prev.ldl} mg/dL` : ""}
                <br />새 검사가 없으면 "검사 결과 없이 평가 마치기"를 눌러도 기록은 그대로 남아요.
              </span>
            </div>
          )}
          {/* 2026-12-17: 조회 안내는 아래에 길게 두지 않고, 눌러서 따로 보는 화면으로 */}
          <NoSheetLink onClick={() => { setStep("guide"); window.scrollTo(0, 0); }} />
          <div className="ck-methods">
            {/* 2026-12-17: 동의 여부와 상관없이 같은 카드. 동의 전이면 동의 화면을 거쳐 그 자리에서 바로 파일을 고른다 */}
            {up.cards}
            <DirectMethodCard onClick={startDirect} />
          </div>
          {onboarding && (
            <>
              <button className="ghost" style={{ width: "100%", marginTop: 4 }} disabled={onboarding.busy} onClick={onboarding.onSkip}>검사 결과 없이 평가 마치기</button>
              <p className="sub" style={{ margin: "6px 2px 0" }}>없어도 평가를 마칠 수 있어요. 나중에 오늘 화면에서 넣을 수 있어요.</p>
            </>
          )}
          {/* 초기 평가에서는 기록 목록을 보여 주지 않는다 (지우기가 서버 값을 다시 불러와 아직 안 보낸 답을 덮을 수 있음) */}
          {onboarding ? null : live ? (
            server.checkupItems.length > 0 && (
              // 서버 모드: 등록한 검사 전부 (최신 포함). 잘못 넣은 기록은 지울 수 있다 (DELETE /checkups/{id}, 변경 이력은 서버가 남김)
              // 2026-12-17: 직접 적기와 띄우고, 접어 두었다가 눌러서 본다
              <details className="card ck-history">
                <summary><b>등록한 검사 기록</b> <span className="ck-history-n">{server.checkupItems.length}건</span></summary>
                {server.checkupItems.map((r) => (
                  <div key={r.record_id} className="diet-row" style={delAsk === r.record_id ? { flexWrap: "wrap" } : undefined}>
                    <div className="t">{r.checkup_date} · LDL {r.ldl_cholesterol ?? "-"} mg/dL · 중성지방 {TG_LABEL[tgFromDto(r.tg_status)]}</div>
                    {delAsk === r.record_id ? (
                      <div style={{ width: "100%", marginTop: 6 }}>
                        <div className="notice warn"><span>!</span><span>이 검사 기록을 지울까요? 지운 기록은 되돌릴 수 없고, 남은 검사 기록으로 모델 적용 조건을 다시 확인해요.</span></div>
                        <div className="grid2" style={{ marginTop: 6 }}>
                          <button className="pill on" disabled={req.busy} onClick={() => req.run(async () => { await sv.deleteCheckup(r.record_id); setDelAsk(null); })}>지우기</button>
                          <button className="pill" disabled={req.busy} onClick={() => setDelAsk(null)}>취소</button>
                        </div>
                      </div>
                    ) : (
                      <button className="link" disabled={req.busy} onClick={() => setDelAsk(r.record_id)}>지우기</button>
                    )}
                  </div>
                ))}
                <ApiNotice error={req.error} />
              </details>
            )
          ) : (assessment.checkup_history?.length ?? 0) > 0 && (
            <details className="card ck-history">
              <summary><b>이전 검사 기록</b> <span className="ck-history-n">{assessment.checkup_history!.length}건</span></summary>
              <ul className="plain" style={{ margin: "4px 0 0" }}>
                {assessment.checkup_history!.map((h) => (
                  <li key={h.exam_date ?? ""}>{h.exam_date} · LDL {h.ldl} mg/dL · 중성지방 {TG_LABEL[h.tg_status]}</li>
                ))}
              </ul>
            </details>
          )}
          <StoreScope />
        </>
      )}

      {step === "direct" && prev && (
        <>
          <button type="button" className="ck-back" onClick={() => setStep("pick")}>‹ 다른 방법 고르기</button>
          <div className="card">
            <h2>지난 검사 값이 있어요</h2>
            {/* 2026-12-18: 지난 검사는 접어 두고, 펼치면 최신순 목록. 고칠 검사를 골라 그 값이 채워진 칸으로 */}
            <details className="ck-history ck-prev">
              <summary><b>지난 검사 값 보기</b></summary>
              {records.map((r, i) => (
                <div key={`${r.exam_date ?? "none"}-${i}`} className="ck-prev-row">
                  <div className="ck-prev-t">
                    <b>{r.exam_date ?? "검사일 미입력"} 검사{over2y(r.exam_date) && <span className="ck-prev-old">2년 지남</span>}</b>
                    <span>LDL {r.ldl != null ? `${r.ldl} mg/dL` : "-"} · 중성지방 {TG_LABEL[r.tg_status]}</span>
                    {(r.waist_cm != null || (r.sbp != null && r.dbp != null)) && (
                      <span>{[r.waist_cm != null ? `허리둘레 ${r.waist_cm} cm` : null, r.sbp != null && r.dbp != null ? `혈압 ${r.sbp}/${r.dbp} mmHg` : null].filter(Boolean).join(" · ")}</span>
                    )}
                  </div>
                  <button type="button" className="ghost ck-prev-edit" onClick={() => openForm(r)} aria-label={`${r.exam_date ?? "검사일 미입력"} 검사 수정하기`}>수정하기</button>
                </div>
              ))}
              <p className="ck-prev-note">AI 예측은 가장 최근 검사로 계산해요. 검사일부터 2년이 지나면 사용하지 않아요.</p>
            </details>
            <button className="primary" style={{ width: "100%" }} onClick={() => openForm(null)}>새 검사 결과 넣기</button>
            <p className="sub" style={{ margin: "10px 2px 0" }}>새 검사는 빈 칸에서 시작해요. 지난 값을 그대로 쓰거나 고치려면 위에서 "수정하기"를 눌러요.</p>
          </div>
        </>
      )}

      {step === "guide" && (
        <>
          <button type="button" className="ck-back" onClick={() => setStep("pick")}>‹ 등록 방법 고르기</button>
          <CheckupGuide />
        </>
      )}

      {step === "form" && (
        <>
        {/* 2026-12-14: 다른 방법 고르기를 위로, 크게 */}
        <button type="button" className="ck-back" onClick={() => { setNote(null); setTried(false); setSource("DIRECT"); setStep("pick"); }}>‹ 다른 방법 고르기</button>
        <div className="card">
          {note && <div className="notice" style={{ marginBottom: 10 }}><span>ⓘ</span><span>{note}</span></div>}
          <CheckupLead />
          <SheetHint />
          <CheckupFields draft={draft} setDraft={setDraft} />
          {tried && <DraftChecks reject={v.reject} confirm={v.confirm} ack={ack} onAck={setAck} />}
          <button className="primary" style={{ width: "100%", marginTop: 12 }} onClick={toConfirm}>확인하기</button>
        </div>
        </>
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
  const { assessment, live, logs, selectedChallenges } = useApp();
  const [period, setPeriod] = useState<"1M" | "3M" | "6M" | "1Y">("1Y");
  const end = todayKey();
  const periodLabel = { "1M": "1개월", "3M": "3개월", "6M": "6개월", "1Y": "1년" }[period];
  const c = assessment.checkup;
  const avg = (xs: number[]) => Math.round(xs.reduce((s, x) => s + x, 0) / xs.length);
  // 목업도 서버 리포트처럼 기간 안에 남긴 기록으로만 채운다 (고정 예시값 미사용, 미입력은 "미입력")
  const from = addDays(end, -PERIOD_DAYS[period]);
  const days = Array.from({ length: PERIOD_DAYS[period] + 1 }, (_, i) => addDays(from, i));
  const bpDays = days.map((d) => dayReadings(logs, d)).filter((r) => r.length);
  const bpAvg = averageBp(bpDays.flat());
  const waists = waistSeries(logs, assessment).filter((m) => m.date >= from && m.date <= end);
  const waistNow = waists.length ? waists[waists.length - 1] : null;
  const waistDelta = waistNow && waists.length >= 2 ? Math.round((waistNow.v - waists[0].v) * 10) / 10 : null;
  const rated = weeklyRates(overallWeekRate(selectedChallenges, logs, weekKeys(end))).filter((w) => w.rate != null);

  // 예시 주간 달성률은 이번 주 전 기록이 있는 가짜 사용자에게만 (#198 hasHistoryBefore와 같은 기준). 새 사용자는 "기록 없음"
  const weeks = hasHistoryBefore(logs, weekKeys(end)[0]) ? rated : [];
  return (
    <div className="print-area">
      <div className="print-only print-head">
        <strong>WELLOOP 건강관리 리포트</strong>
        <span>기간 {periodLabel} ({addDays(end, -PERIOD_DAYS[period])} ~ {end}) · 출력일 {end}</span>
      </div>
      <h1 className="no-print">건강관리 리포트</h1>
      <div className="no-print">
        <Segmented options={[{ value: "1M", label: "1개월" }, { value: "3M", label: "3개월" }, { value: "6M", label: "6개월" }, { value: "1Y", label: "1년" }]} value={period} onChange={setPeriod} />
      </div>
      <div className="notice" style={{ marginTop: 10 }}><span>ⓘ</span><span>내가 기록한 내용을 모은 의료진 상담용 참고 자료예요. 진단이나 평가가 아니에요.</span></div>
      {live ? <LiveReport period={period} /> : <div className="card">
        <table className="ledger plain-table">
          <tbody>
            <tr><td>LDL 콜레스테롤</td><td>{c?.ldl != null ? `${c.ldl} mg/dL (${c.exam_date ?? "검사일 미입력"})` : "미입력"}</td></tr>
            <tr><td>중성지방</td><td>{c ? { LT_400: "400 미만", GE_400: "400 이상", UNKNOWN: "미확인" }[c.tg_status] : "미입력"}</td></tr>
            <tr><td>혈압 (기록 {bpDays.length}일)</td><td>{bpAvg ? `평균 ${Math.round(bpAvg.sbp)}/${Math.round(bpAvg.dbp)} mmHg` : "미입력"}</td></tr>
            <tr><td>허리둘레</td><td>{waistNow ? `${waistNow.v} cm${waistDelta != null ? ` (${waistDelta > 0 ? "+" : ""}${waistDelta} cm)` : ""}` : "미입력"}</td></tr>
            <tr><td>폐경 증상 (MRS)</td><td>미입력 (준비 중)</td></tr>
            <tr><td>콜레스테롤 약</td><td>{{ YES: "복용 중", NO: "복용 안 함", UNKNOWN: "모름" }[assessment.lipid_med]}</td></tr>
            <tr><td>챌린지 (기록한 주)</td><td>{weeks.length ? `${weeks.length}주 · 평균 ${avg(weeks.map((w) => w.rate!))}%` : "기록 없음"}</td></tr>
          </tbody>
        </table>
      </div>}
      <div className="no-print">
        <button className="ghost" style={{ width: "100%" }} onClick={exportReportPdf}>PDF로 받기 · 인쇄하기</button>
        <p className="sub" style={{ margin: "6px 2px 0" }}>인쇄 창이 열리면 프린터를 <b>'PDF로 저장'</b>으로 바꿔 저장해 주세요. 파일은 이 기기에만 저장돼요.</p>
      </div>
    </div>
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
