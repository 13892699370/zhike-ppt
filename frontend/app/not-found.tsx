import Link from "next/link";
import Logo from "@/components/Logo";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center">
      <Logo size={40} />
      <h1 className="text-lg font-semibold text-ink-900 dark:text-white">页面不存在</h1>
      <p className="max-w-sm text-sm leading-relaxed text-ink-500 dark:text-ink-300">
        你访问的页面可能已被移动或删除。
      </p>
      <Link href="/" className="btn-primary btn-md">
        返回首页
      </Link>
    </div>
  );
}
