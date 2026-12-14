/** useLecture 讲稿状态机测试（C 组）：空讲稿、竞态、TTS 与高亮。
 *
 *  前端没有 jsdom / vitest，这里用自写的最小 hooks 宿主（./hooks_host）驱动真实
 *  frontend/lib/useLecture.ts，api 模块由运行器替换成「真实实现 + 可注入覆盖」，
 *  定时器、Audio、speechSynthesis、URL.createObjectURL、fetch 全部由运行器假造。
 *  不发起任何真实网络请求、不调用真实 LLM、不触碰数据库。 */

import { fetchLecture, GenerateError } from "../lib/api";
import type { LectureSegment } from "../lib/types";
import { useLecture } from "../lib/useLecture";
import { assert, assertEqual, record, suite, test } from "./harness";
import { createHost, reactStub, type Host } from "./hooks_host";

type LectureApi = ReturnType<typeof useLecture>;

interface ApiControl {
  lecture?: (deckId: string, slideIndex: number, signal?: AbortSignal) => Promise<LectureSegment[]>;
  tts?: (text: string) => Promise<Blob>;
}

interface TimerControl {
  advance(ms: number): void;
  pending(): number;
  reset(): void;
  now(): number;
}

interface FakeAudio {
  src: string;
  playbackRate: number;
  duration: number;
  paused: boolean;
  playCalls: number;
  pauseCalls: number;
  onended: (() => void) | null;
  onerror: (() => void) | null;
  onloadedmetadata: (() => void) | null;
  finish(): void;
}

interface EnvControl {
  audio: FakeAudio[];
  utterances: { text: string; rate: number }[];
  speech: { speak: number; cancel: number; pause: number; resume: number };
  objectUrls: string[];
  revoked: string[];
  metadataError: boolean;
  reset(): void;
}

interface TestGlobals {
  __lectureApi?: ApiControl;
  __lectureTimers?: TimerControl;
  __lectureEnv?: EnvControl;
  __lectureFetch?: (url: string, init?: RequestInit) => Promise<Response>;
}

function globals(): TestGlobals {
  return globalThis as unknown as TestGlobals;
}

function timers(): TimerControl {
  const t = globals().__lectureTimers;
  if (!t) throw new Error("测试环境未安装 __lectureTimers");
  return t;
}

function env(): EnvControl {
  const e = globals().__lectureEnv;
  if (!e) throw new Error("测试环境未安装 __lectureEnv");
  return e;
}

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason: unknown) => void;
}

function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

async function flush(rounds = 3): Promise<void> {
  for (let i = 0; i < rounds; i += 1) {
    await new Promise<void>((resolve) => setImmediate(resolve));
  }
}

const PAGE0: LectureSegment[] = [
  { text: "同学们好，这一页我们先看标题。", target: "title" },
  { text: "再看这一条要点。", target: "point-0" }
];
const PAGE1: LectureSegment[] = [{ text: "第二页的开场。", target: "title" }];

interface ApiRecorder {
  lectureCalls: { deckId: string; index: number; signal?: AbortSignal }[];
  ttsCalls: string[];
}

function installApi(
  lecture: (deckId: string, slideIndex: number, signal?: AbortSignal) => Promise<LectureSegment[]>
): ApiRecorder {
  const recorder: ApiRecorder = { lectureCalls: [], ttsCalls: [] };
  globals().__lectureApi = {
    lecture: (deckId, slideIndex, signal) => {
      recorder.lectureCalls.push({ deckId, index: slideIndex, signal });
      return lecture(deckId, slideIndex, signal);
    },
    tts: async (text: string) => {
      recorder.ttsCalls.push(text);
      return new Blob(["audio"]);
    }
  };
  return recorder;
}

function pages(map: Record<number, LectureSegment[]>): (deckId: string, index: number) => Promise<LectureSegment[]> {
  return async (_deckId: string, index: number) => {
    const page = map[index];
    if (!page) throw new GenerateError("not_found", `测试未准备第 ${index} 页`);
    return page;
  };
}

interface Mounted {
  host: Host<LectureApi>;
  deck: { current: string };
  synced: number[];
}

function mountLecture(deckId: string, total: number): Mounted {
  const deck = { current: deckId };
  const synced: number[] = [];
  const sync = (i: number): void => {
    synced.push(i);
  };
  const host = createHost<LectureApi>(() => useLecture(deck.current, total, sync), reactStub);
  return { host, deck, synced };
}

function resetAll(): void {
  const g = globals();
  g.__lectureApi = {};
  g.__lectureFetch = undefined;
  timers().reset();
  env().reset();
}

const stats = {
  scenarios: 0,
  emptyScenarios: 0,
  emptyTtsCalls: 0,
  emptyAudioCreated: 0,
  emptySpeechSpeak: 0,
  emptyHighlightNotNull: 0,
  emptyDefaultSegments: 0,
  emptyStuckLoading: 0,
  staleOverwrote: 0,
  staleTtsCalls: 0,
  normalTtsCalls: 0,
  updatesAfterUnmount: 0
};

interface EnvSnapshot {
  tts: number;
  audio: number;
  speak: number;
}

function snapshot(recorder: ApiRecorder): EnvSnapshot {
  return { tts: recorder.ttsCalls.length, audio: env().audio.length, speak: env().speech.speak };
}

function checkEmpty(label: string, mounted: Mounted, recorder: ApiRecorder, before?: EnvSnapshot): void {
  const base = before ?? { tts: 0, audio: 0, speak: 0 };
  const ttsCalls = recorder.ttsCalls.length - base.tts;
  const audioCreated = env().audio.length - base.audio;
  const speakCalls = env().speech.speak - base.speak;
  const s = mounted.host.current().state;
  stats.emptyTtsCalls += ttsCalls;
  stats.emptyAudioCreated += audioCreated;
  stats.emptySpeechSpeak += speakCalls;
  if (mounted.host.current().highlight !== null) stats.emptyHighlightNotNull += 1;
  if (s.segments.length) stats.emptyDefaultSegments += 1;
  if (s.status === "loading") stats.emptyStuckLoading += 1;
  assertEqual(s.status, "empty", `${label}：状态应为 empty`);
  assertEqual(s.segments.length, 0, `${label}：不得残留或编造讲稿`);
  assertEqual(s.error, null, `${label}：空讲稿不是错误`);
  assertEqual(ttsCalls, 0, `${label}：不得请求语音合成`);
  assertEqual(audioCreated, 0, `${label}：不得创建音频`);
  assertEqual(speakCalls, 0, `${label}：不得启动浏览器语音`);
  assertEqual(mounted.host.current().highlight, null, `${label}：不得产生高亮`);
  assert(!s.segments.some((seg) => seg.target === "title"), `${label}：不得生成默认 title 段`);
}

suite("C 前端讲稿状态（useLecture + 假 api / 假 TTS / 假定时器）", () => {
  test("C01 正常讲稿返回：进入 playing、启动 TTS、高亮第一段", async () => {
    stats.scenarios += 1;
    resetAll();
    const recorder = installApi(pages({ 0: PAGE0, 1: PAGE1 }));
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();

    const api = mounted.host.current();
    assertEqual(api.state.status, "playing", "状态");
    assertEqual(api.state.active, true, "active");
    assertEqual(api.state.pageIndex, 0, "页码");
    assertEqual(api.state.segIndex, 0, "段索引");
    assertEqual(api.state.segments.length, 2, "讲稿段数");
    assertEqual(api.state.error, null, "无错误");
    assertEqual(api.highlight, "title", "高亮第一段 target");
    assertEqual(recorder.lectureCalls.length, 1, "讲稿请求次数");
    assertEqual(recorder.lectureCalls[0].index, 0, "请求页码");
    assertEqual(recorder.ttsCalls.length, 1, "语音请求次数");
    assertEqual(recorder.ttsCalls[0], PAGE0[0].text, "语音文本");
    assertEqual(env().audio.length, 1, "创建音频数量");
    assertEqual(env().audio[0].playCalls, 1, "播放次数");
    assertEqual(env().speech.speak, 0, "不应回退浏览器语音");
    assertArrayEqualDeep(mounted.synced, [0], "onPageSync");
    stats.normalTtsCalls += recorder.ttsCalls.length;
  });

  test("C02 空数组返回：结束 loading、status=empty、不启动 TTS、不高亮", async () => {
    stats.scenarios += 1;
    stats.emptyScenarios += 1;
    resetAll();
    const recorder = installApi(async () => []);
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    assertEqual(mounted.host.current().state.status, "loading", "请求期间应为 loading");
    await flush();
    checkEmpty("C02", mounted, recorder);
    assertEqual(mounted.host.current().state.active, true, "仍然处于讲解会话");
    assertEqual(mounted.host.current().state.pageIndex, 0, "页码");
  });

  test("C03 服务端报错：进入 error 并展示服务端文案，不启动 TTS", async () => {
    stats.scenarios += 1;
    resetAll();
    const recorder = installApi(async () => {
      throw new GenerateError("llm_error", "AI 服务返回错误（HTTP 500）。");
    });
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();

    const s = mounted.host.current().state;
    assertEqual(s.status, "error", "状态");
    assertEqual(s.error, "AI 服务返回错误（HTTP 500）。", "错误文案");
    assertEqual(s.segments.length, 0, "不得残留讲稿");
    assertEqual(recorder.ttsCalls.length, 0, "不得请求语音");
    assertEqual(env().audio.length, 0, "不得创建音频");
    assertEqual(mounted.host.current().highlight, null, "不得高亮");
  });

  test("C04 请求超时与未知错误：都落到 error，且不卡在 loading", async () => {
    stats.scenarios += 1;
    resetAll();
    const timeout = installApi(async () => {
      throw new GenerateError("timeout", "请求超时，请稍后重试。");
    });
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.status, "error", "超时状态");
    assertEqual(mounted.host.current().state.error, "请求超时，请稍后重试。", "超时文案");
    assertEqual(timeout.ttsCalls.length, 0, "超时不请求语音");

    resetAll();
    const unknown = installApi(async () => {
      throw new Error("底层网络异常");
    });
    const second = mountLecture("deck-a", 2);
    second.host.current().start(0);
    await flush();
    assertEqual(second.host.current().state.status, "error", "未知错误状态");
    assertEqual(second.host.current().state.error, "讲稿生成失败。", "未知错误兜底文案");
    assertEqual(unknown.ttsCalls.length, 0, "未知错误不请求语音");
  });

  test("C05 页面快速切换：A/B/C 乱序返回，最终只保留最后一页", async () => {
    stats.scenarios += 1;
    resetAll();
    const gate = new Map<number, Deferred<LectureSegment[]>>();
    const recorder = installApi((_deckId, index) => {
      const d = deferred<LectureSegment[]>();
      gate.set(index, d);
      return d.promise;
    });
    const mounted = mountLecture("deck-a", 3);
    mounted.host.current().start(0);
    mounted.host.current().playPage(1);
    mounted.host.current().playPage(2);
    await flush();

    assertEqual(gate.size, 3, "三页都发起了请求");
    assertEqual(mounted.host.current().state.pageIndex, 2, "当前页");
    assertEqual(mounted.host.current().state.status, "loading", "仍在加载");

    gate.get(2)?.resolve([{ text: "第三页。", target: "title" }]);
    await flush();
    const afterLast = mounted.host.current().state;
    assertEqual(afterLast.status, "playing", "最后一页正常播放");
    assertEqual(afterLast.pageIndex, 2, "页码");
    assertEqual(afterLast.segments[0].text, "第三页。", "讲稿内容");
    const ttsBefore = recorder.ttsCalls.length;

    gate.get(0)?.resolve(PAGE0);
    gate.get(1)?.resolve(PAGE1);
    await flush();
    const finalState = mounted.host.current().state;
    if (finalState.pageIndex !== 2 || finalState.segments[0]?.text !== "第三页。") stats.staleOverwrote += 1;
    assertEqual(finalState.pageIndex, 2, "旧请求不得改写页码");
    assertEqual(finalState.segments[0].text, "第三页。", "旧请求不得改写讲稿");
    assertEqual(finalState.status, "playing", "旧请求不得打断播放");
    assertEqual(recorder.ttsCalls.length, ttsBefore, "旧请求不得触发语音");
    stats.staleTtsCalls += recorder.ttsCalls.length - ttsBefore;
    assertEqual(mounted.synced[mounted.synced.length - 1], 2, "onPageSync 最终指向最后一页");
  });

  test("C06 旧请求晚返回 / 晚失败：不得覆盖新页面状态，也不得变成错误", async () => {
    stats.scenarios += 1;
    resetAll();
    const gate = new Map<number, Deferred<LectureSegment[]>>();
    const recorder = installApi((_deckId, index) => {
      const d = deferred<LectureSegment[]>();
      gate.set(index, d);
      return d.promise;
    });
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    const staleSignal = recorder.lectureCalls[0].signal;
    mounted.host.current().playPage(1);
    await flush();

    assert(staleSignal?.aborted === true, "切换页面时旧请求应被中止");
    gate.get(1)?.resolve(PAGE1);
    await flush();
    const before = mounted.host.current().state;
    const ttsBefore = recorder.ttsCalls.length;

    gate.get(0)?.reject(new GenerateError("aborted", "已取消本次请求。"));
    await flush();
    const afterReject = mounted.host.current().state;
    if (afterReject.pageIndex !== 1 || afterReject.status !== "playing") stats.staleOverwrote += 1;
    assertEqual(afterReject.pageIndex, 1, "旧失败不得改写页码");
    assertEqual(afterReject.status, "playing", "旧失败不得把新页面变成错误");
    assertEqual(afterReject.error, null, "旧失败不得写入错误文案");
    assertEqual(afterReject.segments[0].text, before.segments[0].text, "讲稿不变");
    assertEqual(recorder.ttsCalls.length, ttsBefore, "旧失败不得触发语音");
    stats.staleTtsCalls += recorder.ttsCalls.length - ttsBefore;

    gate.get(0)?.resolve(PAGE0);
    await flush();
    const afterResolve = mounted.host.current().state;
    if (afterResolve.pageIndex !== 1 || afterResolve.segments[0]?.text !== PAGE1[0].text) {
      stats.staleOverwrote += 1;
    }
    assertEqual(afterResolve.pageIndex, 1, "旧成功不得改写页码");
    assertEqual(afterResolve.segments[0].text, PAGE1[0].text, "旧成功不得改写讲稿");
    assertEqual(recorder.ttsCalls.length, ttsBefore, "旧成功不得触发语音");
  });

  test("C07 播放中切换页面：旧音频被暂停且回调被摘除，旧音频结束不影响新页面", async () => {
    stats.scenarios += 1;
    resetAll();
    const recorder = installApi(pages({ 0: PAGE0, 1: PAGE1 }));
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    const first = env().audio[0];
    assertEqual(mounted.host.current().state.status, "playing", "第一页播放中");
    assertEqual(first.pauseCalls, 0, "播放中尚未暂停");

    mounted.host.current().playPage(1);
    await flush();
    assertEqual(first.pauseCalls, 1, "切换页面必须暂停旧音频");
    assertEqual(first.onended, null, "旧音频结束回调必须被摘除");
    assertEqual(first.onerror, null, "旧音频错误回调必须被摘除");
    assert(env().speech.cancel >= 1, "切换页面必须取消浏览器语音");

    const stateBefore = mounted.host.current().state;
    first.finish();
    await flush();
    const stateAfter = mounted.host.current().state;
    assertEqual(stateAfter.pageIndex, 1, "旧音频结束不得改写页码");
    assertEqual(stateAfter.segIndex, stateBefore.segIndex, "旧音频结束不得推进段落");
    assertEqual(stateAfter.status, "playing", "新页面继续播放");
    assertEqual(env().audio.length, 2, "新页面创建了新的音频");
    assertEqual(recorder.ttsCalls.length, 2, "语音请求次数");
  });

  test("C08 空讲稿不启动 TTS：静音与有声两种模式都不产生语音", async () => {
    stats.scenarios += 1;
    stats.emptyScenarios += 1;
    resetAll();
    const recorder = installApi(async () => []);
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().toggleVoice();
    assertEqual(mounted.host.current().state.voiceOn, false, "已切到静音");
    mounted.host.current().start(0);
    await flush();
    checkEmpty("C08 静音", mounted, recorder);

    resetAll();
    const loud = installApi(async () => []);
    const second = mountLecture("deck-a", 2);
    second.host.current().start(0);
    await flush();
    checkEmpty("C08 有声", second, loud);
  });

  test("C09 空讲稿清除高亮：换页瞬间清空旧讲稿，空讲稿后高亮为 null", async () => {
    stats.scenarios += 1;
    stats.emptyScenarios += 1;
    resetAll();
    const gate = new Map<number, Deferred<LectureSegment[]>>();
    const recorder = installApi((_deckId, index) => {
      const d = deferred<LectureSegment[]>();
      gate.set(index, d);
      return d.promise;
    });
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    gate.get(0)?.resolve(PAGE0);
    await flush();
    assertEqual(mounted.host.current().highlight, "title", "第一页有高亮");
    assertEqual(mounted.host.current().state.segments.length, 2, "第一页讲稿");

    const beforeSwitch = snapshot(recorder);
    mounted.host.current().playPage(1);
    assertEqual(mounted.host.current().state.segments.length, 0, "换页瞬间必须清空旧讲稿");
    assertEqual(mounted.host.current().highlight, null, "换页瞬间高亮必须消失");
    assertEqual(mounted.host.current().state.status, "loading", "换页后进入 loading");

    gate.get(1)?.resolve([]);
    await flush();
    checkEmpty("C09", mounted, recorder, beforeSwitch);
  });

  test("C10 空讲稿 loading 正常结束：暂停/继续/重播都不会产生内容或语音", async () => {
    stats.scenarios += 1;
    stats.emptyScenarios += 1;
    resetAll();
    const recorder = installApi(async () => []);
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.status, "empty", "loading 已结束");

    mounted.host.current().pause();
    mounted.host.current().resume();
    await flush();
    assertEqual(mounted.host.current().state.status, "empty", "暂停/继续不得改变空状态");
    assertEqual(recorder.ttsCalls.length, 0, "暂停/继续不得请求语音");
    assertEqual(env().audio.length, 0, "暂停/继续不得创建音频");
    assertEqual(timers().pending(), 0, "空讲稿不得留下定时器");

    mounted.host.current().replayPage();
    await flush();
    assertEqual(mounted.host.current().state.status, "empty", "重播仍是空讲稿");
    assertEqual(recorder.lectureCalls.length, 1, "重播命中客户端缓存，不再请求服务端");
    assertEqual(recorder.ttsCalls.length, 0, "重播不得请求语音");
    assertEqual(env().audio.length, 0, "重播不得创建音频");
  });

  test("C11 正常播放流程不回归：逐段推进、翻页等待、进入下一页", async () => {
    stats.scenarios += 1;
    resetAll();
    const recorder = installApi(pages({ 0: PAGE0, 1: PAGE1 }));
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.segIndex, 0, "首段");
    assertEqual(mounted.host.current().highlight, "title", "首段高亮");

    env().audio[0].finish();
    await flush();
    assertEqual(mounted.host.current().state.segIndex, 1, "推进到第二段");
    assertEqual(mounted.host.current().highlight, "point-0", "第二段高亮");
    assertEqual(mounted.host.current().state.status, "playing", "仍在播放");
    assertEqual(env().audio.length, 2, "第二段创建新音频");
    assertEqual(recorder.ttsCalls[1], PAGE0[1].text, "第二段语音文本");

    env().audio[1].finish();
    await flush();
    assertEqual(mounted.host.current().state.status, "between", "本页讲完进入翻页等待");
    assertEqual(mounted.host.current().state.pageIndex, 0, "尚未翻页");
    assertEqual(timers().pending(), 1, "存在翻页定时器");

    timers().advance(900);
    await flush();
    assertEqual(mounted.host.current().state.pageIndex, 1, "已翻到第二页");
    assertEqual(mounted.host.current().state.status, "playing", "第二页播放中");
    assertEqual(mounted.host.current().state.segments.length, 1, "第二页讲稿");
    assertEqual(mounted.host.current().highlight, "title", "第二页高亮");
    assertEqual(recorder.lectureCalls.length, 2, "两页各请求一次讲稿");
    stats.normalTtsCalls += recorder.ttsCalls.length;
  });

  test("C12 组件卸载后不更新过期状态：晚返回与晚失败都不再产生副作用", async () => {
    stats.scenarios += 1;
    resetAll();
    const gate = new Map<number, Deferred<LectureSegment[]>>();
    const recorder = installApi((_deckId, index) => {
      const d = deferred<LectureSegment[]>();
      gate.set(index, d);
      return d.promise;
    });
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.status, "loading", "卸载前仍在加载");

    mounted.host.unmount();
    const rendersBefore = mounted.host.rendersAfterUnmount;
    gate.get(0)?.resolve(PAGE0);
    await flush();
    assertEqual(mounted.host.rendersAfterUnmount, rendersBefore, "卸载后不得再更新状态");
    assertEqual(recorder.ttsCalls.length, 0, "卸载后不得请求语音");
    assertEqual(env().audio.length, 0, "卸载后不得创建音频");
    assert(env().speech.cancel >= 1, "卸载必须取消语音");
    stats.updatesAfterUnmount += mounted.host.rendersAfterUnmount - rendersBefore;

    resetAll();
    const second = new Map<number, Deferred<LectureSegment[]>>();
    const failing = installApi((_deckId, index) => {
      const d = deferred<LectureSegment[]>();
      second.set(index, d);
      return d.promise;
    });
    const other = mountLecture("deck-a", 2);
    other.host.current().start(0);
    await flush();
    other.host.unmount();
    const before = other.host.rendersAfterUnmount;
    second.get(0)?.reject(new GenerateError("llm_error", "AI 服务返回错误（HTTP 500）。"));
    await flush();
    assertEqual(other.host.rendersAfterUnmount, before, "卸载后的失败不得更新状态");
    assertEqual(failing.ttsCalls.length, 0, "卸载后的失败不得请求语音");
    stats.updatesAfterUnmount += other.host.rendersAfterUnmount - before;
  });

  test("C13 客户端缓存命中不重复请求服务端", async () => {
    stats.scenarios += 1;
    resetAll();
    const recorder = installApi(pages({ 0: PAGE0 }));
    const mounted = mountLecture("deck-a", 1);
    mounted.host.current().start(0);
    await flush();
    mounted.host.current().playPage(0);
    await flush();
    assertEqual(recorder.lectureCalls.length, 1, "同页第二次讲解命中客户端缓存");
    assertEqual(mounted.host.current().state.status, "playing", "仍然正常播放");
    assertEqual(mounted.host.current().state.segments.length, 2, "讲稿不变");
  });

  test("C14 空讲稿之后切回正常页面：播放能力不受影响", async () => {
    stats.scenarios += 1;
    stats.emptyScenarios += 1;
    resetAll();
    const recorder = installApi(pages({ 0: [], 1: PAGE1 }));
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    checkEmpty("C14 空页", mounted, recorder);

    mounted.host.current().playPage(1);
    await flush();
    const s = mounted.host.current().state;
    assertEqual(s.status, "playing", "正常页面恢复播放");
    assertEqual(s.segments.length, 1, "讲稿段数");
    assertEqual(s.error, null, "无错误");
    assertEqual(mounted.host.current().highlight, "title", "高亮恢复");
    assertEqual(recorder.ttsCalls.length, 1, "正常页面请求语音");
    assertEqual(env().audio.length, 1, "正常页面创建音频");
    stats.normalTtsCalls += recorder.ttsCalls.length;
  });

  test("C15 切换课件：停止旧讲解并丢弃旧讲稿缓存", async () => {
    stats.scenarios += 1;
    resetAll();
    const recorder = installApi(pages({ 0: PAGE0 }));
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.status, "playing", "旧课件播放中");
    const firstAudio = env().audio[0];

    mounted.deck.current = "deck-b";
    mounted.host.render();
    const s = mounted.host.current().state;
    assertEqual(s.status, "idle", "切换课件后回到 idle");
    assertEqual(s.active, false, "停止讲解");
    assertEqual(s.segments.length, 0, "清空讲稿");
    assertEqual(firstAudio.pauseCalls, 1, "旧音频被暂停");
    assertEqual(mounted.host.current().highlight, null, "高亮消失");

    mounted.host.current().start(0);
    await flush();
    assertEqual(recorder.lectureCalls.length, 2, "新课件重新请求讲稿");
    assertEqual(recorder.lectureCalls[1].deckId, "deck-b", "请求的是新课件");
    assertEqual(mounted.host.current().state.status, "playing", "新课件正常播放");
  });

  test("汇总：前端状态指标", () => {
    record("frontend.state", { ...stats });
    assert(stats.emptyTtsCalls === 0, `空讲稿触发 ${stats.emptyTtsCalls} 次语音请求`);
    assert(stats.emptyAudioCreated === 0, `空讲稿创建 ${stats.emptyAudioCreated} 个音频`);
    assert(stats.emptySpeechSpeak === 0, `空讲稿启动 ${stats.emptySpeechSpeak} 次浏览器语音`);
    assert(stats.emptyHighlightNotNull === 0, `空讲稿产生 ${stats.emptyHighlightNotNull} 次高亮`);
    assert(stats.emptyDefaultSegments === 0, `空讲稿残留 ${stats.emptyDefaultSegments} 次讲稿`);
    assert(stats.emptyStuckLoading === 0, `空讲稿卡在 loading ${stats.emptyStuckLoading} 次`);
    assert(stats.staleOverwrote === 0, `旧请求覆盖新状态 ${stats.staleOverwrote} 次`);
    assert(stats.staleTtsCalls === 0, `旧请求触发 ${stats.staleTtsCalls} 次语音`);
    assert(stats.updatesAfterUnmount === 0, `卸载后仍有 ${stats.updatesAfterUnmount} 次状态更新`);
  });
});

suite("E 前端 api 边界（真实 lib/api.ts + 假 fetch）", () => {
  function installFetch(body: unknown, raw = false): void {
    globals().__lectureFetch = async () =>
      raw
        ? new Response(String(body), { status: 200 })
        : new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }

  async function expectInvalid(label: string): Promise<void> {
    let caught: unknown = null;
    try {
      await fetchLecture("deck-a", 0);
    } catch (e) {
      caught = e;
    }
    assert(caught instanceof GenerateError, `${label}：应抛 GenerateError，实际 ${String(caught)}`);
    assertEqual((caught as GenerateError).code, "invalid_response", `${label}：错误码`);
  }

  test("E01 合法响应：服务端真实结构原样通过", async () => {
    resetAll();
    installFetch({ slide_index: 0, segments: PAGE0 });
    const segments = await fetchLecture("deck-a", 0);
    assertEqual(segments.length, 2, "段数");
    assertEqual(segments[0].target, "title", "target");
  });

  test("E02 segments 缺失 / null / 非数组：一律拦截", async () => {
    resetAll();
    installFetch({ slide_index: 0 });
    await expectInvalid("缺少 segments");
    installFetch({ slide_index: 0, segments: null });
    await expectInvalid("segments=null");
    installFetch({ slide_index: 0, segments: "不是数组" });
    await expectInvalid("segments=字符串");
  });

  test("E03 段结构非法：空 text / 缺 target / 非对象 / 非字符串 target 一律拦截", async () => {
    resetAll();
    installFetch({ segments: [{ text: "", target: "title" }] });
    await expectInvalid("空 text");
    installFetch({ segments: [{ text: "有文本" }] });
    await expectInvalid("缺 target");
    installFetch({ segments: [null] });
    await expectInvalid("非对象段");
    installFetch({ segments: [{ text: "有文本", target: 42 }] });
    await expectInvalid("非字符串 target");
    installFetch({ segments: [{ text: 42, target: "title" }] });
    await expectInvalid("非字符串 text");
  });

  test("E04 响应体不是 JSON：不抛出未处理异常，状态落到 error", async () => {
    resetAll();
    installFetch("这不是 JSON", true);
    const ttsCalls: string[] = [];
    globals().__lectureApi = {
      tts: async (text: string) => {
        ttsCalls.push(text);
        return new Blob(["audio"]);
      }
    };
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.status, "error", "非 JSON 响应落到 error");
    assertEqual(mounted.host.current().state.segments.length, 0, "不得播放任何讲稿");
    assertEqual(ttsCalls.length, 0, "不得请求语音");
    assertEqual(env().audio.length, 0, "不得创建音频");
  });

  test("E05 真实 api + 假 fetch：正常讲稿仍可播放，空讲稿仍被识别", async () => {
    resetAll();
    installFetch({ slide_index: 0, segments: PAGE0 });
    globals().__lectureApi = { tts: async () => new Blob(["audio"]) };
    const mounted = mountLecture("deck-a", 2);
    mounted.host.current().start(0);
    await flush();
    assertEqual(mounted.host.current().state.status, "playing", "正常讲稿可播放");
    assertEqual(mounted.host.current().state.segments.length, 2, "讲稿段数");
    assertEqual(env().audio.length, 1, "创建音频");

    resetAll();
    installFetch({ slide_index: 1, segments: [] });
    globals().__lectureApi = { tts: async () => new Blob(["audio"]) };
    const second = mountLecture("deck-a", 2);
    second.host.current().playPage(1);
    await flush();
    assertEqual(second.host.current().state.status, "empty", "空讲稿被识别");
    assertEqual(second.host.current().state.segments.length, 0, "无讲稿");
    assertEqual(env().audio.length, 0, "不得创建音频");
  });
});

function assertArrayEqualDeep(actual: readonly number[], expected: readonly number[], message: string): void {
  const same = actual.length === expected.length && actual.every((v, i) => v === expected[i]);
  assert(same, `${message}｜期望 [${expected.join(",")}]，实际 [${actual.join(",")}]`);
}
