// 수유정보 알리미 Open API 응답을 BABYS 앱이 읽는 모양(docs/nursing-rooms.json)으로 바꾸는 순수 함수들.
// 주의: 아래 필드명은 공개 명세(https://www.sooyusil.com/home/39.htm) 기준이다. 인증을 거친 실제 응답으로 최상위 경로·배열 구조·좌표 키를 확인하기 전까지는
// 가능한 모양을 모두 받아 주되, 좌표를 끝내 찾지 못하면 게시를 중단한다(extractCoords / checkCoverage).

const SIDO = [
  ["서울", /^서울/], ["경기", /^경기/], ["인천", /^인천/], ["부산", /^부산/], ["대구", /^대구/], ["광주", /^광주/], ["대전", /^대전/], ["울산", /^울산/],
  ["세종", /^세종/], ["강원", /^강원/], ["충북", /^충청?북/], ["충남", /^충청?남/], ["전북", /^전라?북|^전북/], ["전남", /^전라?남|^전남/],
  ["경북", /^경상?북/], ["경남", /^경상?남/], ["제주", /^제주/],
];

/** 시도 이름을 앱의 짧은 이름으로("서울특별시"→"서울", "전북특별자치도"→"전북"). 모르면 null. */
export function sidoOf(name) {
  const t = String(name ?? "").trim();
  return SIDO.find(([, re]) => re.test(t))?.[0] ?? null;
}

/** "전남광주통합특별시"는 광주(자치구)와 전남(시·군)이 한 이름이라 시군구로 나눈다. 아니면 일반 규칙. */
function sidoOfRow(row) {
  const zone = String(row.zoneName ?? "").trim();
  if (/^전남광주/.test(zone)) return /구$/.test(String(row.cityName ?? "").trim()) ? "광주" : "전남";
  return sidoOf(zone);
}

const str = (v) => (v == null ? "" : String(v).trim());

/** 응답 본문 객체에서 시설 배열을 찾는다(명세의 roomList/room 이거나 그 변형). 못 찾으면 null. */
export function extractRows(json) {
  if (Array.isArray(json)) return json;
  if (!json || typeof json !== "object") return null;
  for (const key of ["roomList", "room", "rooms", "items", "list", "data", "result", "response", "body"]) {
    if (json[key] == null) continue;
    const v = json[key];
    if (Array.isArray(v)) return v;
    const inner = extractRows(v);
    if (inner) return inner;
    if (typeof v === "object" && ("roomNo" in v || "roomName" in v)) return [v];   // 한 건뿐이면 객체로 오는 API 가 있다
  }
  // 최상위 키 이름을 모를 때: roomNo 를 가진 객체의 배열이면 그것이 목록이다
  for (const v of Object.values(json)) if (Array.isArray(v) && v.some((r) => r && typeof r === "object" && "roomNo" in r)) return v;
  return null;
}

const LAT_KEYS = /^(gps)?(lat|latitude|wgs84lat|ycoord|ypos|y)$/i;   // 실제 응답: gpsLat
const LNG_KEYS = /^(gps)?(lng|lon|long|longitude|wgs84lon|xcoord|xpos|x)$/i;   // 실제 응답: gpsLong

/** 한 행에서 위도·경도를 찾는다(범위·뒤바뀜 검증 포함). 못 찾거나 이상하면 null. 키 이름 이외의 값은 로그에 쓰지 않는다. */
export function extractCoords(row) {
  const latKey = Object.keys(row).find((k) => LAT_KEYS.test(k));
  const lngKey = Object.keys(row).find((k) => LNG_KEYS.test(k));
  if (!latKey || !lngKey) return null;
  const lat = Number(row[latKey]), lng = Number(row[lngKey]);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (lat >= 33 && lat <= 39 && lng >= 124 && lng <= 132) return { lat, lng };
  return null;   // 0, 범위 밖, 위·경도가 뒤바뀐 값은 좌표 없음으로 본다
}

/** 코드와 이름이 충돌하면 미확인(null). */
function fatherOf(code, nm) {
  const c = str(code), n = str(nm);
  const byCode = c === "1" ? true : c === "0" ? false : null;
  const byName = /불가/.test(n) ? false : /가능/.test(n) ? true : null;
  if (byCode !== null && byName !== null && byCode !== byName) return null;
  return byCode ?? byName;
}

function typeOf(code) {
  const c = str(code);
  return c === "3" ? "family" : c === "4" ? "breast" : null;
}

/** 휴대전화 등은 쓰지 않는다. 걸 수 있는 번호만. */
function telOf(v) {
  const t = str(v);
  if (!/^[-0-9+() ]+$/.test(t)) return null;
  const digits = t.replace(/\D/g, "");
  return digits.length >= 7 && !digits.startsWith("01") ? t : null;
}

/** 한 행을 앱 항목으로. 번호·이름·주소·시도 중 하나라도 없으면 null. 같은 건물의 다른 방은 번호가 달라 합치지 않는다. */
export function nursingItem(row) {
  const id = str(row.roomNo), name = str(row.roomName), address = str(row.address);
  const sido = sidoOfRow(row) ?? sidoOf(address);
  if (!id || !name || !address || !sido) return null;
  const item = { id, name, type: typeOf(row.roomTypeCode), father: fatherOf(row.fatherUseCode, row.fatherUseNm), address, sido };
  const place = str(row.location);
  if (place) item.place = place;
  const sigungu = str(row.cityName);
  if (sigungu) item.sigungu = sigungu;
  const tel = telOf(row.managerTelNo);
  if (tel) item.tel = tel;
  const c = extractCoords(row);
  if (c) { item.lat = c.lat; item.lng = c.lng; }
  return item;
}

/** 전체를 변환하고 검증한다. 번호 충돌·필수값 대량 소실·좌표 전부 없음이면 throw (이때 기존 파일을 덮어쓰지 않는다). */
export function buildItems(rows) {
  const items = [];
  const seen = new Set();
  let skipped = 0;
  for (const row of rows) {
    const it = row && typeof row === "object" ? nursingItem(row) : null;
    if (!it) { skipped++; continue; }
    if (seen.has(it.id)) throw new Error(`번호가 겹칩니다(건수만 알림): ${it.id}`);
    seen.add(it.id);
    items.push(it);
  }
  if (items.length === 0) throw new Error("쓸 수 있는 항목이 없습니다");
  if (skipped * 10 > rows.length) throw new Error(`필수 항목이 비어 건너뛴 행이 너무 많습니다: ${rows.length}건 중 ${skipped}건`);
  if (!items.some((i) => i.lat != null)) throw new Error("좌표를 하나도 찾지 못했습니다 — 응답의 좌표 키 매핑을 먼저 확인하세요");
  items.sort((a, b) => a.id.localeCompare(b.id, "en", { numeric: true }));
  return { items, skipped };
}

/** 사람이 읽는 요약(릴리스 전 점검용: 전체 건수·좌표 비율·종류별·아빠 이용별 교차·전화·상세위치 누락). 시설 이름·주소는 담지 않는다. */
export function summarize(items) {
  const count = (f) => items.filter(f).length;
  const cross = {};
  for (const i of items) { const k = `${i.type ?? "미확인"}/${i.father == null ? "미확인" : i.father ? "가능" : "불가"}`; cross[k] = (cross[k] ?? 0) + 1; }
  return { total: items.length, withCoords: count((i) => i.lat != null), withoutTel: count((i) => !i.tel), withoutPlace: count((i) => !i.place), cross };
}
