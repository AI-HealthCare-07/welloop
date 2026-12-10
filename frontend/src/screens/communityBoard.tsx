// 커뮤니티 게시판 (요구사항 4.13 REQ-COMM-001~005). 서버 모드(VITE_USE_MOCK=false)에서만 쓴다.
// 작성자는 닉네임만 보이고, 서비스는 건강 기록·구슬 수를 자동으로 올리지 않는다(REQ-COMM-002).
// 커뮤니티 활동에는 구슬·배지·순위를 주지 않는다(REQ-GAME-003·005).
import { useCallback, useEffect, useState } from "react";
import { ApiError, errorText } from "../api/client";
import * as api from "../api/community";
import type { CommunityPost, CommunityPostDetail, CommunityTopic, ReportReason } from "../api/community";

const TOPICS: { value: CommunityTopic; label: string }[] = [
  { value: "SYMPTOM", label: "폐경 증상 이야기" },
  { value: "CHALLENGE_REVIEW", label: "챌린지 후기" },
  { value: "TIP", label: "생활 팁" },
  { value: "FREE", label: "자유" },
];
const topicLabel = (t: CommunityTopic) => TOPICS.find((x) => x.value === t)?.label ?? t;
const REASONS: { value: ReportReason; label: string }[] = [
  { value: "MEDICAL_MISINFO", label: "의료 오인(약 권유·효과 주장)" },
  { value: "AD", label: "광고·판매" },
  { value: "PRIVACY", label: "개인정보 노출" },
  { value: "ABUSE", label: "욕설·혐오" },
  { value: "ETC", label: "기타" },
];
const when = (iso: string) => new Date(iso).toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });

/** 금칙어가 있으면(400 CONFIRM_REQUIRED) 다시 확인받고 confirm=true로 보낸다 (REQ-COMM-004) */
async function sendChecked<T>(send: (confirm: boolean) => Promise<T>): Promise<T | null> {
  try {
    return await send(false);
  } catch (e) {
    if (e instanceof ApiError && e.needsConfirm) {
      return window.confirm(`${e.detail}\n그래도 올릴까요?`) ? send(true) : null;
    }
    throw e;
  }
}

export function CommunityBoard() {
  const [nickname, setNickname] = useState<string | null | undefined>(undefined);
  const [topic, setTopic] = useState<CommunityTopic | undefined>(undefined);
  const [posts, setPosts] = useState<CommunityPost[]>([]);
  const [draft, setDraft] = useState("");
  const [draftTopic, setDraftTopic] = useState<CommunityTopic>("FREE");
  const [openId, setOpenId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    setBusy(true);
    try { await fn(); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  const reload = useCallback(() => run(async () => setPosts((await api.listPosts(topic)).items)), [topic]);

  useEffect(() => { api.getCommunityMe().then((r) => setNickname(r.nickname)).catch((e) => { setNickname(null); setError(errorText(e)); }); }, []);
  useEffect(() => { void reload(); }, [reload]);

  if (nickname === undefined) return <div className="card"><p className="sub" style={{ margin: 0 }}>불러오는 중…</p></div>;
  if (!nickname) return <NicknameForm onDone={setNickname} error={error} />;

  const submit = () => run(async () => {
    const created = await sendChecked((c) => api.createPost(draftTopic, draft.trim(), c));
    if (!created) return;
    setDraft("");
    if (topic && topic !== draftTopic) setTopic(draftTopic); else await reload();
  });

  return (
    <>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <h2 style={{ margin: 0 }}>글쓰기</h2>
          <span className="sub" style={{ margin: 0, fontSize: 12 }}>{nickname}(으)로 올라가요</span>
        </div>
        <div className="pills" style={{ margin: "8px 0" }}>
          {TOPICS.map((t) => <button key={t.value} className={`pill ${draftTopic === t.value ? "on" : ""}`} onClick={() => setDraftTopic(t.value)}>{t.label}</button>)}
        </div>
        {draftTopic === "SYMPTOM" && <Emergency />}
        <textarea rows={3} maxLength={2000} value={draft} onChange={(e) => setDraft(e.target.value)} style={{ width: "100%", boxSizing: "border-box" }} placeholder="경험을 나눠 주세요" aria-label="글 내용" />
        {/* REQ-COMM-002 작성 화면 고정 안내 */}
        <p className="sub" style={{ margin: "4px 0 8px", fontSize: 12 }}>검사 수치·약 이름·진단·연락처를 쓰면 다른 사람이 볼 수 있어요.</p>
        <button className="primary" style={{ width: "100%" }} disabled={busy || !draft.trim()} onClick={submit}>올리기</button>
      </div>

      {error && <div className="notice warn" role="alert"><span>!</span><span>{error}</span></div>}

      <div className="pills" style={{ margin: "4px 0 10px" }}>
        <button className={`pill ${!topic ? "on" : ""}`} onClick={() => setTopic(undefined)}>전체</button>
        {TOPICS.map((t) => <button key={t.value} className={`pill ${topic === t.value ? "on" : ""}`} onClick={() => setTopic(t.value)}>{t.label}</button>)}
      </div>
      {topic === "SYMPTOM" && <Emergency />}
      {posts.length === 0 && <div className="card"><p className="sub" style={{ margin: 0 }}>아직 글이 없어요. 첫 글을 남겨 보세요.</p></div>}
      {posts.map((p) => (
        <PostCard
          key={p.post_id}
          post={p}
          open={openId === p.post_id}
          onToggle={() => setOpenId(openId === p.post_id ? null : p.post_id)}
          onChanged={(next) => setPosts((list) => next ? list.map((x) => (x.post_id === next.post_id ? { ...x, ...next } : x)) : list)}
          onGone={reload}
          onError={setError}
        />
      ))}
      <BlockList onChanged={reload} />
    </>
  );
}

function Emergency() {
  return <div className="notice warn" style={{ marginBottom: 8 }}><span>!</span><span>응급 의심 증상이 있으면 글을 남기지 말고 즉시 119에 연락하세요.</span></div>;
}

function NicknameForm({ onDone, error }: { onDone: (n: string) => void; error: string }) {
  const [value, setValue] = useState("");
  const [msg, setMsg] = useState(error);
  const save = async () => {
    try { onDone((await api.putNickname(value.trim())).nickname); } catch (e) { setMsg(errorText(e)); }
  };
  return (
    <div className="card">
      <h2>닉네임 정하기</h2>
      <p className="sub" style={{ margin: "0 0 8px" }}>커뮤니티에서는 닉네임만 보여요. 이름·이메일·생년월일은 보이지 않아요. 한글·영문·숫자·_ 2~12자.</p>
      <input value={value} maxLength={12} onChange={(e) => setValue(e.target.value)} aria-label="닉네임" style={{ width: "100%", boxSizing: "border-box", marginBottom: 8 }} />
      {msg && <p className="sub" role="alert" style={{ margin: "0 0 8px", color: "#9b3b26" }}>{msg}</p>}
      <button className="primary" style={{ width: "100%" }} disabled={value.trim().length < 2} onClick={save}>시작하기</button>
    </div>
  );
}

function PostCard({ post, open, onToggle, onChanged, onGone, onError }: {
  post: CommunityPost; open: boolean; onToggle: () => void;
  onChanged: (p: Partial<CommunityPost> & { post_id: number }) => void; onGone: () => void; onError: (m: string) => void;
}) {
  const [detail, setDetail] = useState<CommunityPostDetail | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [comment, setComment] = useState("");

  useEffect(() => {
    if (!open) return;
    api.getPost(post.post_id).then(setDetail).catch((e) => { onError(errorText(e)); onGone(); });
  }, [open, post.post_id]);

  const act = async (fn: () => Promise<void>) => { onError(""); try { await fn(); } catch (e) { onError(errorText(e)); } };
  const apply = (d: CommunityPostDetail | null) => { if (d) { setDetail(d); onChanged({ ...d, comment_count: d.comments.length }); } };

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
        <b>{post.is_deleted ? "삭제된 글" : post.nickname}</b>
        <span className="sub" style={{ margin: 0, fontSize: 12 }}>{topicLabel(post.topic)} · {when(post.created_at)}{post.edited ? " · 수정됨" : ""}</span>
      </div>
      {editing !== null ? (
        <>
          <textarea rows={3} maxLength={2000} value={editing} onChange={(e) => setEditing(e.target.value)} style={{ width: "100%", boxSizing: "border-box", marginTop: 8 }} aria-label="글 고치기" />
          <div style={{ display: "flex", gap: 8 }}>
            <button className="ghost" onClick={() => setEditing(null)}>취소</button>
            <button className="primary" disabled={!editing.trim()} onClick={() => act(async () => { const d = await sendChecked((c) => api.updatePost(post.post_id, editing.trim(), c)); if (d) { apply(d); setEditing(null); } })}>저장</button>
          </div>
        </>
      ) : (
        <p style={{ margin: "8px 0", whiteSpace: "pre-wrap" }}>{post.is_deleted ? "작성자가 지운 글이에요." : post.content}</p>
      )}
      {post.is_hidden && <p className="sub" style={{ margin: "0 0 8px", fontSize: 12 }}>신고가 쌓여 다른 사람에게는 보이지 않아요. 관리자 확인 전까지 고칠 수 없고, 지울 수는 있어요.</p>}
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        {!post.is_deleted && !post.is_hidden && (
          <button className="link" aria-pressed={post.liked_by_me} onClick={() => act(async () => onChanged({ post_id: post.post_id, ...(await api.likePost(post.post_id, !post.liked_by_me)) }))}>
            {post.liked_by_me ? "♥" : "♡"} 공감 {post.like_count}
          </button>
        )}
        <button className="link" aria-expanded={open} onClick={onToggle}>댓글 {post.comment_count}</button>
        <span style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
          {post.is_mine && !post.is_deleted && editing === null && <>
            {!post.is_hidden && <button className="link" onClick={() => setEditing(post.content)}>고치기</button>}
            <button className="link" onClick={() => window.confirm("글을 지울까요? 지운 글은 되돌릴 수 없어요.") && act(async () => { await api.deletePost(post.post_id); onGone(); })}>지우기</button>
          </>}
          {!post.is_mine && !post.is_deleted && <Moderate target={{ post_id: post.post_id }} onDone={onGone} onError={onError} />}
        </span>
      </div>

      {open && detail && (
        <div style={{ borderTop: "1px solid var(--line)", marginTop: 8, paddingTop: 8 }}>
          {detail.comments.map((c) => (
            <div key={c.comment_id} style={{ marginBottom: 8 }}>
              <div style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
                <b style={{ fontSize: 13 }}>{c.nickname}</b>
                <span className="sub" style={{ margin: 0, fontSize: 11 }}>{when(c.created_at)}{c.edited ? " · 수정됨" : ""}{c.is_hidden ? " · 신고로 숨겨짐(나에게만 보여요)" : ""}</span>
                <span style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
                  {c.is_mine
                    ? <button className="link" onClick={() => window.confirm("댓글을 지울까요?") && act(async () => { await api.deleteComment(c.comment_id); if (detail.is_deleted && detail.comments.length === 1) onGone(); else apply(await api.getPost(post.post_id)); })}>지우기</button>
                    : <Moderate target={{ comment_id: c.comment_id }} onDone={() => api.getPost(post.post_id).then(apply).catch(() => onGone())} onError={onError} />}
                </span>
              </div>
              <p style={{ margin: "2px 0 0", whiteSpace: "pre-wrap", fontSize: 14 }}>{c.content}</p>
            </div>
          ))}
          {!post.is_deleted && !post.is_hidden && (
            <div style={{ display: "flex", gap: 8 }}>
              <input value={comment} maxLength={500} onChange={(e) => setComment(e.target.value)} placeholder="댓글 달기" aria-label="댓글 내용" style={{ flex: 1, minWidth: 0 }} />
              <button className="primary" disabled={!comment.trim()} onClick={() => act(async () => { const d = await sendChecked((cf) => api.createComment(post.post_id, comment.trim(), cf)); if (d) { apply(d); setComment(""); } })}>등록</button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** 신고(사유 고르기)·작성자 차단 (REQ-COMM-004) */
function Moderate({ target, onDone, onError }: { target: { post_id: number } | { comment_id: number }; onDone: () => void; onError: (m: string) => void }) {
  const [reporting, setReporting] = useState(false);
  const act = async (fn: () => Promise<unknown>, msg: string) => {
    onError("");
    try { await fn(); window.alert(msg); onDone(); } catch (e) { onError(errorText(e)); }
  };
  if (reporting) {
    return (
      <select aria-label="신고 사유" defaultValue="" onChange={(e) => { setReporting(false); if (e.target.value) void act(() => api.report(target, e.target.value as ReportReason), "신고했어요. 운영자가 확인할게요."); }}>
        <option value="">신고 사유 고르기</option>
        {REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
      </select>
    );
  }
  return <>
    <button className="link" onClick={() => setReporting(true)}>신고</button>
    <button className="link" onClick={() => window.confirm("이 사용자를 차단할까요? 서로의 글과 댓글이 보이지 않아요.") && act(() => api.blockAuthor(target), "차단했어요. 아래 '차단한 사용자'에서 풀 수 있어요.")}>차단</button>
  </>;
}

function BlockList({ onChanged }: { onChanged: () => void }) {
  const [items, setItems] = useState<api.CommunityBlock[] | null>(null);
  const load = () => api.listBlocks().then((r) => setItems(r.items)).catch(() => setItems([]));
  return (
    <details className="card" onToggle={(e) => (e.currentTarget as HTMLDetailsElement).open && load()}>
      <summary>차단한 사용자</summary>
      {items?.length === 0 && <p className="sub" style={{ margin: "8px 0 0" }}>차단한 사용자가 없어요.</p>}
      {items?.map((b) => (
        <div key={b.block_id} style={{ display: "flex", justifyContent: "space-between", marginTop: 8 }}>
          <span>{b.nickname ?? "탈퇴한 사용자"}</span>
          <button className="link" onClick={async () => { await api.unblock(b.block_id); await load(); onChanged(); }}>차단 풀기</button>
        </div>
      ))}
    </details>
  );
}
