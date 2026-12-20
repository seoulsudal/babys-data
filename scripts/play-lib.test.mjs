import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { checkPlay } from "./play-lib.mjs";

// 아래 항목은 검사기 시험용 가상 자료다
const good = () => ({
  schema: 1, updatedAt: "2026-12-20T00:00:00Z",
  sources: { s: { title: "가상 출처", publisher: "가상 기관", url: "https://example.com" } },
  items: [
    { id: "a", kind: "play", title: "까꿍", minMonths: 4, maxMonths: 13, areas: ["social"], steps: [{ text: "가려요" }], sources: ["s"], related: ["t"], review: "approved" },
    { id: "t", kind: "toy", title: "공", minMonths: 6, maxMonths: 37, areas: ["gross"], steps: [{ text: "굴려요" }], sources: ["s"], review: "approved" },
  ],
});

test("규칙에 맞는 승인 자료는 통과한다", () => assert.deepEqual(checkPlay(good()), []));

test("초안·없는 출처·http·없는 관련 항목·중복·월령 범위는 거부한다", () => {
  const cases = [
    (d) => { d.items[0].review = "draft"; },
    (d) => { d.items[0].sources = ["x"]; },
    (d) => { d.sources.s.url = "http://example.com"; },
    (d) => { d.items[0].related = ["zz"]; },
    (d) => { d.items[1].id = "a"; },
    (d) => { d.items[0].maxMonths = 4; },
    (d) => { d.items[0].areas = ["magic"]; },
    (d) => { d.items = []; },
  ];
  for (const change of cases) {
    const d = good();
    change(d);
    assert.ok(checkPlay(d).length > 0, change.toString());
  }
});

test("게시된 docs/play.json 이 있으면 규칙을 지킨다", () => {
  const file = resolve(dirname(fileURLToPath(import.meta.url)), "../docs/play.json");
  if (!existsSync(file)) return;   // 첫 승인 전에는 파일이 없다(앱은 내장본을 쓴다)
  assert.deepEqual(checkPlay(JSON.parse(readFileSync(file, "utf8"))), []);
});
