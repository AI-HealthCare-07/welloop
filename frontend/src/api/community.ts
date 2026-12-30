// 커뮤니티 게시판 (요구사항 4.13 REQ-COMM-001~005, 백엔드 app/apis/v1/community_routers.py)
import { http, request } from "./client";

export type CommunityTopic = "SYMPTOM" | "CHALLENGE_REVIEW" | "TIP" | "FREE";
export type ReportReason = "MEDICAL_MISINFO" | "AD" | "PRIVACY" | "ABUSE" | "ETC";

export interface CommunityComment { comment_id: number; nickname: string | null; content: string; is_mine: boolean; is_hidden: boolean; created_at: string; edited: boolean }
export interface CommunityPost {
  post_id: number; topic: CommunityTopic; nickname: string | null; title: string | null; content: string; is_mine: boolean; is_deleted: boolean; is_hidden: boolean;
  like_count: number; liked_by_me: boolean; comment_count: number; created_at: string; edited: boolean;
}
export interface CommunityPostDetail extends CommunityPost { comments: CommunityComment[] }
export interface CommunityBlock { block_id: number; nickname: string | null; created_at: string }
type Target = { post_id: number } | { comment_id: number };

export const getCommunityMe = () => http.get<{ nickname: string | null }>("/community/me");
export const putNickname = (nickname: string) => http.put<{ nickname: string }>("/community/me/nickname", { nickname });
// mine=true면 내가 쓴 글만 (#253 리뷰)
export const listPosts = (topic?: CommunityTopic, sort: "latest" | "popular" = "latest", page = 1, size = 20, mine = false) =>
  http.get<{ items: CommunityPost[]; total: number; page: number; size: number }>("/community/posts", { topic, sort, page, size, mine: mine || undefined });
export const getPost = (id: number) => http.get<CommunityPostDetail>(`/community/posts/${id}`);
export const createPost = (topic: CommunityTopic, title: string, content: string, confirm = false) =>
  http.post<CommunityPostDetail>("/community/posts", { topic, title, content, confirm });
export const updatePost = (id: number, title: string, content: string, confirm = false) =>
  http.patch<CommunityPostDetail>(`/community/posts/${id}`, { title, content, confirm });
export const deletePost = (id: number) => http.del(`/community/posts/${id}`);
export const likePost = (id: number, on: boolean) =>
  on ? http.put<{ like_count: number; liked_by_me: boolean }>(`/community/posts/${id}/like`)
    : request<{ like_count: number; liked_by_me: boolean }>("DELETE", `/community/posts/${id}/like`);
export const createComment = (postId: number, content: string, confirm = false) =>
  http.post<CommunityPostDetail>(`/community/posts/${postId}/comments`, { content, confirm });
export const updateComment = (id: number, content: string, confirm = false) =>
  http.patch<CommunityPostDetail>(`/community/comments/${id}`, { content, confirm });
export const deleteComment = (id: number) => http.del(`/community/comments/${id}`);
export const report = (target: Target, reason: ReportReason) => http.post<{ reported: boolean }>("/community/reports", { ...target, reason });
export const blockAuthor = (target: Target) => http.post<CommunityBlock>("/community/blocks", target);
export const listBlocks = () => http.get<{ items: CommunityBlock[] }>("/community/blocks");
export const unblock = (id: number) => http.del(`/community/blocks/${id}`);
