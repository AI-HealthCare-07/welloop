// FastAPI 백엔드 HTTP 클라이언트 (API 명세서 v0.2, 백엔드 PR #137).
// - VITE_USE_MOCK=false 일 때만 실제로 호출한다. 기본값(mock)은 서버 없이 localStorage 가짜 데이터로 돈다.
// - 기본 경로 /api/v1. 개발 서버(vite)는 /api 를 localhost:8000 으로 프록시한다.
// - 로그인으로 받은 access token은 메모리 + localStorage에 두고 Authorization: Bearer 로 보낸다.
// - refresh token은 서버가 httpOnly 쿠키(refresh_token)로 준다. 401이면 GET /auth/token/refresh 를 한 번만 시도한다.
// - 오류 본문은 항상 {"detail": "한국어 문구", "code": "코드", ...추가 필드} (app/core/errors.py).

export const USE_MOCK = import.meta.env.VITE_USE_MOCK !== "false";

const BASE = "/api/v1";
const TOKEN_KEY = "welloop-access-token";

let accessToken: string | null = null;
try { accessToken = localStorage.getItem(TOKEN_KEY); } catch { /* 저장소를 못 쓰면 메모리만 */ }

export function getToken(): string | null { return accessToken; }

export function setToken(t: string | null) {
  accessToken = t;
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  } catch { /* 무시 */ }
}

/** 서버 오류. detail은 화면에 그대로 보여 줄 한국어 문구, extra는 fields·warnings·safety_alert 같은 추가 필드. */
export class ApiError extends Error {
  status: number;
  code: string;
  detail: string;
  extra: Record<string, unknown>;
  constructor(status: number, code: string, detail: string, extra: Record<string, unknown> = {}) {
    super(detail);
    this.status = status;
    this.code = code;
    this.detail = detail;
    this.extra = extra;
  }
  /** 오타 재확인 구간 → 사용자가 확인하면 confirm 플래그를 켜고 다시 보낸다 */
  get needsConfirm() { return this.code === "CONFIRM_REQUIRED"; }
  /** OCR·사진 인식·수면·MRS·PDF 등 서버가 아직 준비 중 */
  get notReady() { return this.status === 501; }
  /** 생년월일 정정으로 미성년 확인된 제한 계정 (REQ-AUTH-004). 개인 기능은 403 USER_RESTRICTED */
  get restricted() { return this.status === 403 && this.code === "USER_RESTRICTED"; }
  /** 입력이 거부돼도(400) 응급 의심이면 서버가 함께 주는 안전 안내 (SR-035) */
  get safetyAlert(): SafetyAlertLike | null {
    const a = this.extra.safety_alert;
    return a && typeof a === "object" ? (a as SafetyAlertLike) : null;
  }
}

/** 혈압·운동 기록 응답과 400 오류 본문에 공통으로 오는 안전 안내 모양 */
export interface SafetyAlertLike { alert_type: string; title?: string | null; message?: string | null; guidance?: string[] }

/** 로그인이 풀렸을 때(갱신 실패) 상태 쪽에서 로그아웃 처리하도록 알린다 */
let onAuthLost: (() => void) | null = null;
export function setOnAuthLost(fn: (() => void) | null) { onAuthLost = fn; }

/** 403 USER_RESTRICTED를 받으면 상태 쪽에서 내 정보(users/me)를 다시 불러와 제한 화면으로 바꾸도록 알린다 */
let onRestricted: ((e: ApiError) => void) | null = null;
export function setOnRestricted(fn: ((e: ApiError) => void) | null) { onRestricted = fn; }

const FIELD_HINT: Record<string, string> = {
  password: "비밀번호는 8자 이상이고 대문자·소문자·숫자·특수문자를 하나씩 넣어 주세요.",
  email: "이메일 주소를 확인해 주세요.",
  birth_date: "생년월일을 확인해 주세요.",
};

async function toError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try { body = await res.json(); } catch { /* 본문 없음 */ }
  if (body && typeof body === "object") {
    const { detail, code, ...extra } = body as Record<string, unknown>;
    const detailObj = detail && typeof detail === "object" ? (detail as Record<string, unknown>) : null; // 501 일부 응답은 detail이 객체
    const msg0 = typeof detail === "string" ? detail : detailObj && "message" in detailObj ? String(detailObj.message) : "요청을 처리하지 못했어요. 잠시 뒤 다시 해 주세요.";
    const c = typeof code === "string" ? code : detailObj && "code" in detailObj ? String(detailObj.code) : `HTTP_${res.status}`;
    // 형식 오류(400 VALIDATION_ERROR)는 서버가 일반 문구만 주므로 필드별 안내를 덧붙인다
    const fields = Array.isArray(extra.fields) ? (extra.fields as string[]) : [];
    const hints = fields.map((f) => FIELD_HINT[f]).filter(Boolean);
    const msg = c === "VALIDATION_ERROR" && hints.length ? `${msg0} ${hints.join(" ")}` : msg0;
    return new ApiError(res.status, c, msg, extra);
  }
  return new ApiError(res.status, `HTTP_${res.status}`, res.status >= 500 ? "서버에 연결하지 못했어요. 잠시 뒤 다시 해 주세요." : "요청을 처리하지 못했어요.");
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${BASE}/auth/token/refresh`, { method: "GET", credentials: "include" });
        if (!res.ok) return false;
        const j = (await res.json()) as { access_token: string };
        setToken(j.access_token);
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => { refreshing = null; }, 0);
      }
    })();
  }
  return refreshing;
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
type Query = Record<string, string | number | boolean | null | undefined>;

/**
 * passwordCheck: 본문의 비밀번호를 서버가 확인하는 요청(회원 탈퇴). 서버는 비밀번호 불일치도 401로 주므로,
 * 토큰 갱신이 성공했는데도 401이면 로그아웃시키지 않고 서버 문구(비밀번호 확인 등)를 그대로 오류로 돌려준다.
 */
export async function request<T>(method: Method, path: string, opts: { body?: unknown; query?: Query; auth?: boolean; passwordCheck?: boolean } = {}): Promise<T> {
  const { body, query, auth = true, passwordCheck = false } = opts;
  const qs = query
    ? Object.entries(query).filter(([, v]) => v != null).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&")
    : "";
  const url = `${BASE}${path}${qs ? `?${qs}` : ""}`;
  const send = () => {
    const headers: Record<string, string> = { Accept: "application/json" };
    const form = body instanceof FormData; // 파일 업로드: Content-Type(경계 포함)은 브라우저가 붙인다
    if (body !== undefined && !form) headers["Content-Type"] = "application/json";
    if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;
    return fetch(url, {
      method,
      headers,
      credentials: "include", // refresh_token 쿠키
      body: form ? (body as FormData) : body !== undefined ? JSON.stringify(body) : undefined, // 비밀번호는 본문으로만 보낸다
    });
  };
  let res: Response;
  try {
    res = await send();
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "서버에 연결하지 못했어요. 인터넷 연결이나 서버 상태를 확인해 주세요.");
  }
  // 인증이 필요한 요청인데 토큰이 없거나 만료됐으면(서버는 토큰 없음을 403으로 준다) 한 번만 갱신해 본다
  if (auth && (res.status === 401 || (res.status === 403 && !accessToken))) {
    const refreshed = await refresh();
    if (refreshed) res = await send();
    if (passwordCheck && refreshed && res.status === 401) throw await toError(res);
    if (res.status === 401 || (res.status === 403 && !accessToken)) {
      setToken(null);
      onAuthLost?.();
      throw new ApiError(401, "UNAUTHORIZED", "로그인이 만료됐어요. 다시 로그인해 주세요.");
    }
  }
  if (!res.ok) {
    const err = await toError(res);
    if (err.restricted) onRestricted?.(err);
    throw err;
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const http = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, { query }),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, { body: body ?? {} }),
  /** multipart/form-data (결과지 인식 16-1). 파일·비밀번호는 본문으로만 보낸다 */
  postForm: <T>(path: string, form: FormData) => request<T>("POST", path, { body: form }),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, { body: body ?? {} }),
  patch: <T>(path: string, body?: unknown, query?: Query) => request<T>("PATCH", path, { body: body ?? {}, query }),
  del: (path: string, query?: Query) => request<void>("DELETE", path, { query }),
};

/** 화면 표시용 문구 (ApiError면 서버 detail, 아니면 일반 문구) */
export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.detail;
  return "요청을 처리하지 못했어요. 잠시 뒤 다시 해 주세요.";
}
