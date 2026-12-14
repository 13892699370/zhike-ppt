export default function Logo({ size = 32 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg
        width={size}
        height={size}
        viewBox="0 0 32 32"
        fill="none"
        aria-hidden="true"
        className="shrink-0 drop-shadow-[0_1px_2px_rgba(79,70,229,0.25)]"
      >
        <defs>
          <linearGradient id="zk-logo-bg" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
            <stop stopColor="#4F46E5" />
            <stop offset="1" stopColor="#7C3AED" />
          </linearGradient>
          <mask id="zk-logo-cut">
            <rect width="32" height="32" fill="#fff" />
            <path d="M13 10L20.5 14L13 18Z" fill="#000" />
            <path d="M24 5.8L24.96 8.04L27.2 9L24.96 9.96L24 12.2L23.04 9.96L20.8 9L23.04 8.04Z" fill="#000" />
          </mask>
        </defs>
        <rect x="3" y="5" width="26" height="18" rx="3.5" fill="url(#zk-logo-bg)" mask="url(#zk-logo-cut)" />
        <rect x="15" y="23" width="2" height="3.5" fill="url(#zk-logo-bg)" />
        <rect x="11" y="26.5" width="10" height="2" rx="1" fill="url(#zk-logo-bg)" />
      </svg>
      <span className="text-[17px] font-semibold tracking-tight text-ink-900 dark:text-white">
        智课 <span className="text-brand-600 dark:text-brand-400">PPT</span>
      </span>
    </span>
  );
}