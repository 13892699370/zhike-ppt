"use client";

import { useEffect, useState } from "react";
import { cancelJob, fetchJob } from "@/lib/api";
import type { JobStage, JobState } from "@/lib/types";
import Icon from "./ui/Icon";

function StageRow({ stage }: { stage: JobStage }) {
  const icon =
    stage.status === "done" ? (
      <span className="flex h-4 w-4 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
        <Icon name="check" size={11} />
      </span>
    ) : stage.status === "running" ? (
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
    ) : stage.status === "failed" ? (
      <span className="flex h-4 w-4 items-center justify-center rounded-full bg-rose-500/15 text-rose-600 dark:text-rose-400">
        <Icon name="x" size={11} />
      </span>
    ) : stage.status === "skipped" ? (
      <span className="flex h-4 w-4 items-center justify-center">
        <span className="h-0.5 w-2.5 rounded-full bg-ink-300 dark:bg-ink-500" />
      </span>
    ) : (
      <span className="h-4 w-4 rounded-full border border-ink-200 dark:border-white/15" />
    );

  return (
    <li
      className={`flex items-center gap-2.5 text-xs ${
        stage.status === "pending"
          ? "text-ink-300 dark:text-ink-500"
          : "text-ink-600 dark:text-ink-200"
      }`}
    >
      {icon}
      <span className="truncate">{stage.label}</span>
      {stage.status === "skipped" && (
        <span className="shrink-0 text-[11px] text-ink-400">与大纲规划合并</span>
      )}
      {stage.status === "done" && stage.ms !== null && stage.ms >= 1000 && (
        <span className="shrink-0 tabular-nums text-[11px] text-ink-400">
          {(stage.ms / 1000).toFixed(1)}s
        </span>
      )}
    </li>
  );
}

export default function GeneratingOverlay({
  prompt,
  onCancel,
  taskId
}: {
  prompt: string;
  onCancel?: () => void;
  taskId?: string;
}) {
  const [seconds, setSeconds] = useState(0);
  const [job, setJob] = useState<JobState | null>(null);
  const [canceling, setCanceling] = useState(false);

  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  // 阶段状态只来自后端任务快照，不按等待时间推算
  useEffect(() => {
    if (!taskId) return;
    let alive = true;
    const poll = async () => {
      try {
        const state = await fetchJob(taskId);
        if (alive) setJob(state);
      } catch {
        /* 轮询失败时保留上一次真实状态，不伪造进度 */
      }
    };
    poll();
    const timer = setInterval(poll, 1000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [taskId]);

  async function handleCancel() {
    if (canceling) return;
    setCanceling(true);
    if (taskId) {
      try {
        await cancelJob(taskId);
      } catch {
        /* 取消请求失败时仍然中断等待，由后端自行收尾 */
      }
    }
    onCancel?.();
  }

  const stages = job?.stages ?? [];

  return (
    <div
      className="modal-overlay animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-label="AI 正在制作课件"
    >
      <div className="w-full max-w-md rounded-3xl border border-white/70 bg-white/95 p-7 shadow-modal backdrop-blur-xl animate-scale-in dark:border-white/10 dark:bg-ink-900/95">
        <div className="mb-5 flex items-center gap-4">
          <span className="relative flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 via-brand-600 to-violet-600 text-white shadow-glow">
            <Icon name="sparkles" size={22} />
            <span className="absolute inset-0 animate-pulse-ring rounded-2xl" />
          </span>
          <div>
            <div className="text-lg font-semibold text-ink-900 dark:text-white">AI 正在制作课件</div>
            <div className="mt-0.5 text-sm text-ink-500 dark:text-ink-300">
              通常需要 30～90 秒 · 已等待 <span className="tabular-nums">{seconds}</span> 秒
            </div>
          </div>
        </div>

        <p className="mb-5 line-clamp-2 rounded-xl bg-ink-50 px-4 py-3 text-sm text-ink-500 dark:bg-white/5 dark:text-ink-300">
          「{prompt}」
        </p>

        {stages.length > 0 ? (
          <ul className="space-y-2" aria-label="生成阶段">
            {stages.map((stage) => (
              <StageRow key={stage.name} stage={stage} />
            ))}
          </ul>
        ) : (
          <>
            <div
              className="h-1.5 w-full overflow-hidden rounded-full bg-ink-100 dark:bg-white/10"
              role="progressbar"
              aria-label="课件生成进度"
            >
              <div className="indeterminate-bar h-full w-1/3 rounded-full bg-gradient-to-r from-brand-500 to-violet-500" />
            </div>
            <p className="mt-3 text-xs leading-relaxed text-ink-400">
              AI 会依次完成：分析教学需求 → 规划课程大纲 → 撰写教学内容 → 排版 PPTX 文件。
            </p>
          </>
        )}

        {onCancel && (
          <div className="mt-5 flex items-center justify-between gap-3">
            <span className="text-[11px] leading-relaxed text-ink-400">
              {job
                ? "取消会停止本次生成，已生成的部分不会保存为课程。"
                : "取消只是停止等待，已生成的课件仍会出现在历史课程中。"}
            </span>
            <button onClick={handleCancel} disabled={canceling} className="btn-ghost btn-sm shrink-0">
              {canceling ? "正在取消…" : "取消"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
