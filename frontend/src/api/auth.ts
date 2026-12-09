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

export const profileFromUser = (u: UserInfo): Profile => ({ sex: u.sex, birth_date: u.birth_date });
