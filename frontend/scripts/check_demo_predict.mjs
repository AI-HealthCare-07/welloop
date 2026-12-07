// 시연 추론 TS 이식본(src/logic/demoPredict.ts)이 파이썬 원본(ai_worker/demo/predict.py)과 같은 결과를 내는지 확인한다.
// 기대값: scripts/demo_predict_expected.json (파이썬 모듈로 만든 2,244개 입력: 나이·폐경 단계·LDL-C·측정 방법·제외 조건 조합 2,164개 + 백분위가 x.5로 떨어지는 반올림 경계 80개)
// 실행: cd frontend && npm install && npm run check:demo
import { readFileSync } from "node:fs";
import { build } from "esbuild";

const out = await build({
  entryPoints: ["src/logic/demoPredict.ts"],
  bundle: true,
  format: "esm",
  platform: "node",
  write: false,
});
const mod = await import("data:text/javascript;base64," + Buffer.from(out.outputFiles[0].text).toString("base64"));
const { cases } = JSON.parse(readFileSync("scripts/demo_predict_expected.json", "utf8"));

let bad = 0;
let maxDiff = 0;
for (const c of cases) {
  const r = mod.predictDemo(c.in);
  const diff = c.probability == null ? 0 : Math.abs((r.probability ?? NaN) - c.probability);
  maxDiff = Math.max(maxDiff, diff || 0);
  const same =
    r.branch === c.branch &&
    JSON.stringify(r.reasons.map((x) => x.code)) === JSON.stringify(c.codes) &&
    (c.probability == null ? r.probability == null : diff <= 1e-4) &&
    (r.ldlPercentile?.rank ?? null) === c.rank &&
    (r.ldlPercentile?.table ?? null) === c.table &&
    (c.contrib == null ? r.contributions == null : r.contributions.items.every((it, i) => Math.abs(it.value - c.contrib[i]) <= 1e-4));
  if (!same) {
    bad++;
    if (bad <= 5) console.log("다름:", JSON.stringify(c.in), { ts: { branch: r.branch, p: r.probability, rank: r.ldlPercentile?.rank }, py: { branch: c.branch, p: c.probability, rank: c.rank } });
  }
}
console.log(`${cases.length}개 중 다름 ${bad}개, 확률 최대 차이 ${maxDiff.toExponential(2)}`);
process.exit(bad ? 1 : 0);
