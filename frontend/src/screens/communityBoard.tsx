// 커뮤니티 게시판 (요구사항 4.13 REQ-COMM-001~005). 서버 모드(VITE_USE_MOCK=false)에서만 쓴다.
// 작성자는 닉네임만 보이고, 서비스는 건강 기록·구슬 수를 자동으로 올리지 않는다(REQ-COMM-002).
// 커뮤니티 활동에는 구슬·배지·순위를 주지 않는다(REQ-GAME-003·005).
import { askConfirm, tell } from "../components/confirmDialog";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError, errorText } from "../api/client";
import * as api from "../api/community";
import type { CommunityPost, CommunityPostDetail, CommunityTopic, ReportReason } from "../api/community";

const TOPICS: { value: CommunityTopic; label: string }[] = [
  { value: "SYMPTOM", label: "폐경 증상 이야기" },
  { value: "CHALLENGE_REVIEW", label: "챌린지 후기" },
  { value: "TIP", label: "생활 팁" },
  { value: "FREE", label: "자유" },
];
// 목록 한 쪽에 보이는 글 수. 넘으면 아래 쪽 번호로 넘긴다 (2026-12-21, 목록이 너무 길다는 의견)
const PAGE_SIZE = 10;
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
      return (await askConfirm(`${e.detail}\n그래도 올릴까요?`, { ok: "올리기" })) ? send(true) : null;
    }
    throw e;
  }
}

/** notices: 화면 위 안내(이용 상 주의사항·고정 안내). 일기장 표지 안에 넣는다 */
export function CommunityBoard({ notices }: { notices?: ReactNode }) {
  const [nickname, setNickname] = useState<string | null | undefined>(undefined);
  const [topic, setTopic] = useState<CommunityTopic | undefined>(undefined);
  // 기본은 최신순: 새 글이 묻히지 않게 (#253 시윤님 리뷰)
  const [sort, setSort] = useState<"latest" | "popular" | "mine">("latest");
  const [posts, setPosts] = useState<CommunityPost[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [draft, setDraft] = useState("");
  const [draftTitle, setDraftTitle] = useState("");
  const [draftTopic, setDraftTopic] = useState<CommunityTopic>("FREE");
  // 펼친 글은 주소(?post=번호)에 둔다: 폰·브라우저 '뒤로'를 누르면 글 창이 닫히고 목록 그 자리로 돌아간다 (2026-12-21)
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const openId = Number(params.get("post")) || null;
  // replace: 일기 쓰기 창(?write=1)에서 올린 직후에는 그 기록을 새 글로 바꿔 끼운다 → 새 글에서 뒤로 가면 빈 쓰기 창이 아니라 목록으로
  const openPost = (id: number, replace = false) => setParams({ post: String(id) }, { replace, state: { fromList: true } });
  // 목록에서 연 글이면 뒤로 가기(기록이 쌓이지 않게), 주소로 바로 들어온 글이면 ?post만 지운다
  const closePost = () => ((location.state as { fromList?: boolean } | null)?.fromList ? navigate(-1) : setParams({}, { replace: true }));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    setBusy(true);
    try { await fn(); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  // 좋아요순은 서버 sort=popular(같으면 최신순). 누를 때마다 자리가 튀지 않게 불러올 때만 순서가 바뀐다.
  // '내가 쓴 글'은 서버 mine=true(최신순)로 내 글 전체를 쪽 번호로 본다 (#253 리뷰)
  const reload = useCallback(() => run(async () => {
    const r = sort === "mine" ? await api.listPosts(topic, "latest", page, PAGE_SIZE, true) : await api.listPosts(topic, sort, page, PAGE_SIZE);
    // 글이 지워져 마지막 쪽이 비면 한 쪽 앞으로
    if (r.items.length === 0 && page > 1) return setPage(page - 1);
    setPosts(r.items);
    setTotal(r.total);
  }), [topic, sort, page]);

  const [closed, setClosed] = useState(false);
  useEffect(() => {
    api.getCommunityMe().then((r) => setNickname(r.nickname)).catch((e) => {
      // 서버에서 커뮤니티를 꺼 두면(COMMUNITY_ENABLED=false) 닉네임 화면 대신 준비 중 안내
      if (e instanceof ApiError && e.code === "COMMUNITY_DISABLED") return setClosed(true);
      setNickname(null); setError(errorText(e));
    });
  }, []);
  useEffect(() => { void reload(); }, [reload]);

  // 표지가 아직 없는 상태에서도 고정 안내(REQ-COMM-003)는 위에 보인다
  if (closed) return <>{notices}<div className="card"><p className="sub" style={{ margin: 0 }}>커뮤니티는 아직 준비 중이에요.</p></div></>;
  if (nickname === undefined) return <>{notices}<div className="card"><p className="sub" style={{ margin: 0 }}>불러오는 중…</p></div></>;
  if (!nickname) return <>{notices}<NicknameForm onDone={setNickname} error={error} /></>;

  const submit = async () => {
    let ok = false;
    await run(async () => {
      const created = await sendChecked((c) => api.createPost(draftTopic, draftTitle.trim(), draft.trim(), c));
      if (!created) return;
      ok = true;
      setDraft("");
      setDraftTitle("");
      openPost(created.post_id, true); // 새 글을 글 창으로 바로 보여 준다 (쓰기 창은 주소가 바뀌며 닫힌다)
      // 새 글이 목록에 있어야 창이 뜬다: 좋아요순이면 맨 뒤 쪽에 붙으니 최신순 1쪽으로 옮긴다
      const moved = (topic && topic !== draftTopic) || sort === "popular" || page !== 1;
      if (topic && topic !== draftTopic) setTopic(draftTopic);
      if (sort === "popular") setSort("latest");
      setPage(1);
      if (!moved) await reload();
    });
    return ok;
  };

  // 불러온 글 중 좋아요가 있는 글 5개가 1~5위 (최신순일 때도 같은 기준, 동점이면 최신 글 먼저). 1쪽에서만 찍는다
  const pages = Math.ceil(total / PAGE_SIZE);
  // 쪽 번호는 지금 쪽 둘레로 5개까지만 (글이 많아져도 한 줄)
  const first = Math.max(1, Math.min(page - 2, pages - 4));
  const pageNums = Array.from({ length: Math.min(5, pages) }, (_, i) => first + i);
  // 쪽을 넘기면 일기장 표지가 보이는 위치로 올린다
  const goPage = (n: number) => { setPage(n); document.querySelector(".diary-cover")?.scrollIntoView({ block: "start" }); };
  // '내가 쓴 글'은 내 글만 불러오므로 순위 도장을 찍지 않는다 (전체 인기 글처럼 보이지 않게)
  const top = page > 1 || sort === "mine" ? [] : posts.filter((p) => p.like_count > 0 && !p.is_deleted).sort((a, b) => b.like_count - a.like_count).slice(0, 5);

  // 앱 피드 배치: 다른 사람 글은 위, 글쓰기 칸은 아래(탭바 위)에 고정한다.
  return (
    <>
      {/* 일기장 표지: 맨 위 안내 → 이름표 → 주제·정렬 드롭다운(한 줄) → 증상 주제 119 안내 (2026-12-21) */}
      <DiaryCover top={notices}>
      <div className="sorttabs">
        <select value={topic ?? ""} onChange={(e) => { setTopic((e.target.value || undefined) as CommunityTopic | undefined); setPage(1); }} aria-label="글 주제">
          <option value="">전체</option>
          {TOPICS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
        <select value={sort} onChange={(e) => { setSort(e.target.value as typeof sort); setPage(1); }} aria-label="글 정렬">
          <option value="latest">최신순</option>
          <option value="popular">좋아요순</option>
          <option value="mine">내가 쓴 글</option>
        </select>
      </div>
      {topic === "SYMPTOM" && <Emergency />}
      </DiaryCover>
      {error && <div className="notice warn" role="alert"><span>!</span><span>{error}</span></div>}
      <div className="feed">
        {posts.length === 0 && <p className="sub feed-empty">{sort === "mine" ? "아직 내가 쓴 글이 없어요." : "아직 글이 없어요. 아래에서 첫 글을 남겨 보세요."}</p>}
        {posts.map((p) => (
          <PostCard
            key={p.post_id}
            post={p}
            rank={top.indexOf(p) + 1}
            open={openId === p.post_id}
            onToggle={() => (openId === p.post_id ? closePost() : openPost(p.post_id))}
            onChanged={(next) => setPosts((list) => next ? list.map((x) => (x.post_id === next.post_id ? { ...x, ...next } : x)) : list)}
            onGone={() => { if (openId === p.post_id) closePost(); void reload(); }}
            onError={setError}
            error={openId === p.post_id ? error : ""}
          />
        ))}
      </div>
      {pages > 1 && (
        <nav className="pager" aria-label="일기장 쪽">
          <button disabled={page === 1} onClick={() => goPage(page - 1)} aria-label="앞 쪽">‹</button>
          {pageNums.map((n) => (
            <button key={n} className={n === page ? "on" : ""} aria-current={n === page ? "page" : undefined} onClick={() => goPage(n)}>{n}</button>
          ))}
          <button disabled={page === pages} onClick={() => goPage(page + 1)} aria-label="다음 쪽">›</button>
        </nav>
      )}
      <BlockList onChanged={reload} />
      <Composer
        topic={draftTopic} onTopic={setDraftTopic} title={draftTitle} onTitle={setDraftTitle} value={draft} onChange={setDraft}
        error={error} onSend={submit} canSend={!busy && !!(draftTitle.trim() || draft.trim())} placeholder={`${nickname}(으)로 경험 나누기 (길게 써도 돼요)`}
      />
    </>
  );
}

/** 옛날 일기장 공책 표지. 목록(.feed) 바로 위에 붙여 공책 겉장처럼 보이게 한다 (챌린지 탭 칠판처럼 꾸밈, 2026-12-21). 그림 파일 없이 CSS로만.
 *  화면 제목(h1)도 겸한다. top(이용 상 주의사항·고정 안내)은 이름표 위, children(드롭다운 등)은 이름표 아래에 둔다 */
export function DiaryCover({ top, children }: { top?: ReactNode; children?: ReactNode }) {
  return (
    <header className="diary-cover">
      {top && <div className="dc-body dc-top">{top}</div>}
      <div className="dc-label">
        <h1>일기장</h1>
      </div>
      <p className="dc-name"><span><u>well</u> 학년</span><span><u>loop</u> 반</span><span><u>모두의 일기</u></span></p>
      {children && <div className="dc-body">{children}</div>}
    </header>
  );
}

/** 아래 고정 '일기 쓰기' 버튼 → 누르면 가운데 뜨는 창에 글쓰기 칸(주제·제목 + 본문)이 열린다 (2026-12-21, 글 보기 창과 같은 방식).
 *  올리면 닫히고, 닫아도(나가기·바깥·Esc) 쓰던 글은 남는다. 미리보기 모드는 disabled로 같은 모양을 쓴다. */
export function Composer({ topic, onTopic, title, onTitle, value, onChange, onSend, canSend, placeholder, disabled, error }: {
  topic: CommunityTopic; onTopic: (t: CommunityTopic) => void; title: string; onTitle: (v: string) => void; value: string; onChange: (v: string) => void;
  onSend: () => Promise<boolean> | void; canSend: boolean; placeholder: string; disabled?: boolean; error?: string;
}) {
  // 열림 여부는 주소(?write=1)에 둔다: 글 보기 창처럼 폰·브라우저 '뒤로'로도 닫힌다
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const open = params.get("write") === "1";
  if (!open) {
    return (
      <>
        <div className="composer-spacer short" aria-hidden />
        <button className="writebtn" onClick={() => setParams({ write: "1" }, { state: { fromList: true } })}>✎ 일기 쓰기</button>
      </>
    );
  }
  // 목록에서 연 창이면 뒤로 가기(기록이 쌓이지 않게), 주소로 바로 들어왔으면 ?write만 지운다
  const now = new Date();
  const close = () => ((location.state as { fromList?: boolean } | null)?.fromList ? navigate(-1) : setParams({}, { replace: true }));
  return (
    <>
      <div className="composer-spacer short" aria-hidden />
      <div className="sheet-bg center" onClick={close}>
        {/* 글 보기 창과 같은 일기장 양식: 오늘 날짜 줄(+주제) → '오늘의 중요한 일' 칸에 제목 → 줄 공책 본문 (손글씨) */}
        <div className="sheet post-sheet diary composer-pop" role="dialog" aria-modal="true" aria-labelledby="composer-head" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.key === "Escape" && close()}>
          <div className="post-sheet-head">
            <h2 id="composer-head">일기 쓰기</h2>
            <button className="post-back" onClick={close}>나가기</button>
          </div>
          {topic === "SYMPTOM" && <Emergency />}
          <div className="diary-date">
            서기 <u>{now.getFullYear()}</u> 년 <u>{now.getMonth() + 1}</u> 월 <u>{now.getDate()}</u> 일 ( <u>{"일월화수목금토"[now.getDay()]}</u> 요일 )
            <span>주제 <select className="dc-topic" value={topic} disabled={disabled} onChange={(e) => onTopic(e.target.value as CommunityTopic)} aria-label="글 주제">
              {TOPICS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
            </select></span>
          </div>
          <div className="diary-box">
            <span className="diary-label">오늘의<br />중요한 일</span>
            <input className="diary-title-input" autoFocus value={title} maxLength={40} disabled={disabled} onChange={(e) => onTitle(e.target.value)} placeholder="제목을 적어 주세요" aria-label="글 제목" />
          </div>
          <textarea className="composer-body" rows={8} maxLength={2000} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label="글 내용" />
          {/* REQ-COMM-002 작성 화면 고정 안내 */}
          <p className="composer-note">검사 수치·약 이름·진단·연락처를 쓰면 다른 사람이 볼 수 있어요.</p>
          {error && <div className="notice warn" role="alert"><span>!</span><span>{error}</span></div>}
          <button className="primary" disabled={disabled || !canSend} onClick={() => void onSend()}>올리기</button>
        </div>
      </div>
    </>
  );
}

/** '좋아요' 도장 — 좋아요 1~5위 글 제목 옆에 찍는다. 글 내용을 평가하는 말(참 잘했어요)은 쓰지 않는다 (REQ-COMM-001, #174 리뷰) */
const FLOWER = [0, 72, 144, 216, 288].map((a) => [Math.sin(a * Math.PI / 180) * 5.5, -Math.cos(a * Math.PI / 180) * 5.5]);
function Stamp({ big }: { big?: boolean }) {
  const flower = (x: number, y: number) => <g transform={`translate(${x} ${y})`}>{FLOWER.map(([dx, dy], i) => <circle key={i} cx={dx} cy={dy} r={4.6} />)}<circle r={2.6} fill="#fff" /></g>;
  return (
    <svg className={`good-stamp${big ? " big" : ""}`} viewBox="0 0 100 100" role="img" aria-label="좋아요 많은 글" fill="currentColor">
      <circle cx={50} cy={50} r={45} fill="none" stroke="currentColor" strokeWidth={5} />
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
      {/* 흐린 버튼만 있으면 고장 난 것처럼 보여 왜 못 누르는지 알려 준다 (360px 점검 2026-12-23) */}
      {!done && (value.trim().length < 2 || value.trim() === initial) && (
        <p className="sub" style={{ margin: "6px 0 0", textAlign: "center" }}>{value.trim().length < 2 ? "2자 이상 적으면 누를 수 있어요." : "새 닉네임을 적으면 바꿀 수 있어요."}</p>
      )}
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

function PostCard({ post, rank, open, onToggle, onChanged, onGone, onError, error }: {
  post: CommunityPost; rank: number; open: boolean; onToggle: () => void;
  onChanged: (p: Partial<CommunityPost> & { post_id: number }) => void; onGone: () => void; onError: (m: string) => void;
  /** 창이 목록의 오류 안내를 가리므로 창 안에도 보여 준다 */
  error: string;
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
  // 제목 칸이 생기기 전 글(title 없음)은 본문 첫 줄을 제목 자리에, 나머지를 본문에 보여 준다. 고치면 그대로 제목·본문으로 나뉘어 저장된다(첫 줄이 제목 한도 40자를 넘으면 제목 없이 본문만 고친다).
  const lines = post.content.split("\n");
  const [title, body] = post.is_deleted ? ["작성자가 지운 글이에요.", ""]
    : post.title ? [post.title, post.content] : [lines[0], lines.slice(1).join("\n").trim()];
  const d = new Date(post.created_at);
  const h = d.getHours();

  const row = (
    <button className={`post-row${rank ? " top" : ""}`} aria-haspopup="dialog" onClick={onToggle}>
      <span className="post-date">{d.getMonth() + 1}.{d.getDate()}</span>
      {rank > 0 && <Stamp />}
      {/* 제목이 3~5글자만 보여 수를 제목 아래 줄로 내리고 제목은 두 줄까지 (360px 점검 2026-12-23) */}
      <span className="post-main">
        <span className="post-title">{title}</span>
        <span className="post-count">♥{post.like_count} · 댓글 {post.comment_count}</span>
      </span>
    </button>
  );
  if (!open) return row;

  // 글 보기는 목록 위 가운데에 뜨는 창으로 (2026-12-21, 펼치고 접는 방식이 불편하다는 의견).
  // 닫기: 오른쪽 위 '나가기', 바깥 어두운 곳, Esc, 폰·브라우저 뒤로 → 목록은 그대로라 보던 자리로 돌아간다.
  // 옛날 그림일기 양식: 날짜 줄 → 제목 칸 → 쓴 시각 → 줄 공책 본문 → 아래 칸(좋아요·댓글)
  return (<>
    {row}
    <div className="sheet-bg center" onClick={onToggle}>
    <article className="sheet post-sheet diary" role="dialog" aria-modal="true" aria-labelledby={`post-${post.post_id}-head`} onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.key === "Escape" && onToggle()}>
      <div className="post-sheet-head">
        {/* 창 제목: 쓴 사람 닉네임 (그래서 아래 쓴 시각 줄에 쓴 사람을 다시 적지 않는다).
            지운 글은 서버가 닉네임을 null로 보내므로(services/community.py) 탈퇴한 사용자와 나눠 "삭제된 글"로 (#253 리뷰) */}
        <h2 id={`post-${post.post_id}-head`}>{post.is_deleted ? "삭제된 글" : <><span className="sheet-name">{post.nickname ?? "탈퇴한 사용자"}</span>의 일기</>}</h2>
        <button className="post-back" autoFocus onClick={onToggle}>나가기</button>
      </div>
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
            <button className="link" onClick={async () => (await askConfirm("글을 지울까요? 지운 글은 되돌릴 수 없어요.", { ok: "지우기", danger: true })) && act(async () => { await api.deletePost(post.post_id); onGone(); })}>지우기</button>
          </>}
          {canModerate && <Moderate target={{ post_id: post.post_id }} onDone={onGone} onError={onError} />}
        </div>
      )}

      {error && <div className="notice warn" role="alert"><span>!</span><span>{error}</span></div>}

      {open && detail && (
        <div className="comments">
          <span className="diary-label">댓글<br />{post.comment_count}개</span>
          {detail.comments.map((c) => (
            <div key={c.comment_id} className="comment">
              <div className="comment-head">
                <b style={{ fontSize: "var(--fs-xs)" }}>{c.nickname}</b>
                <span className="sub" style={{ margin: 0, fontSize: "var(--fs-xs)" }}>{when(c.created_at)}{c.edited ? " · 수정됨" : ""}{c.is_hidden ? " · 신고로 숨겨짐(나에게만 보여요)" : ""}</span>
                <span style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
                  {c.is_mine
                    ? <button className="link" onClick={async () => (await askConfirm("댓글을 지울까요?", { ok: "지우기", danger: true })) && act(async () => { await api.deleteComment(c.comment_id); if (detail.is_deleted && detail.comments.length === 1) onGone(); else apply(await api.getPost(post.post_id)); })}>지우기</button>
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
    </div>
  </>);
}

/** 신고(사유 고르기)·작성자 차단 (REQ-COMM-004) */
function Moderate({ target, onDone, onError }: { target: { post_id: number } | { comment_id: number }; onDone: () => void; onError: (m: string) => void }) {
  const [reporting, setReporting] = useState(false);
  const act = async (fn: () => Promise<unknown>, msg: string) => {
    onError("");
    try { await fn(); await tell(msg); onDone(); } catch (e) { onError(errorText(e)); }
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
    <button className="link" onClick={async () => (await askConfirm("이 사용자를 차단할까요? 서로의 글과 댓글이 보이지 않아요.", { ok: "차단", danger: true })) && act(() => api.blockAuthor(target), "차단했어요. 아래 '차단한 사용자'에서 풀 수 있어요.")}>차단</button>
  </>;
}

function BlockList({ onChanged }: { onChanged: () => void }) {
  const [items, setItems] = useState<api.CommunityBlock[] | null>(null);
  const load = () => api.listBlocks().then((r) => setItems(r.items)).catch(() => setItems([]));
  return (
    <details className="card blocklist" onToggle={(e) => (e.currentTarget as HTMLDetailsElement).open && load()}>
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
