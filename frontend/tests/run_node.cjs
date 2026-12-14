#!/usr/bin/env node
// 前端讲稿状态测试的 Node 运行器。
//
// 环境限制：前端没有 jsdom / vitest / jest，本机也没有浏览器自动化依赖。
// 这里用 Node + sucrase 把 frontend/lib/*.ts 与 frontend/tests/*.ts 转译成 CommonJS，
// 用自写的最小 hooks 宿主（tests/hooks_host.ts）驱动真实 useLecture，
// 并把 api / 定时器 / Audio / speechSynthesis / URL.createObjectURL / fetch 全部假造。
//
// 不发起任何真实网络请求、不调用真实 LLM、不触碰数据库、不修改前端源码。
//
// 用法（在任意目录）：
//   node frontend/tests/run_node.cjs [--json out.json] [--filter <子串>]
const fs = require("fs");
const os = require("os");
const path = require("path");

const FRONTEND = path.resolve(__dirname, "..");
const LIB_DIR = path.join(FRONTEND, "lib");
const TESTS_DIR = path.join(FRONTEND, "tests");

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

// 测试期间不得出现任何真实服务地址或模型凭证。
for (const name of ["NEXT_PUBLIC_API_URL", "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "TTS_MODEL"]) {
  delete process.env[name];
}

function fail(message) {
  console.error(message);
  process.exit(1);
}

function installTimers() {
  let now = 0;
  let seq = 0;
  const timers = new Map();
  const realSetTimeout = globalThis.setTimeout;
  const realClearTimeout = globalThis.clearTimeout;
  const realDateNow = Date.now;

  globalThis.setTimeout = (fn, ms, ...rest) => {
    const id = ++seq;
    timers.set(id, { fn, at: now + (Number(ms) || 0), rest });
    return id;
  };
  globalThis.clearTimeout = (id) => {
    timers.delete(id);
  };
  Date.now = () => 1700000000000 + now;

  globalThis.__lectureTimers = {
    advance(ms) {
      const target = now + ms;
      for (;;) {
        let nextId = null;
        let nextAt = Infinity;
        for (const [id, timer] of timers) {
          if (timer.at <= target && timer.at < nextAt) {
            nextAt = timer.at;
            nextId = id;
          }
        }
        if (nextId === null) break;
        const timer = timers.get(nextId);
        timers.delete(nextId);
        now = timer.at;
        timer.fn(...timer.rest);
      }
      now = target;
    },
    pending: () => timers.size,
    reset() {
      timers.clear();
      now = 0;
    },
    now: () => now,
    restore() {
      globalThis.setTimeout = realSetTimeout;
      globalThis.clearTimeout = realClearTimeout;
      Date.now = realDateNow;
    },
  };
}

function installEnv() {
  const env = {
    audio: [],
    utterances: [],
    speech: { speak: 0, cancel: 0, pause: 0, resume: 0 },
    objectUrls: [],
    revoked: [],
    metadataError: false,
    reset() {
      env.audio.length = 0;
      env.utterances.length = 0;
      env.speech.speak = 0;
      env.speech.cancel = 0;
      env.speech.pause = 0;
      env.speech.resume = 0;
      env.objectUrls.length = 0;
      env.revoked.length = 0;
      env.metadataError = false;
    },
  };
  globalThis.__lectureEnv = env;

  class FakeAudio {
    constructor(src) {
      this.src = src;
      this.playbackRate = 1;
      this.duration = 3;
      this.paused = true;
      this.playCalls = 0;
      this.pauseCalls = 0;
      this.onended = null;
      this.onerror = null;
      this.onloadedmetadata = null;
      env.audio.push(this);
      queueMicrotask(() => {
        if (env.metadataError) {
          if (this.onerror) this.onerror();
        } else if (this.onloadedmetadata) {
          this.onloadedmetadata();
        }
      });
    }

    play() {
      this.playCalls += 1;
      this.paused = false;
      return Promise.resolve();
    }

    pause() {
      this.pauseCalls += 1;
      this.paused = true;
    }

    finish() {
      if (this.onended) this.onended();
    }
  }
  globalThis.Audio = FakeAudio;

  class FakeUtterance {
    constructor(text) {
      this.text = text;
      this.lang = "";
      this.rate = 1;
      this.voice = null;
      this.onend = null;
      this.onerror = null;
      env.utterances.push(this);
    }
  }
  globalThis.SpeechSynthesisUtterance = FakeUtterance;

  globalThis.window = {
    speechSynthesis: {
      getVoices: () => [{ lang: "zh-CN", name: "fake-zh" }],
      speak: () => {
        env.speech.speak += 1;
      },
      cancel: () => {
        env.speech.cancel += 1;
      },
      pause: () => {
        env.speech.pause += 1;
      },
      resume: () => {
        env.speech.resume += 1;
      },
    },
  };

  let urlSeq = 0;
  Object.defineProperty(globalThis.URL, "createObjectURL", {
    configurable: true,
    writable: true,
    value: () => {
      urlSeq += 1;
      const url = `blob:fake/${urlSeq}`;
      env.objectUrls.push(url);
      return url;
    },
  });
  Object.defineProperty(globalThis.URL, "revokeObjectURL", {
    configurable: true,
    writable: true,
    value: (url) => {
      env.revoked.push(url);
    },
  });

  // 真实网络请求一律拦截：只有显式安装 __lectureFetch 时才允许返回假响应。
  globalThis.fetch = async (url, init) => {
    const stub = globalThis.__lectureFetch;
    if (!stub) throw new Error(`测试中禁止真实网络请求：${String(url)}`);
    return stub(url, init);
  };
}

function rewriteRequires(code, map) {
  return code.replace(/require\((["'])([^"']+)\1\)/g, (match, quote, spec) => {
    const mapped = map[spec];
    return mapped ? `require(${quote}${mapped}${quote})` : match;
  });
}

function transpile(srcPath, outPath, map) {
  const { transform } = require("sucrase");
  const source = fs.readFileSync(srcPath, "utf8");
  const { code } = transform(source, {
    transforms: ["typescript", "imports"],
    filePath: srcPath,
    production: true,
  });
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, rewriteRequires(code, map), "utf8");
}

function writeFile(outPath, content) {
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, content, "utf8");
}

const REACT_STUB = `module.exports = require("../tests/hooks_host.cjs").reactStub;\n`;

const API_STUB = `const real = require("./api_real.cjs");

function control() {
  return globalThis.__lectureApi || {};
}

module.exports = {
  API_BASE: real.API_BASE,
  GenerateError: real.GenerateError,
  fetchLecture(id, index, signal) {
    const c = control();
    if (typeof c.lecture === "function") return c.lecture(id, index, signal);
    return real.fetchLecture(id, index, signal);
  },
  fetchTtsBlob(text) {
    const c = control();
    if (typeof c.tts === "function") return c.tts(text);
    return real.fetchTtsBlob(text);
  },
};
`;

async function main() {
  installTimers();
  installEnv();

  const workdir = fs.mkdtempSync(path.join(os.tmpdir(), "lecture_ui_"));
  const outLib = path.join(workdir, "lib");
  const outTests = path.join(workdir, "tests");

  transpile(path.join(LIB_DIR, "useLecture.ts"), path.join(outLib, "useLecture.cjs"), {
    react: "./react.cjs",
    "./api": "./api.cjs",
    "./types": "./types.cjs",
  });
  transpile(path.join(LIB_DIR, "api.ts"), path.join(outLib, "api_real.cjs"), {
    "./types": "./types.cjs",
  });
  transpile(path.join(LIB_DIR, "types.ts"), path.join(outLib, "types.cjs"), {});

  writeFile(path.join(outLib, "react.cjs"), REACT_STUB);
  writeFile(path.join(outLib, "api.cjs"), API_STUB);

  const testFiles = fs
    .readdirSync(TESTS_DIR)
    .filter((f) => f.endsWith(".ts"))
    .sort();
  const testMap = {
    "./harness": "./harness.cjs",
    "./hooks_host": "./hooks_host.cjs",
    "../lib/api": "../lib/api.cjs",
    "../lib/useLecture": "../lib/useLecture.cjs",
    "../lib/types": "../lib/types.cjs",
  };
  for (const file of testFiles) {
    transpile(path.join(TESTS_DIR, file), path.join(outTests, file.replace(/\.ts$/, ".cjs")), testMap);
  }

  const unhandled = [];
  process.on("unhandledRejection", (reason) => {
    unhandled.push(reason instanceof Error ? reason.message : String(reason));
  });

  const harness = require(path.join(outTests, "harness.cjs"));
  const runnable = testFiles.filter((f) => f.endsWith(".test.ts"));
  for (const file of runnable) {
    require(path.join(outTests, file.replace(/\.ts$/, ".cjs")));
  }

  const outcome = await harness.runAll();
  const filter = args.filter ? String(args.filter) : "";
  const results = filter
    ? outcome.results.filter((r) => `${r.suite} ${r.name}`.includes(filter))
    : outcome.results;
  const failures = results.filter((r) => !r.ok);

  const summary = {
    ok: failures.length === 0 && unhandled.length === 0,
    transpiled: testFiles,
    metrics: harness.metrics,
    passed: results.filter((r) => r.ok).length,
    failed: failures.length,
    failures: failures.slice(0, 50),
    unhandledRejections: unhandled,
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
        metrics: summary.metrics,
        failures: summary.failures.slice(0, 20),
        unhandledRejections: summary.unhandledRejections,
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
