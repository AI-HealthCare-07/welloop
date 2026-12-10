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

export const getMe = () => http.get<UserInfo>("/users/me");
export const updateMe = (body: { birth_date?: string; sex?: Sex }) => http.patch<UserInfo>("/users/me", body);

/**
 * 회원 탈퇴 (API 7, DELETE /users/me, REQ-AUTH-005). 이메일 가입 계정은 비밀번호 확인이 필요하다.
 * refresh_token은 httpOnly 쿠키라 화면이 읽을 수 없어 본문에 넣지 않는다(명세상 선택, 쿠키는 credentials로 함께 간다).
 * 204 뒤에는 남은 토큰이 401 ACCOUNT_NOT_FOUND가 되므로 호출한 쪽에서 바로 로컬 세션을 비운다.
 */
export const deleteMe = (password: string) => request<void>("DELETE", "/users/me", { body: { password }, passwordCheck: true });

export const profileFromUser = (u: UserInfo): Profile => ({ sex: u.sex, birth_date: u.birth_date });
