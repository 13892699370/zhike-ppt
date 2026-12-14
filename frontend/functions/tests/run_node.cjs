#!/usr/bin/env node
// 云端讲稿规则测试的 Node 运行器。
//
// 环境限制：本机没有 Deno，无法直接运行 Edge Function 的 Deno 测试；
// 这里用 Node + sucrase 把 frontend/functions/*.ts 转译成 CommonJS 后执行，
// 规则真值仍然来自真实 frontend/components/SlideView.tsx 的 SSR（复用
// backend/tests/ssr/render_slideview.cjs），不修改任何前端源码。
//
// 用法（在任意目录）：
//   node frontend/functions/tests/run_node.cjs [--fixture <fixture.json>] [--json out.json]
//        [--no-verify-dom] [--bench] [--bench-iterations 300] [--filter <子串>]
//
// 不指定 --fixture 时调用 backend/scripts/export_lecture_target_cases.py 只读导出。
const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");
const { spawnSync } = require("child_process");

const FUNCTIONS_DIR = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(FUNCTIONS_DIR, "..", "..");
const BACKEND_DIR = path.join(REPO_ROOT, "backend");
const SLIDEVIEW = path.join(REPO_ROOT, "frontend", "components", "SlideView.tsx");
const RENDER_SCRIPT = path.join(BACKEND_DIR, "tests", "ssr", "render_slideview.cjs");
const EXPORTER = path.join(BACKEND_DIR, "scripts", "export_lecture_target_cases.py");
const NODE_MODULES = path.join(REPO_ROOT, "frontend", "node_modules");

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (!token.startsWith("--")) continue;
    const key = token.slice(2);
    const next = argv[i + 1];
    if (next === undefined || next.startsWith("--")) {
      args[key] = true;
    } else {
      args[key] = next;
      i += 1;
    }
  }
  return args;
}

const args = parseArgs(process.argv.slice(2));

// 测试期间必须没有任何真实模型凭证，避免误调用真实 LLM。
for (const name of ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "TTS_MODEL"]) {
  delete process.env[name];
}

function fail(message) {
  console.error(message);
  process.exit(1);
}

function resolvePython() {
  const candidates = [
    process.env.PYTHON,
    "C:\\Users\\Admin\\AppData\\Local\\Programs\\Python\\Python312\\python.exe",
    "python3",
    "python",
  ].filter(Boolean);
  for (const candidate of candidates) {
    const probe = spawnSync(candidate, ["-c", "print(1)"], { encoding: "utf8" });
    if (probe.status === 0 && String(probe.stdout).trim() === "1") return candidate;
  }
  return null;
}

function generateFixture() {
  const python = resolvePython();
  if (!python) fail("找不到可用的 Python，无法导出 fixture；请用 --fixture 传入已导出的 fixture.json");
  const out = path.join(os.tmpdir(), "lecture_target_fixture.json");
  const env = { ...process.env, PYTHONIOENCODING: "utf-8" };
  const proc = spawnSync(python, [EXPORTER, "--out", out], { cwd: BACKEND_DIR, encoding: "utf8", env });
  if (proc.status !== 0) fail(`导出 fixture 失败：\n${proc.stderr || proc.stdout}`);
  return out;
}

function sha256(file) {
  return crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
}

function verifyDom(fixture) {
  const workdir = fs.mkdtempSync(path.join(os.tmpdir(), "lecture_dom_verify_"));
  const casesPath = path.join(workdir, "cases.json");
  const outPath = path.join(workdir, "dom_refs.json");
  const payload = fixture.cases.map((c) => ({
    name: c.name,
    slide: c.slide,
    deckTitle: c.deckTitle,
    audience: c.audience,
    index: c.index,
    total: c.total,
  }));
  fs.writeFileSync(casesPath, JSON.stringify(payload), "utf8");

  const env = { ...process.env, NODE_PATH: NODE_MODULES };
  const proc = spawnSync(
    process.execPath,
    [RENDER_SCRIPT, casesPath, outPath, SLIDEVIEW, workdir],
    { encoding: "utf8", env, cwd: workdir },
  );
  if (proc.status !== 0) fail(`真实 SlideView SSR 失败：\n${proc.stderr || proc.stdout}`);

  const dom = JSON.parse(fs.readFileSync(outPath, "utf8"));
  const mismatches = [];
  for (const c of fixture.cases) {
    const fresh = dom[c.name];
    if (!fresh) {
      mismatches.push(`${c.name}：SSR 缺少结果`);
      continue;
    }
    if (JSON.stringify(fresh.unique) !== JSON.stringify(c.dom)) {
      mismatches.push(`${c.name}：fixture [${c.dom.join(",")}] vs SSR [${fresh.unique.join(",")}]`);
    }
  }
  fs.rmSync(workdir, { recursive: true, force: true });
  return { cases: fixture.cases.length, mismatches };
}

function rewriteRequires(code) {
  return code.replace(/require\((["'])(\.{1,2}\/[^"']+?)\.ts\1\)/g, "require($1$2.cjs$1)");
}

function ensureAllowedTargetsExport(src) {
  const exported =
    /export\s+(?:async\s+)?(?:function|const|let|var)\s+allowedTargets\b/.test(src) ||
    /export\s*\{[^}]*\ballowedTargets\b[^}]*\}/.test(src);
  return exported ? src : `${src}\nexport { allowedTargets };\n`;
}

function transpileAll(workdir) {
  const { transform } = require("sucrase");
  const outFunctions = path.join(workdir, "functions");
  const outTests = path.join(outFunctions, "tests");
  fs.mkdirSync(outTests, { recursive: true });

  const rewrite = rewriteRequires;

  const emitted = [];
  const sourceFiles = fs
    .readdirSync(FUNCTIONS_DIR)
    .filter((f) => f.endsWith(".ts") && f !== "index.ts")
    .sort();
  for (const file of sourceFiles) {
    const srcPath = path.join(FUNCTIONS_DIR, file);
    let src = fs.readFileSync(srcPath, "utf8");
    if (file === "lecture.ts") src = ensureAllowedTargetsExport(src);
    const { code } = transform(src, {
      transforms: ["typescript", "imports"],
      filePath: srcPath,
      production: true,
    });
    const outPath = path.join(outFunctions, file.replace(/\.ts$/, ".cjs"));
    fs.writeFileSync(outPath, rewrite(code), "utf8");
    emitted.push(path.basename(outPath));
  }

  const testDir = path.join(FUNCTIONS_DIR, "tests");
  const allTestFiles = fs
    .readdirSync(testDir)
    .filter((f) => f.endsWith(".ts"))
    .sort();
  const testFiles = allTestFiles.filter((f) => f.endsWith(".test.ts"));
  for (const file of allTestFiles) {
    const srcPath = path.join(testDir, file);
    const src = fs.readFileSync(srcPath, "utf8");
    const { code } = transform(src, {
      transforms: ["typescript", "imports"],
      filePath: srcPath,
      production: true,
    });
    const outPath = path.join(outTests, file.replace(/\.ts$/, ".cjs"));
    fs.writeFileSync(outPath, rewrite(code), "utf8");
    emitted.push(`tests/${path.basename(outPath)}`);
  }
  return { outFunctions, outTests, testFiles, emitted };
}

function transpileBaseline(workdir, baselinePath) {
  const { transform } = require("sucrase");
  const src = ensureAllowedTargetsExport(fs.readFileSync(baselinePath, "utf8"));
  const { code } = transform(src, {
    transforms: ["typescript", "imports"],
    filePath: baselinePath,
    production: true,
  });
  const outPath = path.join(workdir, "functions", "lecture_baseline.cjs");
  fs.writeFileSync(outPath, rewriteRequires(code), "utf8");
  return require(outPath);
}

function summarize(samples, cases) {
  const sorted = [...samples].sort((a, b) => a - b);
  const mean = sorted.reduce((acc, v) => acc + v, 0) / sorted.length;
  return {
    meanMs: Number(mean.toFixed(4)),
    medianMs: Number(sorted[Math.floor(sorted.length / 2)].toFixed(4)),
    minMs: Number(sorted[0].toFixed(4)),
    maxMs: Number(sorted[sorted.length - 1].toFixed(4)),
    perCallNs: Number(((mean * 1e6) / cases).toFixed(1)),
  };
}

/** 同一进程内交替计时，避免两次独立运行的 JIT / 机器状态差异。 */
function benchCompare(baselineModule, currentModule, fixture, iterations) {
  const cases = fixture.cases;
  for (let i = 0; i < 30; i += 1) {
    for (const c of cases) {
      baselineModule.allowedTargets(c.slide);
      currentModule.allowedTargets(c.slide);
    }
  }
  const baseSamples = [];
  const curSamples = [];
  for (let i = 0; i < iterations; i += 1) {
    let t0 = process.hrtime.bigint();
    for (const c of cases) baselineModule.allowedTargets(c.slide);
    let t1 = process.hrtime.bigint();
    baseSamples.push(Number(t1 - t0) / 1e6);

    t0 = process.hrtime.bigint();
    for (const c of cases) currentModule.allowedTargets(c.slide);
    t1 = process.hrtime.bigint();
    curSamples.push(Number(t1 - t0) / 1e6);
  }

  let changedCases = 0;
  for (const c of cases) {
    const a = JSON.stringify(baselineModule.allowedTargets(c.slide));
    const b = JSON.stringify(currentModule.allowedTargets(c.slide));
    if (a !== b) changedCases += 1;
  }

  const baseline = summarize(baseSamples, cases.length);
  const current = summarize(curSamples, cases.length);
  return {
    iterations,
    casesPerIteration: cases.length,
    baseline,
    current,
    currentVsBaselineMean: Number((current.meanMs / baseline.meanMs).toFixed(3)),
    changedCases,
  };
}

function bench(lectureModule, fixture, iterations) {
  const cases = fixture.cases;
  for (let i = 0; i < 30; i += 1) {
    for (const c of cases) lectureModule.allowedTargets(c.slide);
  }
  const samples = [];
  for (let i = 0; i < iterations; i += 1) {
    const t0 = process.hrtime.bigint();
    for (const c of cases) lectureModule.allowedTargets(c.slide);
    const t1 = process.hrtime.bigint();
    samples.push(Number(t1 - t0) / 1e6);
  }
  return { iterations, casesPerIteration: cases.length, ...summarize(samples, cases.length) };
}

async function main() {
  const fixturePath = args.fixture ? path.resolve(String(args.fixture)) : generateFixture();
  if (!fs.existsSync(fixturePath)) fail(`fixture 不存在：${fixturePath}`);
  const fixture = JSON.parse(fs.readFileSync(fixturePath, "utf8"));

  const slideviewSha256 = sha256(SLIDEVIEW);
  let domVerify = { cases: 0, mismatches: [] };
  if (!args["no-verify-dom"]) {
    domVerify = verifyDom(fixture);
  }

  const workdir = fs.mkdtempSync(path.join(os.tmpdir(), "lecture_rules_"));
  const { outFunctions, outTests, testFiles } = transpileAll(workdir);

  const harness = require(path.join(outTests, "harness.cjs"));
  harness.setFixture(fixture);
  harness.setRunnerInfo({
    slideviewSha256,
    domVerified: !args["no-verify-dom"],
    domCases: domVerify.cases,
    domMismatches: domVerify.mismatches,
  });

  for (const file of testFiles) {
    require(path.join(outTests, file.replace(/\.ts$/, ".cjs")));
  }

  const lectureModule = require(path.join(outFunctions, "lecture.cjs"));
  const iterations = Number(args["bench-iterations"] || 300);
  let benchResult = null;
  if (args["bench-baseline"]) {
    const baselineModule = transpileBaseline(workdir, path.resolve(String(args["bench-baseline"])));
    benchResult = benchCompare(baselineModule, lectureModule, fixture, iterations);
  } else if (args.bench) {
    benchResult = bench(lectureModule, fixture, iterations);
  }

  const outcome = await harness.runAll();
  const filter = args.filter ? String(args.filter) : "";
  const results = filter
    ? outcome.results.filter((r) => `${r.suite} ${r.name}`.includes(filter))
    : outcome.results;
  const failures = results.filter((r) => !r.ok);

  const summary = {
    ok: failures.length === 0 && domVerify.mismatches.length === 0,
    fixture: { path: fixturePath, meta: fixture.meta },
    slideviewSha256,
    domVerify: { cases: domVerify.cases, mismatches: domVerify.mismatches.length, detail: domVerify.mismatches.slice(0, 10) },
    transpiled: testFiles,
    bench: benchResult,
    metrics: harness.metrics,
    passed: results.filter((r) => r.ok).length,
    failed: failures.length,
    failures: failures.slice(0, 50),
    results,
  };

  if (args.json) {
    const outPath = path.resolve(String(args.json));
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.writeFileSync(outPath, JSON.stringify(summary, null, 2), "utf8");
  }

  console.log(
    JSON.stringify(
      {
        ok: summary.ok,
        passed: summary.passed,
        failed: summary.failed,
        domVerify: summary.domVerify,
        bench: summary.bench,
        metrics: summary.metrics,
        failures: summary.failures.slice(0, 20),
      },
      null,
      2,
    ),
  );

  fs.rmSync(workdir, { recursive: true, force: true });
  process.exit(summary.ok ? 0 : 1);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
