"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import Logo from "@/components/Logo";
import SlideView from "@/components/SlideView";
import GeneratingOverlay from "@/components/GeneratingOverlay";
import LecturePanel from "@/components/LecturePanel";
import ThemeToggle from "@/components/ThemeToggle";
import Icon from "@/components/ui/Icon";
import { useLecture } from "@/lib/useLecture";
import { fetchDeck, generateDeck, downloadUrl, newTaskId, GenerateError } from "@/lib/api";
import type { Deck } from "@/lib/types";

const AUTOPLAY_MS = 6000;

function PreviewInner() {
  const search = useSearchParams();
  const router = useRouter();
  const id = search.get("id") ?? "";

  const [deck, setDeck] = useState<Deck | null>(null);
  const [current, setCurrent] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [regenTaskId, setRegenTaskId] = useState<string | null>(null);
  const [regenError, setRegenError] = useState<string | null>(null);
  const [autoPlay, setAutoPlay] = useState(false);
  const [fsNative, setFsNative] = useState(false);
  const [fsCss, setFsCss] = useState(false);
  const fullscreen = fsNative || fsCss;
  const stageRef = useRef<HTMLDivElement>(null);
  const regenAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!id) {
      setLoadError("课件不存在或已被删除。");
      return;
    }
    let alive = true;
    const cached = sessionStorage.getItem(`deck:${id}`);
    if (cached) {
      try {
        setDeck(JSON.parse(cached));
      } catch {
        /* 缓存损坏，重新拉取 */
      }
    }
    // 缓存只用于首屏秒开，始终向服务端核对，避免重命名/删除后仍显示旧内容
    fetchDeck(id)
      .then((fresh) => {
        if (!alive) return;
        setDeck(fresh);
        try {
          sessionStorage.setItem(`deck:${id}`, JSON.stringify(fresh));
        } catch {
          /* 存储已满时忽略 */
        }
      })
      .catch((e) => {
        if (!alive) return;
        sessionStorage.removeItem(`deck:${id}`);
        setLoadError(e instanceof GenerateError ? e.message : "加载课件失败。");
      });
    return () => {
      alive = false;
    };
  }, [id]);

  const total = deck?.slides.length ?? 0;

  // 切换课件后页码可能越界（例如重新生成后页数变少），渲染时统一夹紧
  const index = total ? Math.min(current, total - 1) : 0;

  useEffect(() => {
    setCurrent(0);
    setAutoPlay(false);
    // 重新生成成功后只做 router.push，组件不会卸载，必须在这里收掉遮罩
    setRegenerating(false);
    setRegenTaskId(null);
  }, [id]);

  const lecture = useLecture(deck?.id, total, setCurrent);

  const changePage = useCallback(
    (i: number) => {
      const clamped = Math.max(0, Math.min(total - 1, i));
      setCurrent(clamped);
      if (lecture.state.active) lecture.playPage(clamped);
    },
    [total, lecture.state.active, lecture.playPage]
  );

  const prev = useCallback(() => changePage(current - 1), [changePage, current]);
  const next = useCallback(() => changePage(current + 1), [changePage, current]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement | null;
      if (
        t &&
        (t.tagName === "INPUT" ||
          t.tagName === "TEXTAREA" ||
          t.tagName === "SELECT" ||
          t.isContentEditable)
      ) {
        return;
      }
      if (e.key === "ArrowLeft") prev();
      if (e.key === "ArrowRight") next();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [prev, next]);

  useEffect(() => {
    if (!autoPlay || lecture.state.active || total === 0) return;
    const t = setTimeout(() => {
      if (current < total - 1) setCurrent(current + 1);
      else setAutoPlay(false);
    }, AUTOPLAY_MS);
    return () => clearTimeout(t);
  }, [autoPlay, current, total, lecture.state.active]);

  useEffect(() => {
    if (lecture.state.active) setAutoPlay(false);
  }, [lecture.state.active]);

  useEffect(() => {
    const onChange = () => setFsNative(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  useEffect(() => {
    if (!fsCss) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFsCss(false);
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [fsCss]);

  const toggleFullscreen = useCallback(() => {
    if (fsNative) {
      document.exitFullscreen().catch(() => {});
      return;
    }
    if (fsCss) {
      setFsCss(false);
      return;
    }
    const el = stageRef.current;
    if (el && typeof el.requestFullscreen === "function") {
      const p = el.requestFullscreen();
      if (p && typeof p.catch === "function") p.catch(() => setFsCss(true));
    } else {
      setFsCss(true);
    }
  }, [fsNative, fsCss]);

  async function handleRegenerate() {
    if (!deck || regenerating) return;
    setRegenError(null);
    setRegenerating(true);
    const id = newTaskId();
    setRegenTaskId(id);
    const ctrl = new AbortController();
    regenAbortRef.current = ctrl;
    try {
      const fresh = await generateDeck(deck.prompt, ctrl.signal, id);
      try {
        sessionStorage.setItem(`deck:${fresh.id}`, JSON.stringify(fresh));
      } catch {
        /* 存储已满时忽略 */
      }
      router.push(`/preview?id=${fresh.id}`);
    } catch (e) {
      setRegenerating(false);
      if (e instanceof GenerateError && e.code === "aborted") return;
      setRegenError(
        e instanceof GenerateError ? e.message : "重新生成失败，请稍后重试。"
      );
    } finally {
      regenAbortRef.current = null;
    }
  }

  if (loadError) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-4">
        <Logo size={40} />
        <p className="text-ink-500 dark:text-ink-300">{loadError}</p>
        <Link href="/" className="btn-primary btn-md">
          返回首页
        </Link>
      </div>
    );
  }

  if (!deck) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="flex flex-col items-center gap-3 text-ink-500 dark:text-ink-300">
          <span className="h-9 w-9 animate-spin rounded-full border-[3px] border-brand-200 border-t-brand-600 dark:border-brand-500/25 dark:border-t-brand-400" />
          <span className="text-sm">正在加载课件…</span>
        </div>
      </div>
    );
  }

  const slide = deck.slides[index];
  const lectureActive = lecture.state.active;

  return (
    <div className="flex min-h-screen flex-col bg-ink-50 dark:bg-ink-950">
      {regenerating && (
        <GeneratingOverlay
          prompt={deck.prompt}
          taskId={regenTaskId ?? undefined}
          onCancel={() => regenAbortRef.current?.abort()}
        />
      )}

      {/* Toolbar */}
      <header className="sticky top-0 z-40 border-b border-white/60 bg-white/70 backdrop-blur-xl dark:border-white/[0.08] dark:bg-ink-950/70">
        <div className="flex h-14 items-center gap-3 px-3 sm:px-5">
          <Link href="/" className="icon-btn" aria-label="返回课程首页">
            <Icon name="arrow-left" size={17} />
          </Link>
          <span className="h-5 w-px bg-ink-200 dark:bg-white/10" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-sm font-semibold text-ink-900 dark:text-white">
              {deck.title}
            </h1>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              onClick={() => (lectureActive ? lecture.stop() : lecture.start(index))}
              className={
                lectureActive ? "btn-danger-ghost btn-sm" : "btn-primary btn-sm"
              }
            >
              <Icon name={lectureActive ? "stop" : "cap"} size={14} />
              <span className="hidden sm:inline">
                {lectureActive ? "退出讲解" : "AI 老师讲解"}
              </span>
              <span className="sm:hidden">{lectureActive ? "退出" : "讲解"}</span>
            </button>
            <a href={downloadUrl(deck.id)} download className="btn-secondary btn-sm">
              <Icon name="download" size={14} />
              <span className="hidden sm:inline">下载 PPT</span>
              <span className="sm:hidden">下载</span>
            </a>
            <ThemeToggle className="h-8 w-8" />
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-[1560px] flex-1 flex-col gap-4 p-3 sm:p-4 lg:flex-row">
        {/* Thumbnail rail */}
        <aside className="order-2 lg:order-1 lg:w-48 lg:shrink-0 xl:w-52">
          <div className="scrollbar-thin flex gap-2.5 overflow-x-auto pb-2 lg:max-h-[calc(100vh-140px)] lg:flex-col lg:overflow-y-auto lg:overflow-x-hidden lg:pb-0 lg:pr-1.5">
            {deck.slides.map((s, i) => (
              <button
                key={i}
                onClick={() => changePage(i)}
                aria-label={`第 ${i + 1} 页`}
                aria-current={i === index ? "true" : undefined}
                className={`group relative w-36 shrink-0 overflow-hidden rounded-lg border bg-white text-left transition-all duration-200 dark:bg-ink-900 lg:w-full ${
                  i === index
                    ? "border-brand-500 shadow-ring"
                    : "border-ink-200 hover:border-brand-300 hover:shadow-xs dark:border-white/10 dark:hover:border-brand-400/60"
                }`}
              >
                <div className="pointer-events-none">
                  <SlideView
                    slide={s}
                    index={i}
                    total={total}
                    deckTitle={deck.title}
                    audience={deck.audience}
                  />
                </div>
                <span
                  className={`absolute left-1.5 top-1.5 rounded-md px-1.5 py-0.5 text-[10px] font-semibold tabular-nums transition-colors ${
                    i === index
                      ? "bg-brand-600 text-white"
                      : "bg-ink-900/55 text-white"
                  }`}
                >
                  {i + 1}
                </span>
              </button>
            ))}
          </div>
        </aside>

        {/* Canvas */}
        <main className="order-1 min-w-0 flex-1 lg:order-2">
          <div className="flex min-h-full flex-col items-center justify-center rounded-2xl border border-ink-200/50 bg-ink-100/60 bg-[radial-gradient(ellipse_60%_45%_at_50%_0%,rgba(99,102,241,0.08),transparent)] p-3 dark:border-white/[0.06] dark:bg-white/[0.02] dark:bg-[radial-gradient(ellipse_60%_45%_at_50%_0%,rgba(99,102,241,0.14),transparent)] sm:p-6">
            <div
              ref={stageRef}
              className={
                fullscreen
                  ? `flex h-full w-full max-w-none flex-col items-center justify-center gap-5 bg-ink-950 px-6 py-6 ${
                      fsCss ? "fixed inset-0 z-50" : ""
                    }`
                  : "w-full max-w-[1080px]"
              }
            >
              <div
                key={index}
                className={`overflow-hidden rounded-xl bg-white shadow-card dark:shadow-[0_18px_50px_-18px_rgba(0,0,0,0.7)] ${
                  fullscreen ? "w-full max-w-[min(1400px,calc((100vh-160px)*16/9))]" : ""
                }`}
              >
                <SlideView
                  slide={slide}
                  index={index}
                  total={total}
                  deckTitle={deck.title}
                  audience={deck.audience}
                  highlight={lecture.highlight}
                  animate
                />
              </div>
              <div className={`flex items-center justify-center gap-2 sm:gap-3 ${fullscreen ? "" : "mt-4"}`}>
                <button
                  onClick={() => setAutoPlay((v) => !v)}
                  disabled={lectureActive}
                  className={autoPlay ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
                  aria-label={autoPlay ? "暂停自动播放" : "自动播放"}
                >
                  <Icon name={autoPlay ? "pause" : "play"} size={14} />
                  <span className="hidden sm:inline">{autoPlay ? "暂停播放" : "自动播放"}</span>
                </button>
                <button onClick={prev} disabled={index === 0} className="btn-secondary btn-sm" aria-label="上一页">
                  <Icon name="chevron-left" size={14} />
                  <span className="hidden sm:inline">上一页</span>
                </button>
                <div className="relative min-w-[72px] overflow-hidden rounded-md px-2 py-1 text-center text-sm tabular-nums text-ink-500 dark:text-ink-300">
                  {index + 1} / {total}
                  {autoPlay && (
                    <span
                      key={index}
                      className="autoplay-progress absolute bottom-0 left-0 h-0.5 bg-brand-500"
                      style={{ animationDuration: `${AUTOPLAY_MS}ms` }}
                    />
                  )}
                </div>
                <button onClick={next} disabled={index === total - 1} className="btn-secondary btn-sm" aria-label="下一页">
                  <span className="hidden sm:inline">下一页</span>
                  <Icon name="chevron-right" size={14} />
                </button>
                <button
                  onClick={toggleFullscreen}
                  className="btn-secondary btn-sm"
                  aria-label={fullscreen ? "退出全屏" : "全屏"}
                >
                  <Icon name={fullscreen ? "compress" : "expand"} size={14} />
                  <span className="hidden sm:inline">{fullscreen ? "退出全屏" : "全屏"}</span>
                </button>
              </div>
              {regenError && (
                <p className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-center text-sm text-rose-600 dark:border-rose-400/25 dark:bg-rose-500/10 dark:text-rose-300">
                  {regenError}
                </p>
              )}
            </div>
          </div>
        </main>

        {/* Right column */}
        <aside className="order-3 flex flex-col gap-4 lg:w-72 lg:shrink-0 xl:w-80">
          {lectureActive ? (
            <LecturePanel
              state={lecture.state}
              progress={lecture.progress}
              total={total}
              onStart={() =>
                lecture.state.status === "finished"
                  ? lecture.playPage(0)
                  : lecture.start(index)
              }
              onPause={lecture.pause}
              onResume={lecture.resume}
              onReplay={lecture.replayPage}
              onPrev={() => changePage(lecture.state.pageIndex - 1)}
              onNext={() => changePage(lecture.state.pageIndex + 1)}
              onStop={lecture.stop}
              onRate={lecture.setRate}
              onToggleVoice={lecture.toggleVoice}
              onRetry={() => lecture.playPage(lecture.state.pageIndex)}
            />
          ) : (
            <div className="panel">
              <div className="flex items-center gap-2.5">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-white">
                  <Icon name="cap" size={17} />
                </span>
                <div>
                  <div className="text-sm font-semibold text-ink-900 dark:text-white">AI 老师讲解</div>
                  <div className="text-[11px] text-ink-400">逐页讲解 · 文字同步高亮</div>
                </div>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-ink-500 dark:text-ink-300">
                AI 老师将按页面顺序讲解知识点、分析代码与运行结果，讲解到的内容会在课件上同步高亮。
              </p>
              <button onClick={() => lecture.start(index)} className="btn-primary btn-md mt-4 w-full">
                <Icon name="play" size={14} />
                开始讲解
              </button>
            </div>
          )}

          <div className="panel">
            <h2 className="text-sm font-semibold leading-snug text-ink-900 dark:text-white">
              {deck.title}
            </h2>
            {deck.subtitle && (
              <p className="mt-1 text-xs text-ink-500 dark:text-ink-300">{deck.subtitle}</p>
            )}
            <dl className="mt-4 flex flex-col gap-2.5 text-xs">
              <div className="flex justify-between">
                <dt className="text-ink-400">总页数</dt>
                <dd className="font-medium text-ink-700 dark:text-ink-200">{total} 页</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-ink-400">教学对象</dt>
                <dd className="font-medium text-ink-700 dark:text-ink-200">{deck.audience}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-ink-400">比例</dt>
                <dd className="font-medium text-ink-700 dark:text-ink-200">16:9 宽屏</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-ink-400">状态</dt>
                <dd className="font-medium text-emerald-600 dark:text-emerald-400">已生成</dd>
              </div>
            </dl>
            <div className="mt-4 rounded-xl bg-ink-50 px-3.5 py-2.5 text-xs leading-relaxed text-ink-500 dark:bg-white/5 dark:text-ink-300">
              原始需求：{deck.prompt}
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-ink-400">
              重新生成会按原始需求再产出一份新课件，当前课件仍保留在历史课程中。
            </p>
            <button
              onClick={handleRegenerate}
              disabled={regenerating}
              className="btn-secondary btn-sm mt-2 w-full"
            >
              <Icon name="refresh" size={13} />
              重新生成一份
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}

export default function PreviewPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center">
          <div className="flex flex-col items-center gap-3 text-ink-500">
            <span className="h-9 w-9 animate-spin rounded-full border-[3px] border-brand-200 border-t-brand-600" />
            <span className="text-sm">正在加载课件…</span>
          </div>
        </div>
      }
    >
      <PreviewInner />
    </Suspense>
  );
}