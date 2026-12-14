const PATHS = {
  sparkles: (
    <>
      <path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9L12 3z" />
      <path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z" />
    </>
  ),
  "arrow-left": <path d="M19 12H5m6-7l-7 7 7 7" />,
  "arrow-right": <path d="M5 12h14m-6-7l7 7-7 7" />,
  "chevron-left": <path d="M15 18l-6-6 6-6" />,
  "chevron-right": <path d="M9 18l6-6-6-6" />,
  "chevron-down": <path d="M6 9l6 6 6-6" />,
  download: <path d="M12 3v12m0 0l-4.5-4.5M12 15l4.5-4.5M4 19h16" />,
  refresh: <path d="M20 11a8 8 0 10.6 4M20 5v6h-6" />,
  more: (
    <>
      <circle cx="12" cy="5" r="1.4" fill="currentColor" stroke="none" />
      <circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" />
      <circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none" />
    </>
  ),
  play: <path d="M7 4.5l12 7.5-12 7.5v-15z" />,
  pause: <path d="M8 5v14M16 5v14" />,
  stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
  replay: <path d="M3 12a9 9 0 109-9 9.7 9.7 0 00-6.7 2.8L3 8m0-5v5h5" />,
  x: <path d="M6 6l12 12M18 6L6 18" />,
  check: <path d="M4.5 12.5l5 5 10-11" />,
  trash: <path d="M4 7h16M9 7V4h6v3m-8 0l1 13h8l1-13M10 11v6M14 11v6" />,
  pencil: <path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 013 3L8 19l-4 1z" />,
  open: <path d="M14 4h6v6m0-6L10 14M18 13v6a1 1 0 01-1 1H5a1 1 0 01-1-1V7a1 1 0 011-1h6" />,
  book: <path d="M4 5a2 2 0 012-2h14v18H6a2 2 0 01-2-2V5zm0 14a2 2 0 012-2h14M8 7h8" />,
  mic: <path d="M12 3a3 3 0 013 3v6a3 3 0 01-6 0V6a3 3 0 013-3zM5 11a7 7 0 0014 0M12 18v3" />,
  "mic-off": <path d="M15 9V6a3 3 0 00-5.7-1.3M9 9v3a3 3 0 004.6 2.5M5 11a7 7 0 0011.4 5.4M19 11a7 7 0 01-.6 2.8M12 18v3M3 3l18 18" />,
  gauge: <path d="M12 15l4-5M4 19a10 10 0 1116 0z" />,
  user: <path d="M12 12a4 4 0 100-8 4 4 0 000 8zm-8 8a8 8 0 0116 0" />,
  cap: <path d="M2 9l10-5 10 5-10 5L2 9zm4 2.5V16c0 1.5 2.7 3 6 3s6-1.5 6-3v-4.5M22 9v5" />,
  alert: <path d="M12 8v5m0 3.5v.5M10.3 3.9L2.6 17a2 2 0 001.7 3h15.4a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z" />,
  clock: <path d="M12 21a9 9 0 100-18 9 9 0 000 18zm0-14v5l3.5 2" />,
  layers: <path d="M12 3l9 5-9 5-9-5 9-5zm-9 9l9 5 9-5m-18 4l9 5 9-5" />,
  monitor: <path d="M3 5h18v11H3V5zm5 15h8m-4-4v4" />,
  code: <path d="M8 7l-5 5 5 5m8-10l5 5-5 5m-2-13l-4 16" />,
  layout: <path d="M3 5h18v14H3V5zm0 5h18M9 10v9" />,
  bulb: <path d="M9 18h6m-5 3h4M12 3a6 6 0 014 10.5c-.8.7-1 1.5-1 2.5h-6c0-1-.2-1.8-1-2.5A6 6 0 0112 3z" />,
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4l1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </>
  ),
  moon: <path d="M12 3a6 6 0 009 9 9 9 0 11-9-9z" />,
  quote: <path d="M9 7H5a2 2 0 00-2 2v3a2 2 0 002 2h2v3H4m15-10h-4a2 2 0 00-2 2v3a2 2 0 002 2h2v3h-3" />,
  expand: <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />,
  compress: <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />
};

export type IconName = keyof typeof PATHS;

export default function Icon({
  name,
  size = 16,
  className = "",
  strokeWidth = 1.7
}: {
  name: IconName;
  size?: number;
  className?: string;
  strokeWidth?: number;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`shrink-0 ${className}`}
      aria-hidden="true"
    >
      {PATHS[name]}
    </svg>
  );
}