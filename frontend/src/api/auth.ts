// 인증·회원정보 (API 1~6). refresh token은 서버가 httpOnly 쿠키로 준다.
import { http, request, setToken } from "./client";
import type { LoginResponse, UserInfo } from "./types";
import type { Profile, Sex } from "../types";

export async function signup(body: { email: string; password: string; sex: Sex; birth_date: string }): Promise<void> {
  await request<unknown>("POST", "/auth/signup", { body, auth: false });
}

export async function login(email: string, password: string): Promise<string> {
  const r = await request<LoginResponse>("POST", "/auth/login", { body: { email, password }, auth: false });
  setToken(r.access_token);
  return r.access_token;
}

/** 서버가 httpOnly refresh 쿠키를 지우고(POST /auth/logout), 화면은 access 토큰을 버린다. 서버 응답 실패여도 로컬은 로그아웃. */
export function logout() {
  request<unknown>("POST", "/auth/logout", { auth: false }).catch(() => undefined);
  setToken(null);
}

// ── 소셜 로그인 (REQ-AUTH-007, API 4-3·4-4). 카카오·네이버 키가 서버에 없으면 501 "준비 중" ──
export type SocialProvider = "KAKAO" | "NAVER";
const OAUTH_KEY = "welloop-oauth"; // 카카오·네이버에 다녀오는 동안 state·방식을 기억 (탭을 닫으면 사라짐)
export const oauthRedirectUri = () => `${window.location.origin}/oauth/callback`;

/** 서버가 서명한 state와 로그인 주소를 받아, state를 기억해 두고 카카오·네이버 로그인 화면으로 보낸다 */
export async function startSocialLogin(provider: SocialProvider): Promise<void> {
  const r = await request<{ authorize_url: string; state: string }>("GET", `/auth/oauth/${provider.toLowerCase()}/start`, {
    query: { redirect_uri: oauthRedirectUri() }, auth: false,
  });
  try { sessionStorage.setItem(OAUTH_KEY, JSON.stringify({ provider, state: r.state })); } catch { /* 저장 못 하면 돌아와서 다시 시작 */ }
  window.location.assign(r.authorize_url);
}

/** 돌아온 주소의 state가 우리가 보낸 것과 같을 때만 방식을 돌려준다(다른 사이트가 끼워 넣은 코드 거절) */
export function takeOAuthState(state: string | null): SocialProvider | null {
  let saved: { provider?: SocialProvider; state?: string } | null = null;
  try { saved = JSON.parse(sessionStorage.getItem(OAUTH_KEY) ?? "null"); sessionStorage.removeItem(OAUTH_KEY); } catch { /* 없음 */ }
  return saved && state && saved.state === state && saved.provider ? saved.provider : null;
}

export type SocialLoginResult = { kind: "login" } | { kind: "pending"; token: string };

/** 인가 코드로 로그인. 처음 오는 사람이면 서버가 202와 가입 토큰을 주고, 성별·생년월일을 받은 뒤 socialSignup으로 마친다 */
export async function socialLogin(provider: SocialProvider, code: string, state: string): Promise<SocialLoginResult> {
  const r = await request<{ access_token?: string; oauth_signup_token?: string }>("POST", `/auth/oauth/${provider.toLowerCase()}`, {
    body: { authorization_code: code, state, redirect_uri: oauthRedirectUri() }, auth: false,
  });
  if (r.access_token) { setToken(r.access_token); return { kind: "login" }; }
  return { kind: "pending", token: String(r.oauth_signup_token) };
}

export async function socialSignup(provider: SocialProvider, token: string, sex: Sex, birth_date: string): Promise<void> {
  const r = await request<LoginResponse>("POST", `/auth/oauth/${provider.toLowerCase()}`, {
    body: { oauth_signup_token: token, sex, birth_date }, auth: false,
  });
  setToken(r.access_token);
}

/** 소셜 계정은 서버가 예약 도메인의 가짜 이메일로 저장한다(실제 이메일은 받지 않음) */
export function providerOfEmail(email: string): "EMAIL" | SocialProvider {
  if (!email.endsWith("@social.invalid")) return "EMAIL";
  return email.startsWith("n_") ? "NAVER" : "KAKAO";
}

export const getMe = () => http.get<UserInfo>("/users/me");
export const updateMe = (body: { birth_date?: string; sex?: Sex; font_size?: UserInfo["font_size"] }) => http.patch<UserInfo>("/users/me", body);

/**
 * 회원 탈퇴 (API 7, DELETE /users/me, REQ-AUTH-005). 이메일 가입 계정은 비밀번호 확인이 필요하다(소셜 계정은 null).
 * refresh_token은 httpOnly 쿠키라 화면이 읽을 수 없어 본문에 넣지 않는다(명세상 선택, 쿠키는 credentials로 함께 간다).
 * 204 뒤에는 남은 토큰이 401 ACCOUNT_NOT_FOUND가 되므로 호출한 쪽에서 바로 로컬 세션을 비운다.
 */
export const deleteMe = (password: string | null) =>
  request<void>("DELETE", "/users/me", { body: password ? { password } : {}, passwordCheck: true }); // 소셜 계정은 비밀번호 없이 (로그인 상태로 확인)

export const profileFromUser = (u: UserInfo): Profile => ({ sex: u.sex, birth_date: u.birth_date });
