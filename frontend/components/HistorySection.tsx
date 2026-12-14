"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import SlideView from "./SlideView";
import Icon from "./ui/Icon";
import Modal from "./ui/Modal";
import { listDecks, renameDeck, deleteDeck, GenerateError } from "@/lib/api";
import type { DeckSummary } from "@/lib/types";

function fmtDate(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "";
  return d.toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" });
}

function fmtDateTime(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "";
  return d.toLocaleString("zh-CN", {
    month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit"
  });
}

/** 预览页用 sessionStorage 秒开，课程改名或删除后必须丢弃旧缓存。 */
function dropDeckCache(id: string) {
  try {
    sessionStorage.removeItem(`deck:${id}`);
  } catch {
    /* 隐私模式下不可用，忽略 */
  }
}

function CardMenu({
  onOpen,
  onRename,
  onDelete
}: {
  onOpen: () => void;
  onRename: () => void;
  onDelete: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDoc(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  return (
    <div ref={ref} className="absolute right-2.5 top-2.5 z-10">
      <button
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpen((o) => !o);
        }}
        aria-label="课程操作菜单"
        className={`icon-btn h-8 w-8 rounded-full border border-ink-200/60 bg-white/95 shadow-xs backdrop-blur transition-opacity duration-200 hover:bg-white dark:border-white/10 dark:bg-ink-900/95 dark:hover:bg-ink-900 ${
          // 触屏没有 hover，菜单按钮必须常驻，否则手机上无法重命名/删除
          open ? "opacity-100" : "opacity-100 lg:opacity-0 lg:group-hover:opacity-100 focus-visible:opacity-100"
        }`}
      >
        <Icon name="more" size={15} />
      </button>
      {open && (
        <div className="menu right-0 mt-1.5 w-36">
          <button
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setOpen(false);
              onOpen();
            }}
            className="menu-item"
          >
            <Icon name="open" size={14} className="text-ink-400" />
            打开课程
          </button>
          <button
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setOpen(false);
              onRename();
            }}
            className="menu-item"
          >
            <Icon name="pencil" size={14} className="text-ink-400" />
            重命名
          </button>
          <button
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setOpen(false);
              onDelete();
            }}
            className="menu-item-danger"
          >
            <Icon name="trash" size={14} />
            删除
          </button>
        </div>
      )}
    </div>
  );
}

export default function HistorySection() {
  const router = useRouter();
  const [decks, setDecks] = useState<DeckSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<DeckSummary | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [deleting, setDeleting] = useState<DeckSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    listDecks()
      .then(setDecks)
      .catch((e) =>
        setError(e instanceof GenerateError ? e.message : "加载历史课程失败。")
      );
  }, []);

  useEffect(load, [load]);

  async function submitRename() {
    if (!renaming || busy) return;
    const title = renameValue.trim();
    if (!title) return;
    setBusy(true);
    setActionError(null);
    try {
      await renameDeck(renaming.id, title);
      dropDeckCache(renaming.id);
      setRenaming(null);
      load();
    } catch (e) {
      setActionError(e instanceof GenerateError ? e.message : "重命名失败。");
    } finally {
      setBusy(false);
    }
  }

  async function confirmDelete() {
    if (!deleting || busy) return;
    setBusy(true);
    setActionError(null);
    try {
      await deleteDeck(deleting.id);
      dropDeckCache(deleting.id);
      setDeleting(null);
      load();
    } catch (e) {
      setActionError(e instanceof GenerateError ? e.message : "删除失败。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="history" className="mx-auto mt-20 max-w-6xl scroll-mt-20">
      <div className="mb-6 flex items-end justify-between gap-4">
        <div className="min-w-0">
          <h2 className="section-title">最近的课程</h2>
          <p className="section-sub text-balance">继续你的教学创作，随时查看之前生成的课程。</p>
        </div>
        {decks && decks.length > 0 && (
          <button onClick={load} className="btn-ghost btn-sm shrink-0" aria-label="刷新历史课程">
            <Icon name="refresh" size={14} />
            刷新
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3.5 text-sm text-rose-600 dark:border-rose-400/25 dark:bg-rose-500/10 dark:text-rose-300">
          <Icon name="alert" size={16} />
          {error}
          <button onClick={load} className="ml-auto font-semibold underline">
            重试
          </button>
        </div>
      )}

      {!error && decks === null && (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="card overflow-hidden">
              <div className="aspect-video animate-pulse bg-ink-100 dark:bg-white/[0.06]" />
              <div className="space-y-2.5 p-4">
                <div className="h-4 w-3/4 animate-pulse rounded bg-ink-100 dark:bg-white/[0.06]" />
                <div className="h-3 w-1/2 animate-pulse rounded bg-ink-100 dark:bg-white/[0.06]" />
              </div>
            </div>
          ))}
        </div>
      )}

      {!error && decks !== null && decks.length === 0 && (
        <div className="rounded-3xl border border-dashed border-brand-200/60 bg-gradient-to-b from-brand-50/60 via-white/40 to-white px-6 py-16 text-center dark:border-brand-400/20 dark:from-brand-500/10 dark:via-transparent dark:to-transparent">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-white text-brand-500 shadow-glass dark:bg-white/[0.06] dark:text-brand-300 dark:shadow-none">
            <Icon name="book" size={24} />
          </div>
          <p className="text-[15px] font-semibold text-ink-900 dark:text-white">还没有创建过课程</p>
          <p className="mt-1.5 text-sm text-ink-500 dark:text-ink-300">
            输入一个教学主题，开始制作你的第一份 PPT 吧！
          </p>
        </div>
      )}

      {!error && decks !== null && decks.length > 0 && (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {decks.map((d) => (
            <article
              key={d.id}
              className="group card relative overflow-hidden transition-all duration-300 hover:-translate-y-1 hover:border-brand-200/80 hover:shadow-lift"
            >
              {/* 整卡可点击，但菜单按钮不能嵌在链接里（非法嵌套且会误触跳转） */}
              <Link
                href={`/preview?id=${d.id}`}
                aria-label={`打开课程：${d.title}`}
                className="absolute inset-0 z-0"
              />
              <CardMenu
                onOpen={() => router.push(`/preview?id=${d.id}`)}
                onRename={() => {
                  setRenaming(d);
                  setRenameValue(d.title);
                  setActionError(null);
                }}
                onDelete={() => {
                  setDeleting(d);
                  setActionError(null);
                }}
              />
              <div className="pointer-events-none overflow-hidden border-b border-ink-100 dark:border-white/[0.06]">
                <div className="transition-transform duration-500 group-hover:scale-[1.02]">
                  {d.cover_slide ? (
                    <SlideView
                      slide={d.cover_slide}
                      index={0}
                      total={d.slide_count}
                      deckTitle={d.title}
                      audience={d.audience}
                    />
                  ) : (
                    <div className="flex aspect-video items-center justify-center bg-brand-600 text-white">
                      <Icon name="monitor" size={32} />
                    </div>
                  )}
                </div>
              </div>
              <div className="pointer-events-none p-4">
                <h3 className="line-clamp-1 text-[15px] font-semibold text-ink-900 transition-colors group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">
                  {d.title}
                </h3>
                <div className="mt-2 flex items-center gap-2 text-xs text-ink-400">
                  <span className="inline-flex items-center gap-1">
                    <Icon name="clock" size={12} />
                    {fmtDate(d.created_at)}
                  </span>
                  <span className="chip bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
                    共 {d.slide_count} 页
                  </span>
                </div>
                <div className="mt-1.5 text-xs text-ink-400">
                  最近修改：{fmtDateTime(d.updated_at)}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Rename modal */}
      {renaming && (
        <Modal onClose={() => setRenaming(null)} canClose={!busy}>
          <h3 className="text-lg font-semibold text-ink-900 dark:text-white">重命名课程</h3>
          <input
            autoFocus
            value={renameValue}
            maxLength={60}
            onChange={(e) => setRenameValue(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submitRename()}
            className="input mt-4"
            aria-label="课程名称"
          />
          {actionError && <p className="mt-2 text-sm text-rose-600">{actionError}</p>}
          <div className="mt-5 flex justify-end gap-2">
            <button onClick={() => setRenaming(null)} disabled={busy} className="btn-ghost btn-md">
              取消
            </button>
            <button
              onClick={submitRename}
              disabled={busy || !renameValue.trim()}
              className="btn-primary btn-md"
            >
              {busy ? "保存中…" : "保存"}
            </button>
          </div>
        </Modal>
      )}

      {/* Delete confirm modal */}
      {deleting && (
        <Modal onClose={() => setDeleting(null)} canClose={!busy}>
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400">
            <Icon name="trash" size={19} />
          </div>
          <h3 className="text-lg font-semibold text-ink-900 dark:text-white">确定要删除这门课程吗？</h3>
          <p className="mt-2 text-sm leading-relaxed text-ink-500 dark:text-ink-300">
            「{deleting.title}」的课件记录与 PPTX 文件将被永久删除，无法恢复。
          </p>
          {actionError && <p className="mt-2 text-sm text-rose-600 dark:text-rose-400">{actionError}</p>}
          <div className="mt-5 flex justify-end gap-2">
            <button onClick={() => setDeleting(null)} disabled={busy} className="btn-ghost btn-md">
              取消
            </button>
            <button onClick={confirmDelete} disabled={busy} className="btn-danger btn-md">
              {busy ? "删除中…" : "确认删除"}
            </button>
          </div>
        </Modal>
      )}
    </section>
  );
}