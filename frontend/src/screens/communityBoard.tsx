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
  const [sort, setSort] = useState<"latest" | "popular">("latest");
  const [posts, setPosts] = useState<CommunityPost[]>([]);
  const [draft, setDraft] = useState("");
  const [draftTitle, setDraftTitle] = useState("");
  const [draftTopic, setDraftTopic] = useState<CommunityTopic>("FREE");
  const [openId, setOpenId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    setBusy(true);
    try { await fn(); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  // 좋아요순은 서버 sort=popular(같으면 최신순). 누를 때마다 자리가 튀지 않게 불러올 때만 순서가 바뀐다.
  const reload = useCallback(() => run(async () => setPosts((await api.listPosts(topic, sort)).items)), [topic, sort]);

  const [closed, setClosed] = useState(false);
  useEffect(() => {
    api.getCommunityMe().then((r) => setNickname(r.nickname)).catch((e) => {
      // 서버에서 커뮤니티를 꺼 두면(COMMUNITY_ENABLED=false) 닉네임 화면 대신 준비 중 안내
      if (e instanceof ApiError && e.code === "COMMUNITY_DISABLED") return setClosed(true);
      setNickname(null); setError(errorText(e));
    });
  }, []);
  useEffect(() => { void reload(); }, [reload]);

  if (closed) return <div className="card"><p className="sub" style={{ margin: 0 }}>커뮤니티는 아직 준비 중이에요.</p></div>;
  if (nickname === undefined) return <div className="card"><p className="sub" style={{ margin: 0 }}>불러오는 중…</p></div>;
  if (!nickname) return <NicknameForm onDone={setNickname} error={error} />;

  const submit = async () => {
    let ok = false;
    await run(async () => {
      const created = await sendChecked((c) => api.createPost(draftTopic, draftTitle.trim(), draft.trim(), c));
      if (!created) return;
      ok = true;
      setDraft("");
      setDraftTitle("");
      setOpenId(created.post_id); // 좋아요순이면 새 글이 아래에 붙으니 펼쳐서 올라간 걸 보여 준다
      if (topic && topic !== draftTopic) setTopic(draftTopic); else await reload();
    });
    return ok;
  };

  // 불러온 글 중 좋아요가 있는 글 5개가 1~5위 (최신순일 때도 같은 기준, 동점이면 최신 글 먼저)
  const top = posts.filter((p) => p.like_count > 0 && !p.is_deleted).sort((a, b) => b.like_count - a.like_count).slice(0, 5);

  // 앱 피드 배치: 다른 사람 글은 위, 글쓰기 칸은 아래(탭바 위)에 고정한다.
  return (
    <>
      <div className="pills feedtabs">
        <button className={`pill ${!topic ? "on" : ""}`} onClick={() => setTopic(undefined)}>전체</button>
        {TOPICS.map((t) => <button key={t.value} className={`pill ${topic === t.value ? "on" : ""}`} onClick={() => setTopic(t.value)}>{t.label}</button>)}
      </div>
      <div className="sorttabs" role="group" aria-label="정렬">
        <button className={sort === "latest" ? "on" : ""} aria-pressed={sort === "latest"} onClick={() => setSort("latest")}>최신순</button>
        <button className={sort === "popular" ? "on" : ""} aria-pressed={sort === "popular"} onClick={() => setSort("popular")}>좋아요순</button>
      </div>
      {topic === "SYMPTOM" && <Emergency />}
      {error && <div className="notice warn" role="alert"><span>!</span><span>{error}</span></div>}
      <div className="feed">
        {posts.length === 0 && <p className="sub feed-empty">아직 글이 없어요. 아래에서 첫 글을 남겨 보세요.</p>}
        {posts.map((p) => (
          <PostCard
            key={p.post_id}
            post={p}
            rank={top.indexOf(p) + 1}
            open={openId === p.post_id}
            onToggle={() => setOpenId(openId === p.post_id ? null : p.post_id)}
            onChanged={(next) => setPosts((list) => next ? list.map((x) => (x.post_id === next.post_id ? { ...x, ...next } : x)) : list)}
            onGone={reload}
            onError={setError}
          />
        ))}
      </div>
      <BlockList onChanged={reload} />
      <Composer
        topic={draftTopic} onTopic={setDraftTopic} title={draftTitle} onTitle={setDraftTitle} value={draft} onChange={setDraft}
        onSend={submit} canSend={!busy && !!(draftTitle.trim() || draft.trim())} placeholder={`${nickname}(으)로 경험 나누기 (길게 써도 돼요)`}
      />
    </>
  );
}

/** 아래 고정 '일기 쓰기' 버튼 → 누르면 글쓰기 칸(제목 한 줄 + 본문)이 열린다. 올리면 닫히고, 닫아도 쓰던 글은 남는다.
 *  미리보기 모드는 disabled로 같은 모양을 쓴다. */
export function Composer({ topic, onTopic, title, onTitle, value, onChange, onSend, canSend, placeholder, disabled }: {
  topic: CommunityTopic; onTopic: (t: CommunityTopic) => void; title: string; onTitle: (v: string) => void; value: string; onChange: (v: string) => void;
  onSend: () => Promise<boolean> | void; canSend: boolean; placeholder: string; disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <>
        <div className="composer-spacer short" aria-hidden />
        <button className="writebtn" onClick={() => setOpen(true)}>✎ 일기 쓰기</button>
      </>
    );
  }
  return (
    <>
      <div className="composer-spacer" aria-hidden />
      <div className="composer" role="dialog" aria-label="일기 쓰기">
        <div className="composer-head">
          <b>일기 쓰기</b>
          <button className="link" onClick={() => setOpen(false)} aria-label="글쓰기 닫기">닫기 ✕</button>
        </div>
        {topic === "SYMPTOM" && <Emergency />}
        <div className="composer-row">
          <select value={topic} disabled={disabled} onChange={(e) => onTopic(e.target.value as CommunityTopic)} aria-label="글 주제">
            {TOPICS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <input autoFocus value={title} maxLength={40} disabled={disabled} onChange={(e) => onTitle(e.target.value)} placeholder="제목" aria-label="글 제목" />
        </div>
        <div className="composer-row">
          <textarea rows={1} maxLength={2000} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label="글 내용" />
          <button className="sendbtn" disabled={disabled || !canSend} onClick={async () => { if (await onSend()) setOpen(false); }} aria-label="올리기">↑</button>
        </div>
        {/* REQ-COMM-002 작성 화면 고정 안내 */}
        <p className="composer-note">검사 수치·약 이름·진단·연락처를 쓰면 다른 사람이 볼 수 있어요.</p>
      </div>
    </>
  );
}

/** '좋아요' 도장 — 좋아요 1~5위 글 제목 옆에 찍는다. 글 내용을 평가하는 말(참 잘했어요)은 쓰지 않는다 (REQ-COMM-001, #174 리뷰) */
const FLOWER = [0, 72, 144, 216, 288].map((a) => [Math.sin(a * Math.PI / 180) * 5.5, -Math.cos(a * Math.PI / 180) * 5.5]);
function Stamp({ big }: { big?: boolean }) {
  const flower = (x: number, y: number) => <g transform={`translate(${x} ${y})`}>{FLOWER.map(([dx, dy], i) => <circle key={i} cx={dx} cy={dy} r={4.6} />)}<circle r={2.6} fill="#fff" /></g>;
  return (
    <svg className={`good-stamp${big ? " big" : ""}`} viewBox="0 0 100 100" role="img" aria-label="좋아요 많은 글" fill="#c8372d">
      <circle cx={50} cy={50} r={45} fill="none" stroke="#c8372d" strokeWidth={5} />
      {flower(33, 27)}{flower(66, 75)}
      <text x={50} y={60} textAnchor="middle" fontSize={27} fontWeight={900}>좋아요</text>
    </svg>
  );
}

function Emergency() {
  return <div className="notice warn" style={{ marginBottom: 8 }}><span>!</span><span>응급 의심 증상이 있으면 글을 남기지 말고 즉시 119에 연락하세요.</span></div>;
}

function NicknameForm({ onDone, error, initial = "", title = "닉네임 정하기", submit = "시작하기", framed = true }: {
  onDone: (n: string) => void; error: string; initial?: string; title?: string; submit?: string; framed?: boolean;
}) {
  const [value, setValue] = useState(initial);
  const [msg, setMsg] = useState(error);
  const [done, setDone] = useState("");
  const save = async () => {
    setMsg(""); setDone("");
    try { const n = (await api.putNickname(value.trim())).nickname; setDone(initial ? "닉네임을 바꿨어요. 이미 쓴 글·댓글에도 새 닉네임이 보여요." : ""); onDone(n); }
    catch (e) { setMsg(errorText(e)); }
  };
  const body = (
    <>
      <h2>{title}</h2>
      <p className="sub" style={{ margin: "0 0 8px" }}>커뮤니티에서는 닉네임만 보여요. 이름·이메일·생년월일은 보이지 않아요. 한글·영문·숫자·_ 2~12자.</p>
      <input value={value} maxLength={12} onChange={(e) => { setValue(e.target.value); setDone(""); }} aria-label="닉네임" style={{ width: "100%", boxSizing: "border-box", marginBottom: 8 }} />
      {msg && <p className="sub" role="alert" style={{ margin: "0 0 8px", color: "#9b3b26" }}>{msg}</p>}
      {done && <p className="sub" role="status" style={{ margin: "0 0 8px" }}>✓ {done}</p>}
      <button className="primary" style={{ width: "100%" }} disabled={value.trim().length < 2 || value.trim() === initial} onClick={save}>{submit}</button>
    </>
  );
  return framed ? <div className="card">{body}</div> : body;
}

/** 설정 > 커뮤니티 닉네임. 커뮤니티를 닫아 둔 환경(운영 SR-042 전)이면 카드를 보여 주지 않는다. */
export function NicknameSetting() {
  const [nickname, setNickname] = useState<string | null | undefined>(undefined);
  const [closed, setClosed] = useState(false);
  useEffect(() => { api.getCommunityMe().then((r) => setNickname(r.nickname)).catch(() => setClosed(true)); }, []);
  if (closed) return null;
  return (
    <div className="card">
      {nickname === undefined
        ? <p className="sub" style={{ margin: 0 }}>닉네임 불러오는 중…</p>
        : <NicknameForm framed={false} error="" initial={nickname ?? ""} onDone={setNickname}
            title="커뮤니티 닉네임" submit={nickname ? "닉네임 바꾸기" : "닉네임 정하기"} />}
    </div>
  );
}

function PostCard({ post, rank, open, onToggle, onChanged, onGone, onError }: {
  post: CommunityPost; rank: number; open: boolean; onToggle: () => void;
  onChanged: (p: Partial<CommunityPost> & { post_id: number }) => void; onGone: () => void; onError: (m: string) => void;
}) {
  const [detail, setDetail] = useState<CommunityPostDetail | null>(null);
  const [editing, setEditing] = useState<{ title: string; content: string } | null>(null);
  const [comment, setComment] = useState("");
  const [commenting, setCommenting] = useState(false);
  const [menu, setMenu] = useState(false);

  useEffect(() => {
    if (!open) return;
    api.getPost(post.post_id).then(setDetail).catch((e) => { onError(errorText(e)); onGone(); });
  }, [open, post.post_id]);

  const act = async (fn: () => Promise<void>) => { onError(""); try { await fn(); } catch (e) { onError(errorText(e)); } };
  const apply = (d: CommunityPostDetail | null) => { if (d) { setDetail(d); onChanged({ ...d, comment_count: d.comments.length }); } };

  const canEdit = post.is_mine && !post.is_deleted && editing === null;
  const canModerate = !post.is_mine && !post.is_deleted;
  const name = post.is_deleted ? "삭제된 글" : post.nickname ?? "탈퇴한 사용자";
  // 제목 칸이 생기기 전 글(title 없음)은 본문 첫 줄을 제목 자리에, 나머지를 본문에 보여 준다. 고치면 그대로 제목·본문으로 나뉘어 저장된다(첫 줄이 제목 한도 40자를 넘으면 제목 없이 본문만 고친다).
  const lines = post.content.split("\n");
  const [title, body] = post.is_deleted ? ["작성자가 지운 글이에요.", ""]
    : post.title ? [post.title, post.content] : [lines[0], lines.slice(1).join("\n").trim()];
  const d = new Date(post.created_at);
  const h = d.getHours();

  if (!open) {
    return (
      <button className={`post-row${rank ? " top" : ""}`} aria-expanded={false} onClick={onToggle}>
        <span className="post-date">{d.getMonth() + 1}.{d.getDate()}</span>
        {rank > 0 && <Stamp />}
        <span className="post-title">{title}</span>
        <span className="post-count">♥{post.like_count} · 댓글 {post.comment_count}</span>
      </button>
    );
  }

  // 옛날 그림일기 양식: 날짜 줄 → 제목 칸 → 쓴 시각 → 줄 공책 본문 → 아래 칸(좋아요·댓글)
  return (
    <article className="diary">
      <button className="link diary-close" onClick={onToggle} aria-expanded>접기 ▲</button>
      <div className="diary-date">
        서기 <u>{d.getFullYear()}</u> 년 <u>{d.getMonth() + 1}</u> 월 <u>{d.getDate()}</u> 일 ( <u>{"일월화수목금토"[d.getDay()]}</u> 요일 )
        <span>주제 <u>{topicLabel(post.topic)}</u></span>
      </div>
      <div className="diary-box">
        <span className="diary-label">오늘의<br />중요한 일</span>
        {rank > 0 && <Stamp big />}
        <b className="diary-title">{title}</b>
      </div>
      <div className="diary-time">
        <span>쓴 시각 {h < 12 ? "오전" : "오후"} <u>{h % 12 || 12}</u> 시 <u>{d.getMinutes()}</u> 분{post.edited ? " · 고침" : ""}</span>
        <span>쓴 사람 <u>{name}</u></span>
      </div>
      {editing !== null ? (
        <>
          <input value={editing.title} maxLength={40} onChange={(e) => setEditing({ ...editing, title: e.target.value })} placeholder="제목" aria-label="제목 고치기" style={{ width: "100%", boxSizing: "border-box", marginTop: 8 }} />
          <textarea rows={6} maxLength={2000} value={editing.content} onChange={(e) => setEditing({ ...editing, content: e.target.value })} style={{ width: "100%", boxSizing: "border-box", margin: "6px 0" }} aria-label="본문 고치기" />
          <div style={{ display: "flex", gap: 8 }}>
            <button className="ghost" onClick={() => setEditing(null)}>취소</button>
            <button className="primary" disabled={!(editing.title.trim() || editing.content.trim())} onClick={() => act(async () => { const d = await sendChecked((c) => api.updatePost(post.post_id, editing.title.trim(), editing.content.trim(), c)); if (d) { apply(d); setEditing(null); } })}>저장</button>
          </div>
        </>
      ) : (
        body && <p className="post-body">{body}</p>
      )}
      {post.is_hidden && <p className="sub" style={{ margin: "0 0 8px", fontSize: "var(--fs-xs)" }}>신고가 쌓여 관리자 확인 전까지 다른 사람에게는 보이지 않아요. 고치거나 지울 수 있지만, 고쳐도 숨김은 그대로예요.</p>}
      <div className="post-actions">
        {!post.is_deleted && !post.is_hidden && (
          <button className={post.liked_by_me ? "on" : ""} aria-pressed={post.liked_by_me} onClick={() => act(async () => onChanged({ post_id: post.post_id, ...(await api.likePost(post.post_id, !post.liked_by_me)) }))}>
            {post.liked_by_me ? "♥" : "♡"} 좋아요 {post.like_count}
          </button>
        )}
        {(canEdit || canModerate) && <button className="post-more" aria-label="더보기" aria-expanded={menu} onClick={() => setMenu(!menu)}>⋯</button>}
      </div>
      {menu && (
        <div className="post-menu">
          {canEdit && <>
            <button className="link" onClick={() => { setMenu(false); setEditing(post.title || lines[0].length <= 40 ? { title, content: body } : { title: "", content: post.content }); }}>고치기</button>
            <button className="link" onClick={() => window.confirm("글을 지울까요? 지운 글은 되돌릴 수 없어요.") && act(async () => { await api.deletePost(post.post_id); onGone(); })}>지우기</button>
          </>}
          {canModerate && <Moderate target={{ post_id: post.post_id }} onDone={onGone} onError={onError} />}
        </div>
      )}

      {open && detail && (
        <div className="comments">
          <span className="diary-label">댓글<br />{post.comment_count}개</span>
          {detail.comments.map((c) => (
            <div key={c.comment_id} className="comment">
              <div style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
                <b style={{ fontSize: "var(--fs-xs)" }}>{c.nickname}</b>
                <span className="sub" style={{ margin: 0, fontSize: "var(--fs-xs)" }}>{when(c.created_at)}{c.edited ? " · 수정됨" : ""}{c.is_hidden ? " · 신고로 숨겨짐(나에게만 보여요)" : ""}</span>
                <span style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
                  {c.is_mine
                    ? <button className="link" onClick={() => window.confirm("댓글을 지울까요?") && act(async () => { await api.deleteComment(c.comment_id); if (detail.is_deleted && detail.comments.length === 1) onGone(); else apply(await api.getPost(post.post_id)); })}>지우기</button>
                    : <Moderate target={{ comment_id: c.comment_id }} onDone={() => api.getPost(post.post_id).then(apply).catch(() => onGone())} onError={onError} />}
                </span>
              </div>
              <p style={{ margin: "2px 0 0", whiteSpace: "pre-wrap" }}>{c.content}</p>
            </div>
          ))}
          {!post.is_deleted && !post.is_hidden && (commenting ? (
            <div className="comment-write">
              <textarea autoFocus rows={2} maxLength={500} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="댓글을 적어 주세요" aria-label="댓글 내용" />
              <div>
                <button className="link" onClick={() => setCommenting(false)}>취소</button>
                <button className="primary" disabled={!comment.trim()} onClick={() => act(async () => { const d = await sendChecked((cf) => api.createComment(post.post_id, comment.trim(), cf)); if (d) { apply(d); setComment(""); setCommenting(false); } })}>등록</button>
              </div>
            </div>
          ) : (
            <div><button className="commentbtn" onClick={() => setCommenting(true)}>✎ 댓글 쓰기</button></div>
          ))}
        </div>
      )}
    </article>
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
