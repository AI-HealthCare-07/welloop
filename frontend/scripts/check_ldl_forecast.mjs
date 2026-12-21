// LDL-C 값 예측 TS 이식본(src/logic/ldlForecast.ts)이 파이썬 원본(ai_worker/risk_model/ldl_forecast.py forecast())과 같은지 확인한다.
// 기대값: scripts/ldl_forecast_expected.json (만 42~56세 × 폐경 단계 4 × LDL-C 7값 = 420개, 3년까지)
//   다시 만들기: PYTHONPATH=. uv run --group analysis python frontend/scripts/make_ldl_forecast_expected.py
// 실행: cd frontend && npm run check:forecast
import { readFileSync } from "node:fs";
import { build } from "esbuild";

const out = await build({ entryPoints: ["src/logic/ldlForecast.ts"], bundle: true, format: "esm", platform: "node", write: false });
const mod = await import("data:text/javascript;base64," + Buffer.from(out.outputFiles[0].text).toString("base64"));
const { cases } = JSON.parse(readFileSync("scripts/ldl_forecast_expected.json", "utf8"));

let bad = 0;
let maxP = 0;
for (const c of cases) {
  const { age, stage, ldl } = c.in;
  const rows = mod.forecastLdl(age, stage, ldl);
  const p = mod.over160ByYear(age, stage, ldl);
  const pDiff = Math.max(0, ...p.map((v, i) => Math.abs(v - c.p160[i])));
  maxP = Math.max(maxP, pDiff);
  if (JSON.stringify(rows) !== JSON.stringify(c.rows) || p.length !== c.p160.length || pDiff > 1e-4) {
    bad++;
    if (bad <= 5) console.log("다름:", c.in, rows, c.rows, p, c.p160);
  }
}
console.log(`${cases.length}개 중 다름 ${bad}개, 160 이상 가능성 최대 차이 ${maxP.toExponential(2)}`);

// 이전 검사 평균을 더한 화면 후보 (ldl-forecast-v0.3.1-candidate). 기대값: scripts/ldl_forecast_prior_expected.json
const prior = JSON.parse(readFileSync("scripts/ldl_forecast_prior_expected.json", "utf8")).cases;
let badPrior = 0;
for (const c of prior) {
  const rows = mod.forecastLdlPrior(c.in.age, c.in.stage, c.in.ldl, c.in.prior);
  if (JSON.stringify(rows) !== JSON.stringify(c.rows)) {
    badPrior++;
    if (badPrior <= 5) console.log("다름(이전 검사 판):", c.in, rows, c.rows);
  }
}
console.log(`이전 검사 판 ${prior.length}개 중 다름 ${badPrior}개`);
process.exit(bad || badPrior ? 1 : 0);
