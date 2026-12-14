"use client";

import { useEffect, useState } from "react";
import Icon from "./ui/Icon";

export default function ThemeToggle({ className = "h-9 w-9" }: { className?: string }) {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    setDark(document.documentElement.classList.contains("dark"));
  }, []);

  function toggle() {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    document.documentElement.style.colorScheme = next ? "dark" : "light";
    try {
      localStorage.setItem("zhike-theme", next ? "dark" : "light");
    } catch {
      /* ignore */
    }
    setDark(next);
  }

  return (
    <button
      onClick={toggle}
      aria-label={dark ? "切换到浅色模式" : "切换到暗黑模式"}
      title={dark ? "切换到浅色模式" : "切换到暗黑模式"}
      className={`icon-btn border border-ink-200/70 bg-white/70 text-ink-500 backdrop-blur transition-colors hover:border-brand-300/70 hover:text-brand-600 dark:border-white/10 dark:bg-white/[0.06] dark:text-ink-300 dark:hover:border-brand-400/40 dark:hover:text-brand-300 ${className}`}
    >
      <Icon name={dark ? "sun" : "moon"} size={16} />
    </button>
  );
}
