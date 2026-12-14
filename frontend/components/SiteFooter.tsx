"use client";

import { useState } from "react";
import Icon from "./ui/Icon";
import Modal from "./ui/Modal";

const FEATURES = [
  {
    icon: "bulb" as const,
    title: "理解教学需求",
    desc: "自动分析课程主题、学生基础与教学目标，零基础学生也能听懂。"
  },
  {
    icon: "layers" as const,
    title: "智能规划大纲",
    desc: "从封面、学习目标到课堂练习与总结，AI 规划完整教学结构。"
  },
  {
    icon: "layout" as const,
    title: "专业课件排版",
    desc: "统一视觉风格、代码高亮框、重点突出，16:9 宽屏适合教室投影。"
  },
  {
    icon: "download" as const,
    title: "真实 PPTX 下载",
    desc: "生成可直接打开、编辑的 PowerPoint 文件，随时二次修改。"
  }
];

const FLOW = [
  "输入课程主题",
  "AI 分析需求",
  "生成课程大纲",
  "生成教学内容",
  "排版 PPTX",
  "预览并下载"
];

export default function SiteFooter() {
  const [info, setInfo] = useState<"features" | "how" | null>(null);

  return (
    <footer className="border-t border-ink-100 px-4 py-8 dark:border-white/[0.06]">
      <div className="mx-auto flex max-w-6xl flex-col items-center gap-3 text-xs text-ink-400 sm:flex-row sm:justify-between">
        <span>智课 PPT · 让每一堂课，都有专业的 AI 课件</span>
        <div className="flex items-center gap-4">
          <button
            onClick={() => setInfo("features")}
            className="transition-colors hover:text-ink-700 dark:hover:text-ink-200"
          >
            产品介绍
          </button>
          <button
            onClick={() => setInfo("how")}
            className="transition-colors hover:text-ink-700 dark:hover:text-ink-200"
          >
            工作流程
          </button>
        </div>
      </div>

      {info === "features" && (
        <Modal onClose={() => setInfo(null)} wide>
          <h3 className="text-lg font-semibold text-ink-900 dark:text-white">产品介绍</h3>
          <p className="mt-1.5 text-sm text-ink-500 dark:text-ink-300">
            专注一件事：把一句话变成一堂可以直接上课的 PPT。
          </p>
          <div className="mt-5 flex flex-col gap-4">
            {FEATURES.map((f) => (
              <div key={f.title} className="flex items-start gap-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
                  <Icon name={f.icon} size={17} />
                </span>
                <div>
                  <div className="text-sm font-semibold text-ink-900 dark:text-white">{f.title}</div>
                  <p className="mt-0.5 text-xs leading-relaxed text-ink-500 dark:text-ink-300">{f.desc}</p>
                </div>
              </div>
            ))}
          </div>
          <button onClick={() => setInfo(null)} className="btn-primary btn-md mt-6 w-full">
            知道了
          </button>
        </Modal>
      )}

      {info === "how" && (
        <Modal onClose={() => setInfo(null)}>
          <h3 className="text-lg font-semibold text-ink-900 dark:text-white">工作流程</h3>
          <p className="mt-1.5 text-sm text-ink-500 dark:text-ink-300">六步完成备课，全程自动。</p>
          <ol className="mt-5 flex flex-col gap-3">
            {FLOW.map((s, i) => (
              <li key={s} className="flex items-center gap-3">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-brand-200 bg-white text-xs font-semibold text-brand-600 dark:border-brand-400/30 dark:bg-white/5 dark:text-brand-300">
                  {i + 1}
                </span>
                <span className="text-sm font-medium text-ink-700 dark:text-ink-200">{s}</span>
              </li>
            ))}
          </ol>
          <button onClick={() => setInfo(null)} className="btn-primary btn-md mt-6 w-full">
            知道了
          </button>
        </Modal>
      )}
    </footer>
  );
}
