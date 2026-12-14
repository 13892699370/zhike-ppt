"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Navbar from "@/components/Navbar";
import GeneratingOverlay from "@/components/GeneratingOverlay";
import HistorySection from "@/components/HistorySection";
import SiteFooter from "@/components/SiteFooter";
import Icon from "@/components/ui/Icon";
import Modal from "@/components/ui/Modal";
import { generateDeck, fetchHealth, newTaskId, GenerateError } from "@/lib/api";

const EXAMPLES = [
  "Python print() 入门教学",
  "HTML 网页制作基础",
  "数学一次函数教学",
  "物理牛顿第一定律"
];

export default function HomePage() {
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const [hint, setHint] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [error, setError] = useState<GenerateError | null>(null);
  const [aiConfigured, setAiConfigured] = useState<boolean | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    fetchHealth().then((h) => setAiConfigured(h.ai_configured));
  }, []);

  async function handleGenerate() {
    if (generating) return;
    const text = prompt.trim();
    if (!text) {
      // 主按钮不置灰：空输入时把焦点带回输入框并给出提示，避免首屏出现一个“坏掉”的按钮
      setHint("请先输入课程主题，例如：Python print() 入门教学");
      textareaRef.current?.focus();
      return;
    }
    setHint(null);
    setError(null);
    setGenerating(true);
    const id = newTaskId();
    setTaskId(id);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const deck = await generateDeck(text, ctrl.signal, id);
      try {
        sessionStorage.setItem(`deck:${deck.id}`, JSON.stringify(deck));
      } catch {
        /* 存储已满时忽略 */
      }
      router.push(`/preview?id=${deck.id}`);
    } catch (e) {
      setGenerating(false);
      if (e instanceof GenerateError && e.code === "aborted") return;
      setError(
        e instanceof GenerateError
          ? e
          : new GenerateError("error", "生成失败，请稍后重试。")
      );
    } finally {
      abortRef.current = null;
    }
  }

  return (
    <div className="relative min-h-screen">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[520px] bg-[radial-gradient(ellipse_60%_55%_at_50%_0%,rgba(99,102,241,0.08),transparent)] dark:bg-[radial-gradient(ellipse_60%_55%_at_50%_0%,rgba(99,102,241,0.18),transparent)]"
      />
      <Navbar />

      {generating && (
        <GeneratingOverlay
          prompt={prompt}
          taskId={taskId ?? undefined}
          onCancel={() => abortRef.current?.abort()}
        />
      )}

      <main>
        <section id="create" className="relative px-4 pb-4 pt-12 sm:px-6 sm:pb-8 sm:pt-16">
          <div className="mx-auto max-w-3xl text-center">
            <h1 className="animate-fade-up text-4xl font-semibold leading-[1.15] tracking-tight text-ink-900 sm:text-[52px] dark:text-white">
              让每一堂课，
              <br className="sm:hidden" />
              都有
              <span className="text-brand-600 dark:text-brand-400">专业的 AI 课件</span>
            </h1>
            <p
              className="mx-auto mt-5 max-w-xl animate-fade-up text-base leading-relaxed text-ink-500 sm:text-lg dark:text-ink-300"
              style={{ animationDelay: "0.06s" }}
            >
              告诉 AI 你想讲什么，让备课变得简单。
            </p>
          </div>

          {/* AI composer */}
          <div className="mx-auto mt-9 max-w-2xl animate-fade-up" style={{ animationDelay: "0.12s" }}>
            <div className="rounded-3xl border border-ink-200/80 bg-white p-2 shadow-lift transition-all duration-300 focus-within:border-brand-400 focus-within:shadow-[0_0_0_4px_rgba(99,102,241,0.12)] dark:border-white/10 dark:bg-ink-900">
              <textarea
                ref={textareaRef}
                value={prompt}
                onChange={(e) => {
                  setPrompt(e.target.value);
                  if (hint) setHint(null);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                    handleGenerate();
                  }
                }}
                rows={4}
                maxLength={500}
                placeholder="描述你想制作的课程，例如：Python print() 入门教学……"
                aria-label="课程描述"
                className="w-full resize-none rounded-2xl bg-transparent px-4 py-3 text-[15px] leading-relaxed text-ink-900 placeholder:text-ink-400 focus:outline-none dark:text-white dark:placeholder:text-ink-500"
              />
              <div className="flex items-center justify-between gap-3 px-3 pb-1.5">
                <span className="hidden text-xs text-ink-400 sm:inline">
                  {prompt.length}/500 · Ctrl + Enter 快速生成
                </span>
                <span className="text-xs text-ink-400 sm:hidden">{prompt.length}/500</span>
                <button onClick={handleGenerate} disabled={generating} className="btn-primary btn-md">
                  <Icon name="sparkles" size={15} />
                  生成 PPT
                </button>
              </div>
            </div>

            {hint && (
              <p role="status" className="mt-3 text-center text-xs text-amber-600 dark:text-amber-400">
                {hint}
              </p>
            )}

            {/* Examples */}
            <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
              <span className="text-xs text-ink-400">试试：</span>
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => {
                    setPrompt(ex);
                    setHint(null);
                  }}
                  className="rounded-full border border-ink-200/80 bg-white px-3.5 py-1.5 text-xs text-ink-500 transition-colors duration-200 hover:border-brand-300 hover:text-brand-700 dark:border-white/10 dark:bg-white/[0.04] dark:text-ink-300 dark:hover:border-brand-400/40 dark:hover:text-brand-300"
                >
                  {ex}
                </button>
              ))}
            </div>

            {aiConfigured === false && (
              <div className="mt-6 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3.5 text-sm leading-relaxed text-amber-800 dark:border-amber-400/25 dark:bg-amber-500/10 dark:text-amber-200">
                <Icon name="alert" size={16} className="mt-0.5" />
                <span>
                  <strong>AI 尚未配置。</strong>
                  请在 <code className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs dark:bg-amber-500/15">backend/.env</code>{" "}
                  中填写 <code className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs dark:bg-amber-500/15">LLM_API_KEY</code>{" "}
                  等配置后重启后端，详见项目 README。未配置时无法生成课件。
                </span>
              </div>
            )}
          </div>
        </section>

        <div className="px-4 pb-16 sm:px-6">
          <HistorySection />
        </div>
      </main>

      <SiteFooter />

      {/* Error modal */}
      {error && (
        <Modal onClose={() => setError(null)} wide>
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400">
            <Icon name="alert" size={20} />
          </div>
          <h3 className="text-lg font-semibold text-ink-900 dark:text-white">生成失败</h3>
          <p className="mt-2 text-sm leading-relaxed text-ink-500 dark:text-ink-300">{error.message}</p>
          {error.code === "ai_not_configured" && (
            <div className="mt-4 rounded-xl bg-ink-50 p-4 font-mono text-xs leading-relaxed text-ink-500 dark:bg-white/5 dark:text-ink-300">
              # backend/.env
              <br />
              LLM_API_KEY=你的密钥
              <br />
              LLM_BASE_URL=https://api.deepseek.com/v1
              <br />
              LLM_MODEL=deepseek-chat
            </div>
          )}
          <button onClick={() => setError(null)} className="btn-primary btn-md mt-6 w-full">
            知道了
          </button>
        </Modal>
      )}
    </div>
  );
}
