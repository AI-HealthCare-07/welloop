// 기록 관리 목록의 쪽(page) 단위 조회 (REQ-LOG-005, SR-037). 서버 정렬(최근 측정순)을 그대로 따른다.
// 고치기·지우기로 쪽 경계가 바뀌면 이미 보여 준 쪽 수만큼 1쪽부터 서버 기준으로 다시 받아
// 기록이 빠지거나 두 번 보이지 않게 한다. 확인: node scripts/check_record_pages.mjs

export type PageResult<R> = { rows: R[]; total: number };
export type PageFetcher<R> = (page: number, size: number) => Promise<PageResult<R>>;

function appendUnique<R>(have: R[], more: R[], keyOf: (r: R) => string): R[] {
  const seen = new Set(have.map(keyOf));
  const out = [...have];
  for (const r of more) {
    const k = keyOf(r);
    if (!seen.has(k)) { seen.add(k); out.push(r); }
  }
  return out;
}

/** 지금까지 보여 준 개수(loaded)를 덮는 쪽을 1쪽부터 다시 받는다. 처음 불러올 때는 loaded = 0 */
export async function refetchLoaded<R>(fetch: PageFetcher<R>, loaded: number, size: number, keyOf: (r: R) => string): Promise<PageResult<R>> {
  const pages = Math.max(1, Math.ceil(loaded / size));
  let rows: R[] = [];
  let total = 0;
  for (let p = 1; p <= pages; p++) {
    const r = await fetch(p, size);
    total = r.total;
    rows = appendUnique(rows, r.rows, keyOf);
    if (p * size >= r.total) break;
  }
  return { rows, total };
}

/** 더 보기: 받은 개수 다음 쪽. 겹치는 줄(동시에 바뀐 경우)은 걸러 낸다 */
export async function fetchMore<R>(fetch: PageFetcher<R>, have: R[], size: number, keyOf: (r: R) => string): Promise<PageResult<R>> {
  const next = await fetch(Math.floor(have.length / size) + 1, size);
  return { rows: appendUnique(have, next.rows, keyOf), total: next.total };
}
