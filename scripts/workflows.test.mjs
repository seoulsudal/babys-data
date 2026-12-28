// 워크플로 파일의 정적 검사: 수집 작업들이 같은 시각(UTC 15시대)에 거의 동시에 돌아 같은 브랜치에 올리므로,
// 먼저 올린 쪽이 있으면 나중 쪽의 `git push`가 거절된다(2026-11-12 나들이 수집이 이렇게 실패했다).
// 올리기 전에 `git pull --rebase` 로 이어 붙이는 줄이 있어야 한다.
import test from "node:test";
import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import { resolve, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const DIR = resolve(dirname(fileURLToPath(import.meta.url)), "../.github/workflows");

test("git push 를 하는 워크플로는 올리기 전에 git pull --rebase 로 이어 붙인다", async () => {
  const files = (await readdir(DIR)).filter((f) => f.endsWith(".yml"));
  const pushing = [];
  for (const f of files) {
    const lines = (await readFile(join(DIR, f), "utf8")).split(/\r?\n/);
    const push = lines.findIndex((l) => /^\s*git push\b/.test(l));
    if (push < 0) continue;
    pushing.push(f);
    const rebase = lines.findIndex((l) => /^\s*git pull --rebase origin main\b/.test(l));
    assert.ok(rebase >= 0 && rebase < push, `${f}: git push 앞에 git pull --rebase origin main 이 없다`);
  }
  assert.ok(pushing.length >= 4, `push 하는 워크플로를 ${pushing.length}개만 찾았다(검사가 헛돌고 있다)`);
});

// 공공데이터포털 연결은 배정된 컴퓨터(러너)에 따라 막힌다. 막힌 러너 안에서 기다렸다 다시 하면 소용이 없었다(2026-12-20~27 실패 10건 모두 네 번 다 실패).
// 그래서 실패하면 다음 작업(job)이 새 러너에서 이어받고, 마지막 작업까지 실패해야 전체가 실패한다.
for (const f of ["update-outing.yml", "update-pharmacy.yml", "update-moonlight.yml", "check-vcninfo.yml"]) {
  test(`${f}: 실패하면 새 러너의 다음 작업이 이어받고, 마지막 작업만 실패로 끝난다`, async () => {
    const text = (await readFile(join(DIR, f), "utf8")).replace(/\r\n/g, "\n");
    const jobs = text.slice(text.indexOf("\njobs:\n") + 7).split(/^(?=  [\w-]+:\n)/m).filter((b) => /^  [\w-]+:\n/.test(b));
    const ids = jobs.map((b) => b.match(/^  ([\w-]+):/)[1]);
    assert.equal(ids.length, 4, `작업 ${ids}`);
    assert.ok(!/\bfor wait in\b/.test(text), "같은 러너 안에서 되풀이하는 재시도가 남아 있다");
    assert.ok(text.includes(`continue-on-error: \${{ github.job != '${ids[3]}' }}`), "마지막 작업만 실패로 끝나야 한다");
    assert.match(jobs[0], /^    outputs: &outputs\n      result: \$\{\{ steps\.main\.outcome \}\}/m);
    assert.match(jobs[0], /^    steps: &steps$/m);
    assert.equal(text.match(/^        id: main$/gm)?.length, 1);
    jobs.slice(1).forEach((b, i) => {
      assert.match(b, new RegExp(`^    needs: ${ids[i]}$`, "m"));
      assert.match(b, new RegExp(`^    if: needs\\.${ids[i]}\\.outputs\\.result == 'failure'$`, "m"));
      assert.match(b, /^    outputs: \*outputs$/m);
      assert.match(b, /^    steps: \*steps$/m);
    });
  });
}
