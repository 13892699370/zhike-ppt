"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

const FOCUSABLE =
  'a[href],button:not([disabled]),textarea:not([disabled]),input:not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])';

export default function Modal({
  onClose,
  canClose = true,
  wide = false,
  children
}: {
  onClose: () => void;
  canClose?: boolean;
  wide?: boolean;
  children: React.ReactNode;
}) {
  const [closing, setClosing] = useState(false);
  const [labelId, setLabelId] = useState<string | undefined>(undefined);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);

  const close = useCallback(() => {
    if (!canClose || closing) return;
    setClosing(true);
    timer.current = setTimeout(onClose, 160);
  }, [canClose, closing, onClose]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") close();
    }
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [close]);

  // 打开时锁定背景滚动，关闭后恢复
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);

  // 焦点进入弹窗并循环，关闭后回到原触发元素
  useEffect(() => {
    const card = cardRef.current;
    if (!card) return;
    const prev = document.activeElement as HTMLElement | null;
    const list = () => Array.from(card.querySelectorAll<HTMLElement>(FOCUSABLE));
    const first = list()[0];
    if (first && !card.contains(document.activeElement)) first.focus();
    else if (!first) card.focus();

    function onTab(e: KeyboardEvent) {
      if (e.key !== "Tab" || !card) return;
      const items = list();
      if (!items.length) return;
      const idx = items.indexOf(document.activeElement as HTMLElement);
      if (e.shiftKey && idx <= 0) {
        e.preventDefault();
        items[items.length - 1].focus();
      } else if (!e.shiftKey && idx === items.length - 1) {
        e.preventDefault();
        items[0].focus();
      }
    }
    document.addEventListener("keydown", onTab);
    return () => {
      document.removeEventListener("keydown", onTab);
      prev?.focus?.();
    };
  }, []);

  // 把弹窗内的标题关联给 aria-labelledby，无需各调用处手写 id
  useEffect(() => {
    const heading = cardRef.current?.querySelector("h1,h2,h3,h4");
    if (!heading) return;
    if (!heading.id) {
      heading.id = `modal-title-${Math.random().toString(36).slice(2, 8)}`;
    }
    setLabelId(heading.id);
  }, []);

  // 挂到 body：避免祖先的 backdrop-blur/sticky 形成 containing block 导致 fixed 偏移
  if (typeof document === "undefined") return null;

  return createPortal(
    <div
      className={`modal-overlay ${closing ? "animate-fade-out" : "animate-fade-in"}`}
      onClick={close}
      role="dialog"
      aria-modal="true"
      aria-labelledby={labelId}
    >
      <div
        ref={cardRef}
        tabIndex={-1}
        className={`${wide ? "max-w-md" : "max-w-sm"} w-full rounded-3xl border border-white/70 bg-white/95 p-6 shadow-modal backdrop-blur-xl outline-none dark:border-white/10 dark:bg-ink-900/95 ${
          closing ? "animate-scale-out" : "animate-scale-in"
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        {children}
      </div>
    </div>,
    document.body
  );
}
