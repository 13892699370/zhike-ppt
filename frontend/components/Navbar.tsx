import Link from "next/link";
import Logo from "./Logo";
import ThemeToggle from "./ThemeToggle";

export default function Navbar() {
  return (
    <header className="sticky top-0 z-40 border-b border-ink-100 bg-white/80 backdrop-blur-xl dark:border-white/[0.06] dark:bg-ink-950/80">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:h-16 sm:px-6">
        <Link href="/" aria-label="智课 PPT 首页" className="shrink-0">
          <Logo />
        </Link>
        <div className="flex items-center gap-1 sm:gap-2">
          <a href="#history" className="btn-ghost btn-sm">
            历史课程
          </a>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
