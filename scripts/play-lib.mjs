// 놀이·장난감 자료(docs/play.json) 검사. 앱(PlayJson.kt)과 같은 규칙으로, 하나라도 어기면 파일 전체가 거부된다.
// 이 저장소에는 검수를 마친(review: "approved") 항목만 올린다. 초안은 앱 저장소에만 둔다.
const AREAS = new Set(["fine", "gross", "cognitive", "language", "social", "emotional", "creative", "sensory"]);
const KINDS = new Set(["play", "toy"]);

/** 문제 목록을 돌려준다(빈 배열이면 통과). */
export function checkPlay(data) {
  const errors = [];
  const fail = (m) => errors.push(m);
  if (data?.schema !== 1) fail(`schema 가 1이 아니다: ${data?.schema}`);
  if (Number.isNaN(Date.parse(data?.updatedAt))) fail("updatedAt 이 날짜가 아니다");
  const sources = data?.sources ?? {};
  for (const [id, s] of Object.entries(sources)) {
    if (!s.title?.trim() || !s.publisher?.trim()) fail(`출처 ${id}: 제목·기관 없음`);
    if (!/^https:\/\//.test(s.url ?? "")) fail(`출처 ${id}: https 주소가 아니다`);
  }
  const items = Array.isArray(data?.items) ? data.items : [];
  if (items.length === 0) fail("항목이 없다");
  const ids = new Set();
  for (const it of items) {
    const id = it.id ?? "(번호 없음)";
    if (ids.has(id)) fail(`${id}: 번호 중복`);
    ids.add(id);
    if (it.review !== "approved") fail(`${id}: 검수를 마치지 않은 항목(review=${it.review})`);
    if (!KINDS.has(it.kind)) fail(`${id}: 모르는 종류 ${it.kind}`);
    if (!it.title?.trim()) fail(`${id}: 제목 없음`);
    if (!(Number.isInteger(it.minMonths) && Number.isInteger(it.maxMonths) && it.minMonths >= 0 && it.minMonths < it.maxMonths && it.maxMonths <= 96)) fail(`${id}: 월령 범위`);
    if (!it.areas?.length || it.areas.some((a) => !AREAS.has(a))) fail(`${id}: 영역`);
    if (!it.steps?.length || it.steps.some((s) => !s.text?.trim())) fail(`${id}: 방법 없음`);
    if (!it.sources?.length || it.sources.some((s) => !(s in sources))) fail(`${id}: 출처`);
  }
  for (const it of items) for (const r of it.related ?? []) if (!ids.has(r)) fail(`${it.id}: 없는 관련 항목 ${r}`);
  return errors;
}
