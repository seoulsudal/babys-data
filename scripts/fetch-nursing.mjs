#!/usr/bin/env node
/**
 * 수유정보 알리미 Open API(nursingRoomJSON.do)에서 수유실 목록을 받아 docs/nursing-rooms.json 으로 만든다(BABYS 앱 "수유실" 자료).
 * 앱에는 이 자료가 들어 있지 않고, GitHub Pages 에 게시된 이 파일을 받아 기기에 보관한다(운영기관 통화 요약 2026-12-21).
 *
 * 사용법
 *   node scripts/fetch-nursing.mjs --dry   # 쓰지 않고 요약만 출력(API 호출은 실제로 일어난다)
 *   node scripts/fetch-nursing.mjs
 * 환경변수: SOOYUSIL_API_KEY(필수). 인증키·요청 주소·원본 응답은 로그에 남기지 않는다.
 *
 * 안전장치: 인증 실패·HTML 응답·파싱 오류·빈 목록·번호 충돌·필수값 대량 소실·좌표 전부 없음·지금 게시된 건수의 절반 미만이면 파일을 쓰지 않고 실패한다(마지막 정상본 유지).
 */
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { guardCount, sameItems } from "./outing-lib.mjs";
import { buildItems, extractRows, summarize } from "./nursing-lib.mjs";

const ROOT = process.env.NURSING_ROOT || resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT_FILE = resolve(ROOT, "docs/nursing-rooms.json");
const BASE = process.env.NURSING_API_URL || "https://sooyusil.com/api/nursingRoomJSON.do";
const ATTEMPTS = 3;
const PAUSE_MS = Number(process.env.NURSING_RETRY_PAUSE_MS || 2000);
const DRY = process.argv.slice(2).includes("--dry");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(...a);

const key = (process.env.SOOYUSIL_API_KEY || "").trim();
/** 오류 문구에서 키를 지운다(연결 오류 메시지에 주소가 담길 수 있다). */
const redact = (s) => (key ? String(s).split(key).join("***").split(encodeURIComponent(key)).join("***") : String(s));

async function fetchRows() {
  const url = new URL(BASE);
  url.searchParams.set("confirmApiKey", key);
  let last = "";
  for (let attempt = 1; attempt <= ATTEMPTS; attempt++) {
    try {
      const res = await fetch(url, { headers: { "User-Agent": "babys-data-collector", Accept: "application/json" }, signal: AbortSignal.timeout(30000) });
      const text = await res.text();
      if (res.status >= 500 || res.status === 429) throw new Error(`HTTP ${res.status}`);
      if (res.status !== 200) {
        // 거절 이유를 알 수 있게 서버가 준 안내 글만 짧게 남긴다(키는 지운다, 줄바꿈·태그 제거)
        const why = redact(text).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim().slice(0, 200);
        throw Object.assign(new Error(`HTTP ${res.status}${why ? ` — ${why}` : ""}${res.headers.get("server") ? ` [server: ${res.headers.get("server")}]` : ""}`), { fatal: true });
      }
      let json;
      try { json = JSON.parse(text); } catch { throw Object.assign(new Error("JSON 이 아닌 응답(인증 실패·점검 안내 페이지일 수 있습니다)"), { fatal: true }); }
      const rows = extractRows(json);
      if (!rows) throw Object.assign(new Error("응답에서 시설 목록을 찾지 못했습니다(응답 구조 확인 필요)"), { fatal: true });
      return rows;
    } catch (e) {
      if (e.fatal) throw e;
      last = e?.cause?.code || e?.message || String(e);
      if (attempt < ATTEMPTS) await sleep(PAUSE_MS * 2 ** (attempt - 1));
    }
  }
  throw new Error(`네트워크 오류: ${redact(last).slice(0, 120)} (${ATTEMPTS}회 시도)`);
}

async function main() {
  if (!key) { console.error("SOOYUSIL_API_KEY 가 필요합니다."); process.exit(1); }
  const rows = await fetchRows();
  const { items, skipped } = buildItems(rows);
  const s = summarize(items);
  log(`수유실 ${s.total}곳(건너뜀 ${skipped}) · 좌표 있음 ${s.withCoords} · 전화 없음 ${s.withoutTel} · 건물 내 위치 없음 ${s.withoutPlace}`);
  log("종류/아빠 이용 교차:", JSON.stringify(s.cross));

  let existing = null;
  try { existing = JSON.parse(await readFile(OUT_FILE, "utf8")); } catch { /* 처음 */ }
  const before = existing?.items ?? [];
  if (!guardCount(before.length, items.length)) {
    console.error(`수집 결과(${items.length}건)가 0건이거나 지금 게시된 ${before.length}건의 절반 미만이라 파일을 갱신하지 않습니다.`);
    process.exit(1);
  }
  if (existing && sameItems(items, before)) { log("내용 변경 없음 — 파일을 건드리지 않습니다."); return; }
  if (DRY) { log("--dry: 저장하지 않았다"); return; }
  await mkdir(dirname(OUT_FILE), { recursive: true });
  await writeFile(OUT_FILE, JSON.stringify({ schemaVersion: 1, generatedAt: new Date().toISOString(), items }) + "\n");
  log(`저장: docs/nursing-rooms.json (${items.length}곳)`);
}

main().catch((e) => { console.error(redact(e?.message ?? e)); process.exit(1); });
