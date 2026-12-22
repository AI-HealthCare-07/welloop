// 기록 관리 목록 쪽 단위 조회(src/logic/recordPages.ts)가 고치기·지우기 뒤에도 기록을 빠뜨리거나 두 번 보이지 않는지 확인한다.
// 가짜 서버: 최근 측정순(날짜 내림차순, 같으면 id 내림차순), 쪽 크기 20, 기록 25건.
// 실행: cd frontend && node scripts/check_record_pages.mjs
import { build } from "esbuild";

const out = await build({ entryPoints: ["src/logic/recordPages.ts"], bundle: true, format: "esm", platform: "node", write: false });
const { refetchLoaded, fetchMore } = await import("data:text/javascript;base64," + Buffer.from(out.outputFiles[0].text).toString("base64"));

const SIZE = 20;
const key = (r) => String(r.id);
const day = (n) => new Date(Date.UTC(2026, 0, 1) + n * 86400000).toISOString().slice(0, 10);

function server(n) {
  // id 1이 가장 오래된 기록, id n이 가장 최근
  const db = Array.from({ length: n }, (_, i) => ({ id: i + 1, date: day(i * 2) }));
  const sorted = () => [...db].sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);
  return {
    fetch: async (page, size) => ({ rows: sorted().slice((page - 1) * size, page * size), total: db.length }),
    setDate: (id, date) => { db.find((r) => r.id === id).date = date; },
    remove: (id) => { db.splice(db.findIndex((r) => r.id === id), 1); },
    all: () => sorted().map(key),
  };
}

let bad = 0;
function check(name, cond, detail) {
  if (!cond) { bad++; console.log("실패:", name, detail ?? ""); } else console.log("통과:", name);
}
const noDup = (rows) => new Set(rows.map(key)).size === rows.length;
const sameOrder = (rows, s) => JSON.stringify(rows.map(key)) === JSON.stringify(s.all().slice(0, rows.length));

// 1) 처음 20건 + 더 보기 5건
{
  const s = server(25);
  let p = await refetchLoaded(s.fetch, 0, SIZE, key);
  check("처음 1쪽 20건", p.rows.length === 20 && p.total === 25);
  p = await fetchMore(s.fetch, p.rows, SIZE, key);
  check("더 보기 뒤 25건·중복 없음·서버 순서", p.rows.length === 25 && noDup(p.rows) && sameOrder(p.rows, s));
}

// 2) 1쪽만 본 상태에서 1쪽 기록(가장 최근 id 25)을 가장 오래된 날짜로 정정
{
  const s = server(25);
  let p = await refetchLoaded(s.fetch, 0, SIZE, key);
  s.setDate(25, day(-10));
  p = await refetchLoaded(s.fetch, p.rows.length, SIZE, key);
  check("정정 뒤 1쪽 다시 받기: 20건·서버 순서·옮긴 기록은 1쪽에서 빠짐", p.rows.length === 20 && sameOrder(p.rows, s) && !p.rows.some((r) => r.id === 25));
  p = await fetchMore(s.fetch, p.rows, SIZE, key);
  check("더 보기 뒤 25건 전부·중복 없음·옮긴 기록 마지막", p.rows.length === 25 && noDup(p.rows) && sameOrder(p.rows, s) && p.rows[24].id === 25);
}

// 3) 25건을 다 본 상태에서 2쪽 기록(id 1)을 가장 최근 날짜로 정정
{
  const s = server(25);
  let p = await refetchLoaded(s.fetch, 0, SIZE, key);
  p = await fetchMore(s.fetch, p.rows, SIZE, key);
  s.setDate(1, day(100));
  p = await refetchLoaded(s.fetch, p.rows.length, SIZE, key);
  check("2쪽→1쪽 이동 뒤 25건·중복 없음·서버 순서", p.rows.length === 25 && noDup(p.rows) && sameOrder(p.rows, s) && p.rows[0].id === 1);
}

// 4) 1쪽만 본 상태에서 아직 안 본 2쪽 기록(id 3)을 가장 최근으로 정정 (다른 기기 정정과 같은 경우)
{
  const s = server(25);
  let p = await refetchLoaded(s.fetch, 0, SIZE, key);
  s.setDate(3, day(100));
  p = await refetchLoaded(s.fetch, p.rows.length, SIZE, key);
  p = await fetchMore(s.fetch, p.rows, SIZE, key);
  check("안 본 쪽 기록 이동 뒤 25건 전부·중복 없음", p.rows.length === 25 && noDup(p.rows) && sameOrder(p.rows, s));
}

// 5) 1쪽 기록 삭제 → 21번째 기록이 1쪽으로 당겨짐
{
  const s = server(25);
  let p = await refetchLoaded(s.fetch, 0, SIZE, key);
  const pulled = (await s.fetch(2, SIZE)).rows[0].id;
  s.remove(p.rows[3].id);
  p = await refetchLoaded(s.fetch, p.rows.length, SIZE, key);
  check("삭제 뒤 1쪽 20건·당겨진 기록 포함", p.rows.length === 20 && p.total === 24 && p.rows.some((r) => r.id === pulled) && sameOrder(p.rows, s));
  p = await fetchMore(s.fetch, p.rows, SIZE, key);
  check("삭제 뒤 더 보기 24건 전부·중복 없음", p.rows.length === 24 && noDup(p.rows) && sameOrder(p.rows, s));
}

// 6) 마지막 쪽 기록 삭제 (21건 → 20건): 빈 쪽을 받지 않는다
{
  const s = server(21);
  let p = await refetchLoaded(s.fetch, 0, SIZE, key);
  p = await fetchMore(s.fetch, p.rows, SIZE, key);
  s.remove(p.rows[20].id);
  p = await refetchLoaded(s.fetch, p.rows.length, SIZE, key);
  check("마지막 쪽 비면 20건·더 보기 없음", p.rows.length === 20 && p.total === 20 && sameOrder(p.rows, s));
}

console.log(bad ? `실패 ${bad}건` : "모두 통과");
process.exit(bad ? 1 : 0);
