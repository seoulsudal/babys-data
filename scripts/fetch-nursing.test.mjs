// 수유실 수집 스크립트를 가짜 서버(127.0.0.1)로 검증한다 — 인증키·네트워크 없이 임시 폴더에서. 시설·좌표·번호는 모두 가상 값이다.
import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { spawn } from "node:child_process";
import { mkdtemp, mkdir, writeFile, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { buildItems, extractCoords, extractRows, nursingItem, sidoOf } from "./nursing-lib.mjs";

const SCRIPT = resolve(dirname(fileURLToPath(import.meta.url)), "fetch-nursing.mjs");
const KEY = "TESTKEY-abc123";

const row = (no, extra = {}) => ({
  roomNo: String(no), roomName: `가상시설${no}`, roomTypeCode: "3", roomTypeName: "가족수유실", fatherUseCode: "1", fatherUseNm: "가능",
  location: "5층 매장 옆", address: `서울특별시 가나구 가상로 ${no}`, zoneName: "서울특별시", cityName: "가나구", townName: "가상로",
  managerTelNo: "02-000-0000", latitude: "37.5", longitude: "127.0", ...extra,
});
const LIST = [row(1), row(2, { roomTypeCode: "4", fatherUseCode: "0", fatherUseNm: "불가" }), row(3, { managerTelNo: "" }), row(4), row(5)];

function fakeServer(mode = "ok", body = LIST) {
  const seen = { urls: [] };
  const server = http.createServer((req, res) => {
    seen.urls.push(req.url);
    if (mode === "down") return req.socket.destroy();
    if (mode === "html") { res.setHeader("content-type", "text/html"); return res.end("<html>점검 중</html>"); }
    if (mode === "badkey") { res.statusCode = 401; return res.end("{}"); }
    if (mode === "forbidden") { res.statusCode = 403; res.setHeader("server", "fake-waf"); return res.end(`<html><body>Access Denied ${"A".repeat(140)} ${req.url}</body></html>`); }
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify(mode === "wrapped" ? { roomList: { room: body } } : body));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok({ server, seen, port: server.address().port })));
}

async function setup(baselineCount) {
  const root = await mkdtemp(join(tmpdir(), "nursing-fetch-"));
  await mkdir(join(root, "docs"), { recursive: true });
  if (baselineCount != null) {
    const items = Array.from({ length: baselineCount }, (_, i) => ({ id: `old-${i}`, name: `옛 ${i}`, type: null, father: null, address: "서울", sido: "서울" }));
    await writeFile(join(root, "docs/nursing-rooms.json"), JSON.stringify({ schemaVersion: 1, generatedAt: "2026-01-01T00:00:00.000Z", items }));
  }
  return root;
}

function run(root, port, env = {}) {
  return new Promise((ok) => {
    const child = spawn(process.execPath, [SCRIPT], {
      env: { ...process.env, NURSING_ROOT: root, NURSING_API_URL: `http://127.0.0.1:${port}/api/nursingRoomJSON.do`, SOOYUSIL_API_KEY: KEY, NURSING_RETRY_PAUSE_MS: "10", ...env },
    });
    let out = "";
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (out += d));
    child.on("close", (code) => ok({ code, out }));
  });
}

const read = async (root) => JSON.parse(await readFile(join(root, "docs/nursing-rooms.json"), "utf8"));

test("정상 수집: 앱 모양 파일을 쓰고 로그에 키가 없다", async () => {
  const { server, port } = await fakeServer();
  const root = await setup();
  try {
    const r = await run(root, port);
    assert.equal(r.code, 0, r.out);
    assert.ok(!r.out.includes(KEY), "로그에 인증키가 있다");
    const f = await read(root);
    assert.equal(f.schemaVersion, 1);
    assert.equal(f.items.length, 5);
    assert.deepEqual(f.items[0], { id: "1", name: "가상시설1", type: "family", father: true, address: "서울특별시 가나구 가상로 1", sido: "서울", place: "5층 매장 옆", sigungu: "가나구", tel: "02-000-0000", lat: 37.5, lng: 127.0 });
    assert.equal(f.items[1].type, "breast"); assert.equal(f.items[1].father, false);
    assert.equal(f.items[2].tel, undefined);   // 공란이면 전화 없음
    assert.ok(!JSON.stringify(f).includes(KEY));
  } finally { server.close(); await rm(root, { recursive: true, force: true }); }
});

test("roomList/room 으로 감싼 응답도 읽는다", async () => {
  const { server, port } = await fakeServer("wrapped");
  const root = await setup();
  try { const r = await run(root, port); assert.equal(r.code, 0, r.out); assert.equal((await read(root)).items.length, 5); }
  finally { server.close(); await rm(root, { recursive: true, force: true }); }
});

test("HTML·인증 실패·연결 끊김이면 실패하고 기존 파일을 그대로 둔다", async () => {
  for (const mode of ["html", "badkey", "down"]) {
    const { server, port } = await fakeServer(mode);
    const root = await setup(5);
    try {
      const before = await readFile(join(root, "docs/nursing-rooms.json"), "utf8");
      const r = await run(root, port);
      assert.notEqual(r.code, 0, `${mode}: 실패해야 한다`);
      assert.ok(!r.out.includes(KEY), `${mode}: 로그에 키가 있다`);
      assert.equal(await readFile(join(root, "docs/nursing-rooms.json"), "utf8"), before, `${mode}: 기존 파일이 바뀌었다`);
    } finally { server.close(); await rm(root, { recursive: true, force: true }); }
  }
});

test("빈 목록·번호 충돌·좌표 전부 없음·절반 미만이면 게시하지 않는다", async () => {
  const cases = {
    empty: [], dup: [row(1), row(1)],
    nocoords: [row(1, { latitude: undefined, longitude: undefined }), row(2, { latitude: undefined, longitude: undefined })],
  };
  for (const [name, body] of Object.entries(cases)) {
    const { server, port } = await fakeServer("ok", body);
    const root = await setup(1)   // 건수 가드에 먼저 걸리지 않게 기준을 1건으로: 각 규칙이 따로 막는지 본다;
    try {
      const before = await readFile(join(root, "docs/nursing-rooms.json"), "utf8");
      const r = await run(root, port);
      assert.notEqual(r.code, 0, `${name}: 실패해야 한다`);
      assert.equal(await readFile(join(root, "docs/nursing-rooms.json"), "utf8"), before, `${name}: 기존 파일이 바뀌었다`);
    } finally { server.close(); await rm(root, { recursive: true, force: true }); }
  }
  const { server, port } = await fakeServer("ok", [row(1)]);
  const root = await setup(5);
  try { assert.notEqual((await run(root, port)).code, 0); } finally { server.close(); await rm(root, { recursive: true, force: true }); }
});

test("같은 내용이면 파일을 다시 쓰지 않는다", async () => {
  const { server, port } = await fakeServer();
  const root = await setup();
  try {
    await run(root, port);
    const first = await readFile(join(root, "docs/nursing-rooms.json"), "utf8");
    const r = await run(root, port);
    assert.equal(r.code, 0); assert.match(r.out, /내용 변경 없음/);
    assert.equal(await readFile(join(root, "docs/nursing-rooms.json"), "utf8"), first);
  } finally { server.close(); await rm(root, { recursive: true, force: true }); }
});

test("키가 없으면 시작하지 않는다", async () => {
  const root = await setup();
  try { const r = await run(root, 1, { SOOYUSIL_API_KEY: "" }); assert.notEqual(r.code, 0); } finally { await rm(root, { recursive: true, force: true }); }
});

test("변환 규칙: 종류·아빠 이용·시도·좌표·전화", () => {
  assert.equal(nursingItem(row(1, { roomTypeCode: "9" })).type, null);
  assert.equal(nursingItem(row(1, { fatherUseCode: "1", fatherUseNm: "불가" })).father, null);   // 코드와 이름 충돌
  assert.equal(nursingItem(row(1, { fatherUseCode: "", fatherUseNm: "가능" })).father, true);
  assert.equal(nursingItem(row(1, { fatherUseCode: "", fatherUseNm: "" })).father, null);
  assert.equal(sidoOf("전북특별자치도"), "전북"); assert.equal(sidoOf("경기도"), "경기"); assert.equal(sidoOf("제주특별자치도"), "제주"); assert.equal(sidoOf("없는곳"), null);
  assert.equal(extractCoords({ latitude: "0", longitude: "0" }), null);
  assert.equal(extractCoords({ latitude: "127.0", longitude: "37.5" }), null);   // 뒤바뀜
  assert.deepEqual(extractCoords({ lat: 37.5, lng: 127 }), { lat: 37.5, lng: 127 });
  assert.equal(nursingItem(row(1, { managerTelNo: "010-1234-5678" })).tel, undefined);
  assert.equal(nursingItem(row(1, { address: "" })), null);
});

test("같은 주소의 다른 방은 합치지 않는다", () => {
  const { items } = buildItems([row(1, { address: "서울특별시 가나구 같은주소 1" }), row(2, { address: "서울특별시 가나구 같은주소 1" })]);
  assert.equal(items.length, 2);
});

test("실제 응답 모양: gpsLat/gpsLong 문자열 좌표, 알 수 없는 최상위 키의 배열, 전남광주통합특별시", () => {
  const row = { roomNo: "4159", roomName: "가상건강센터", cityName: "광양시", zoneName: "전남광주통합특별시", townName: "성황3길", roomTypeCode: "3", roomTypeName: "가족수유실",
    managerTelNo: "061-797-4894", address: "전남광주통합특별시 광양시 성황3길 19", location: "2층 복도 끝", fatherUseCode: "1", fatherUseNm: "아빠이용가능", gpsLat: "34.9375541868844", gpsLong: "127.677824594904" };
  assert.deepEqual(extractCoords(row), { lat: 34.9375541868844, lng: 127.677824594904 });
  assert.equal(nursingItem(row).sido, "전남");
  assert.equal(nursingItem({ ...row, roomNo: "9", cityName: "광산구", address: "전남광주통합특별시 광산구 가상로 1" }).sido, "광주");
  assert.equal(nursingItem({ ...row, zoneName: "전북특별자치도", address: "전북특별자치도 김제시 1" }).sido, "전북");
  assert.deepEqual(extractRows({ resultCode: "00", whateverName: [row] }), [row]);
  assert.equal(extractRows({ resultCode: "00", note: "없음" }), null);
});

test("403이면 서버가 준 거절 이유를 로그에 남기되 키는 가린다", async () => {
  const { server, port } = await fakeServer("forbidden");
  const root = await setup(5);
  try {
    const r = await run(root, port);
    assert.notEqual(r.code, 0);
    assert.match(r.out, /HTTP 403/);
    assert.match(r.out, /Access Denied/);
    assert.match(r.out, /fake-waf/);
    assert.ok(!r.out.includes("TESTKE"), "로그에 키(일부 포함)가 있다");
  } finally { server.close(); await rm(root, { recursive: true, force: true }); }
});
