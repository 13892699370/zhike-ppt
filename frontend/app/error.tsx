"use client";

import Link from "next/link";
import Icon from "@/components/ui/Icon";

export default function ErrorBoundary({
  error,
  reset
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400">
        <Icon name="alert" size={22} />
      </span>
      <h1 className="text-lg font-semibold text-ink-900 dark:text-white">页面出错了</h1>
      <p className="max-w-sm text-sm leading-relaxed text-ink-500 dark:text-ink-300">
        {error?.message || "页面遇到了意外错误，请重试或返回首页。"}
      </p>
      <div className="flex gap-2">
        <button onClick={reset} className="btn-primary btn-md">
          重试
        </button>
        <Link href="/" className="btn-secondary btn-md">
          返回首页
        </Link>
      </div>
    </div>
  );
}
