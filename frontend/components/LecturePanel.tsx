"use client";

import type { LectureState } from "@/lib/useLecture";
import Icon from "./ui/Icon";

const STATUS_TEXT: Record<LectureState["status"], string> = {
  idle: "未开始",
  loading: "正在准备讲稿…",
  playing: "正在讲解",
  paused: "已暂停",
  between: "等待下一页",
  finished: "讲解完成",
  empty: "本页无可讲解内容",
  error: "讲解出错"
};

const STATUS_STYLE: Record<LectureState["status"], string> = {
  idle: "bg-ink-100 text-ink-500 dark:bg-white/10 dark:text-ink-300",
  loading: "bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300",
  playing: "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400",
  paused: "bg-amber-50 text-amber-600 dark:bg-amber-500/15 dark:text-amber-400",
  between: "bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300",
  finished: "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400",
  empty: "bg-ink-100 text-ink-500 dark:bg-white/10 dark:text-ink-300",
  error: "bg-rose-50 text-rose-600 dark:bg-rose-500/15 dark:text-rose-300"
};

export default function LecturePanel({
  state,
  progress,
  total,
  onStart,
  onPause,
  onResume,
  onReplay,
  onPrev,
  onNext,
  onStop,
  onRate,
  onToggleVoice,
  onRetry
}: {
  state: LectureState;
  progress: number;
  total: number;
  onStart: () => void;
  onPause: () => void;
  onResume: () => void;
  onReplay: () => void;
  onPrev: () => void;
  onNext: () => void;
  onStop: () => void;
  onRate: (r: number) => void;
  onToggleVoice: () => void;
  onRetry: () => void;
}) {
  const seg = state.segments[state.segIndex];
  const playing = state.status === "playing";
  const paused = state.status === "paused";

  return (
    <div className="panel border-brand-100 shadow-soft dark:border-brand-400/20">
      {/* Teacher identity */}
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span
            className={`flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-white ${
              playing ? "animate-pulse-ring" : ""
            }`}
          >
            <Icon name="cap" size={17} />
          </span>
          <div>
            <div className="text-sm font-semibold text-ink-900 dark:text-white">AI 老师</div>
            <div className="text-[11px] text-ink-400 dark:text-ink-500">中文普通话 · 逐页讲解</div>
          </div>
        </div>
        <span className={`chip ${STATUS_STYLE[state.status]}`}>
          {playing && (
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
          )}
          {STATUS_TEXT[state.status]}
        </span>
      </div>

      {/* Progress */}
      <div className="mb-1.5 flex items-center justify-between text-xs text-ink-500 dark:text-ink-400">
        <span>
          当前讲解：第 {state.pageIndex + 1} 页 / 共 {total} 页
        </span>
        <span className="tabular-nums font-medium">{progress}%</span>
      </div>
      <div className="h-1 overflow-hidden rounded-full bg-ink-100 dark:bg-white/10">
        <div
          className="h-full rounded-full bg-brand-500 transition-all duration-500 ease-out"
          style={{ width: `${progress}%` }}
        />
      </div>

      {/* Current segment */}
      {seg && (playing || paused) && (
        <div className="mt-3.5 rounded-xl bg-ink-50 px-3.5 py-3 dark:bg-white/5">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] font-medium text-ink-400 dark:text-ink-500">
            <Icon name="quote" size={11} />
            正在讲解
          </div>
          <p className="scrollbar-thin max-h-24 overflow-y-auto text-xs leading-relaxed text-ink-700 dark:text-ink-200">
            {seg.text}
          </p>
        </div>
      )}

      {state.ttsFallback && (
        <p className="mt-2.5 flex items-center gap-1.5 text-xs text-amber-600 dark:text-amber-300">
          <Icon name="alert" size={12} />
          服务端语音不可用，已切换为浏览器本地语音。
        </p>
      )}

      {state.status === "empty" && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-ink-200 bg-ink-50 px-3.5 py-2.5 text-xs text-ink-600 dark:border-white/10 dark:bg-white/5 dark:text-ink-300">
          <Icon name="alert" size={13} className="mt-0.5" />
          <span>当前页面没有可讲解内容。可以切换到其他页面继续讲解。</span>
        </div>
      )}

      {state.status === "error" && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-600 dark:border-rose-400/25 dark:bg-rose-500/10 dark:text-rose-300">
          <Icon name="alert" size={13} className="mt-0.5" />
          <span>
            {state.error}
            <button onClick={onRetry} className="ml-2 font-semibold underline">
              重试
            </button>
          </span>
        </div>
      )}

      {/* Transport controls */}
      <div className="mt-4 grid grid-cols-2 gap-2">
        {!playing && !paused ? (
          <button
            onClick={onStart}
            disabled={state.status === "loading"}
            className="btn-primary col-span-2 py-2.5"
          >
            <Icon name={state.status === "finished" ? "replay" : "play"} size={14} />
            {state.status === "finished" ? "重新开始讲解" : "开始讲解"}
          </button>
        ) : playing ? (
          <button onClick={onPause} className="btn-secondary col-span-2 border-amber-200 bg-amber-50 py-2.5 text-amber-700 hover:bg-amber-100 dark:border-amber-400/25 dark:bg-amber-500/10 dark:text-amber-300 dark:hover:bg-amber-500/15">
            <Icon name="pause" size={14} />
            暂停讲解
          </button>
        ) : (
          <button onClick={onResume} className="btn-primary col-span-2 py-2.5">
            <Icon name="play" size={14} />
            继续讲解
          </button>
        )}
        <button onClick={onPrev} disabled={state.pageIndex === 0} className="btn-secondary py-2 text-xs">
          <Icon name="chevron-left" size={13} />
          上一页
        </button>
        <button onClick={onNext} disabled={state.pageIndex >= total - 1} className="btn-secondary py-2 text-xs">
          下一页
          <Icon name="chevron-right" size={13} />
        </button>
        <button onClick={onReplay} className="btn-secondary py-2 text-xs">
          <Icon name="replay" size={13} />
          重新讲解本页
        </button>
        <button onClick={onStop} className="btn-danger-ghost py-2 text-xs">
          <Icon name="stop" size={12} />
          结束讲解
        </button>
      </div>

      {/* Rate */}
      <div className="mt-4 flex items-center gap-3 border-t border-ink-100 pt-4 dark:border-white/10">
        <Icon name="gauge" size={14} className="text-ink-400" />
        <span className="field-label w-7 shrink-0">语速</span>
        <input
          type="range"
          min={0.7}
          max={1.5}
          step={0.1}
          value={state.rate}
          onChange={(e) => onRate(Number(e.target.value))}
          aria-label="语速"
          className="h-1 flex-1 cursor-pointer accent-brand-600"
        />
        <span className="w-9 shrink-0 text-right text-xs tabular-nums font-medium text-ink-700 dark:text-ink-200">
          {state.rate.toFixed(1)}x
        </span>
      </div>

      {/* Voice switch */}
      <div className="mt-3.5 flex items-center justify-between">
        <span className="flex items-center gap-2 text-xs text-ink-500 dark:text-ink-400">
          <Icon name={state.voiceOn ? "mic" : "mic-off"} size={14} className="text-ink-400" />
          语音播放
        </span>
        <button
          onClick={onToggleVoice}
          role="switch"
          aria-checked={state.voiceOn}
          aria-label="语音播放开关"
          className={`relative h-6 w-11 rounded-full transition-colors duration-200 ${
            state.voiceOn ? "bg-brand-600" : "bg-ink-300 dark:bg-white/20"
          }`}
        >
          <span
            className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow-xs transition-all duration-200 ${
              state.voiceOn ? "left-[22px]" : "left-0.5"
            }`}
          />
        </button>
      </div>
      {!state.voiceOn && (
        <p className="mt-1.5 text-xs text-ink-400 dark:text-ink-500">
          静音模式：高亮仍按语音时长同步推进。
        </p>
      )}
    </div>
  );
}