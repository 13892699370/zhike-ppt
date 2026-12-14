"use client";

import { memo, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CoverTheme, Slide } from "@/lib/types";

const BASE_W = 1280;
const BASE_H = 720;

const COVER_THEMES: Record<
  CoverTheme,
  { bg: string; accent: string; soft: string; text: string }
> = {
  code: { bg: "#0B1220", accent: "#22D3EE", soft: "#16233A", text: "#9FB3C8" },
  math: { bg: "#0C1A24", accent: "#38BDF8", soft: "#122836", text: "#9FB8C8" },
  physics: { bg: "#12102A", accent: "#FBBF24", soft: "#1D1A3A", text: "#B0ACC8" },
  history: { bg: "#1C1917", accent: "#D6B98C", soft: "#2A2522", text: "#B8AEA2" },
  general: { bg: "#0F172A", accent: "#818CF8", soft: "#1A243C", text: "#A5B0C8" }
};

function inferTheme(deckTitle: string, slide: Slide): CoverTheme {
  if (slide.theme) return slide.theme;
  const t = (deckTitle + " " + (slide.category || "")).toLowerCase();
  if (/python|code|编程|代码|程序|java|c\+\+/.test(t)) return "code";
  if (/数学|函数|方程|几何|代数|概率/.test(t)) return "math";
  if (/物理|化学|力学|电路|科学|能量/.test(t)) return "physics";
  if (/历史|朝代|文明|战争|古代/.test(t)) return "history";
  return "general";
}

function CoverMotif({ theme, accent, soft }: { theme: CoverTheme; accent: string; soft: string }) {
  const dim = theme === "history" ? "#3A332E" : theme === "math" ? "#1B3342" : theme === "physics" ? "#2A2547" : "#2A3654";
  return (
    <svg
      data-slide-anim
      className="pointer-events-none absolute right-0 top-[60px]"
      width={460}
      height={620}
      viewBox="0 0 460 620"
      fill="none"
    >
      {theme === "code" && (
        <>
          <rect x={0} y={70} width={400} height={330} rx={10} fill={soft} />
          <rect x={0} y={70} width={400} height={38} rx={10} fill="#1E293B" />
          <rect x={0} y={90} width={400} height={18} fill="#1E293B" />
          <circle cx={22} cy={89} r={6} fill="#FB7185" />
          <circle cx={45} cy={89} r={6} fill="#FBBF24" />
          <circle cx={68} cy={89} r={6} fill="#34D399" />
          <text x={28} y={140} fill="#E2E8F0" fontSize={17} fontFamily="Consolas, monospace">
            <tspan x={28} dy={0}>print(&quot;Hello, class!&quot;)</tspan>
            <tspan x={28} dy={30}>name = &quot;同学&quot;</tspan>
            <tspan x={28} dy={30}>print(&quot;你好,&quot;, name)</tspan>
            <tspan x={28} dy={42} fill="#64748B"># 输出：</tspan>
            <tspan x={28} dy={28} fill="#64748B"># Hello, class!</tspan>
            <tspan x={28} dy={28} fill="#64748B"># 你好, 同学</tspan>
          </text>
          <text x={10} y={520} fill="#1E3A52" fontSize={80} fontFamily="Consolas, monospace" fontWeight={700}>
            {"{ }"}
          </text>
          <rect x={0} y={430} width={250} height={6} rx={3} fill={accent} />
        </>
      )}
      {theme === "math" && (
        <>
          <circle cx={210} cy={230} r={160} stroke={accent} strokeWidth={2} />
          <path d="M210 120 L330 330 L90 330 Z" stroke="#34D399" strokeWidth={2} />
          {[0, 1, 2, 3].map((i) => (
            <rect key={`v${i}`} x={20 + i * 105} y={440} width={2} height={125} fill={dim} />
          ))}
          {[0, 1, 2].map((i) => (
            <rect key={`h${i}`} x={20} y={440 + i * 62} width={317} height={2} fill={dim} />
          ))}
          <text x={25} y={510} fill={accent} fontSize={34} fontFamily="Consolas, monospace">
            ∑  π  √  ∞
          </text>
        </>
      )}
      {theme === "physics" && (
        <>
          {[0, 60, 120].map((r) => (
            <ellipse
              key={r}
              cx={200}
              cy={250}
              rx={180}
              ry={70}
              stroke={accent}
              strokeWidth={1.6}
              transform={`rotate(${r} 200 250)`}
            />
          ))}
          <circle cx={200} cy={250} r={15} fill={accent} />
          <circle cx={352} cy={202} r={7} fill="#E2E8F0" />
          <circle cx={38} cy={288} r={7} fill="#E2E8F0" />
          <circle cx={238} cy={355} r={7} fill="#E2E8F0" />
          <text x={25} y={500} fill="#6B6494" fontSize={36} fontFamily="Consolas, monospace">
            E = mc²
          </text>
        </>
      )}
      {theme === "history" && (
        <>
          <rect x={196} y={65} width={4} height={470} fill={accent} />
          {[0, 1, 2, 3].map((i) => (
            <g key={i}>
              <circle cx={198} cy={95 + i * 120} r={12} fill={accent} />
              <rect x={235} y={72 + i * 120} width={168} height={60} rx={10} fill={soft} />
              <rect x={10} y={94 + i * 120} width={144} height={2} fill={dim} />
            </g>
          ))}
          <text x={10} y={560} fill="#6B6055" fontSize={30} fontWeight={700}>
            以史为鉴
          </text>
        </>
      )}
      {theme === "general" && (
        <>
          <circle cx={200} cy={250} r={170} stroke={dim} strokeWidth={1.6} />
          <circle cx={200} cy={250} r={128} stroke={dim} strokeWidth={1.6} />
          <circle cx={200} cy={250} r={86} stroke={accent} strokeWidth={1.6} />
          <circle cx={200} cy={250} r={14} fill={accent} />
          <rect x={20} y={470} width={360} height={6} rx={3} fill={dim} />
        </>
      )}
    </svg>
  );
}

function Cover({
  slide,
  deckTitle,
  audience
}: {
  slide: Slide;
  deckTitle: string;
  audience: string;
}) {
  const theme = inferTheme(deckTitle, slide);
  const pal = COVER_THEMES[theme];
  const chips = [slide.category, slide.level].filter(Boolean) as string[];
  const tagline = slide.tagline || slide.subtitle || "";
  return (
    <div
      className="relative h-full w-full overflow-hidden"
      style={{ backgroundColor: pal.bg }}
    >
      <div className="absolute bottom-0 left-0 h-[15px] w-full" style={{ backgroundColor: pal.accent }} />
      <CoverMotif theme={theme} accent={pal.accent} soft={pal.soft} />
      <div className="absolute left-[82px] top-[58px] text-[17px] font-semibold tracking-widest" style={{ color: pal.text }}>
        智课 PPT · AI 教学课件
      </div>
      <div data-slide-anim className="absolute left-[82px] top-[130px] flex gap-3">
        {chips.map((c) => (
          <span
            key={c}
            className="rounded-full border px-4 py-1.5 text-[17px]"
            style={{ borderColor: pal.accent, color: pal.accent, backgroundColor: pal.soft }}
          >
            {c}
          </span>
        ))}
      </div>
      {slide.en_title ? (
        <div
          className="absolute left-[84px] top-[205px] font-mono text-[17px] font-bold uppercase tracking-[0.18em]"
          style={{ color: pal.accent }}
        >
          {slide.en_title}
        </div>
      ) : null}
      <h1
        data-lecture-ref="title"
        className="absolute left-[82px] top-[248px] max-w-[710px] text-[52px] font-bold leading-[1.18] text-white"
      >
        {slide.title || deckTitle}
      </h1>
      {tagline ? (
        <p
          data-lecture-ref={slide.tagline ? "tagline" : "subtitle"}
          className="absolute left-[82px] top-[462px] max-w-[690px] text-[21px] leading-relaxed"
          style={{ color: pal.text }}
        >
          {tagline}
        </p>
      ) : null}
      <div className="absolute bottom-[72px] left-[84px] h-[5px] w-[48px] rounded-full" style={{ backgroundColor: pal.accent }} />
      <div className="absolute bottom-[36px] left-[82px] text-[17px]" style={{ color: pal.text }}>
        教学对象 · {audience}
      </div>
    </div>
  );
}

function CodeBox({ code, small }: { code: NonNullable<Slide["code"]>; small?: boolean }) {
  return (
    <div
      data-lecture-ref="code"
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl bg-slate-900 shadow-lg"
    >
      <div className="flex items-center gap-2 border-b border-slate-700/60 px-5 py-2.5">
        <span className="h-3 w-3 rounded-full bg-rose-400" />
        <span className="h-3 w-3 rounded-full bg-amber-400" />
        <span className="h-3 w-3 rounded-full bg-emerald-400" />
        <span className="ml-3 font-mono text-[14px] text-slate-400">
          {code.language || "code"}
        </span>
      </div>
      <pre
        className={`overflow-hidden px-6 py-3 font-mono leading-[1.6] text-slate-100 ${
          small ? "text-[16px]" : "text-[19px]"
        }`}
      >
        {code.content}
      </pre>
    </div>
  );
}

function OutputBox({ output, small }: { output: string; small?: boolean }) {
  return (
    <div
      data-lecture-ref="output"
      className="overflow-hidden rounded-xl border border-emerald-200 bg-emerald-50 px-5 py-3"
    >
      <div className="mb-1 text-[14px] font-semibold text-emerald-700">运行结果</div>
      <pre
        className={`overflow-hidden font-mono leading-relaxed text-emerald-900 ${
          small ? "text-[15px]" : "text-[18px]"
        }`}
      >
        {output}
      </pre>
    </div>
  );
}

function CodeBlock({ slide }: { slide: Slide }) {
  const code = slide.code!;
  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <CodeBox code={code} />
      {code.output ? <OutputBox output={code.output} /> : null}
    </div>
  );
}

function NoteStrip({ note, tone = "slate" }: { note: string; tone?: "slate" | "amber" }) {
  return (
    <div
      data-lecture-ref="note"
      className={`mt-auto overflow-hidden rounded-xl px-6 py-3 text-[18px] leading-snug ${
        tone === "amber"
          ? "border border-amber-200 bg-amber-50 text-amber-800"
          : "bg-slate-50 text-slate-500"
      }`}
    >
      {note}
    </div>
  );
}

function NumberChip({ i, size = "md" }: { i: number; size?: "sm" | "md" }) {
  return size === "sm" ? (
    <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-brand-100 text-[13px] font-bold text-brand-700">
      {i + 1}
    </span>
  ) : (
    <span className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-100 text-[17px] font-bold text-brand-700">
      {i + 1}
    </span>
  );
}

function pointCls(highlight?: boolean, size = "text-[21px]") {
  return `${size} leading-relaxed ${
    highlight ? "font-semibold text-brand-700" : "text-slate-700"
  }`;
}

function SlideBody({ slide }: { slide: Slide }) {
  const points = slide.points || [];
  const steps = slide.steps || [];

  switch (slide.layout) {
    case "intro":
      return (
        <div className="flex h-full min-h-0 flex-col gap-5">
          {slide.scenario ? (
            <div
              data-lecture-ref="scenario"
              className="overflow-hidden rounded-2xl border border-brand-100 border-l-4 border-l-brand-500 bg-brand-50/60 px-6 py-4"
            >
              <div className="mb-1 text-[14px] font-bold tracking-widest text-brand-600">情境导入</div>
              <p className="text-[20px] leading-relaxed text-slate-700">{slide.scenario}</p>
            </div>
          ) : null}
          <ul className="flex min-h-0 flex-1 flex-col justify-center gap-4">
            {points.slice(0, 3).map((p, i) => (
              <li key={i} data-lecture-ref={`point-${i}`} className="flex items-start gap-3">
                <span className="mt-2.5 h-2.5 w-2.5 shrink-0 rounded-full bg-brand-500" />
                <span className={pointCls(p.highlight, "text-[20px]")}>{p.text}</span>
              </li>
            ))}
          </ul>
          {slide.note ? <NoteStrip note={slide.note} /> : null}
        </div>
      );

    case "objectives":
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          {points.slice(0, 4).map((p, i) => (
            <div
              key={i}
              data-lecture-ref={`point-${i}`}
              className="flex min-h-0 flex-1 items-center gap-4 rounded-2xl border border-slate-100 bg-slate-50 px-6 py-3"
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-emerald-200 bg-emerald-50 text-[17px] font-bold text-emerald-700">
                ✓
              </span>
              <span className={pointCls(p.highlight, "text-[21px]")}>{p.text}</span>
            </div>
          ))}
          {slide.note ? <NoteStrip note={slide.note} /> : null}
        </div>
      );

    case "concept":
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          {slide.explanation ? (
            <p
              data-lecture-ref="explanation"
              className="overflow-hidden text-[20px] leading-relaxed text-slate-700"
            >
              {slide.explanation}
            </p>
          ) : null}
          <div className="grid min-h-0 flex-1 grid-cols-2 gap-6">
            {slide.example ? (
              <div
                data-lecture-ref="example"
                className="overflow-hidden rounded-2xl border border-brand-100 bg-brand-50/60 px-6 py-4"
              >
                <div className="mb-1 text-[14px] font-bold tracking-widest text-brand-600">具体例子</div>
                <p className="text-[18px] leading-relaxed text-slate-700">{slide.example}</p>
              </div>
            ) : null}
            <ul className={`flex min-h-0 flex-col justify-center gap-3 ${slide.example ? "" : "col-span-2"}`}>
              {points.slice(0, 4).map((p, i) => (
                <li key={i} data-lecture-ref={`point-${i}`} className="flex items-start gap-3">
                  <NumberChip i={i} size="sm" />
                  <span className={pointCls(p.highlight, "text-[18px]")}>{p.text}</span>
                </li>
              ))}
            </ul>
          </div>
          {slide.note ? <NoteStrip note={slide.note} tone="amber" /> : null}
        </div>
      );

    case "code": {
      const items = steps.length ? steps : points;
      return (
        <div className="grid h-full min-h-0 grid-cols-[2fr_3fr] gap-8">
          <div className="flex min-h-0 flex-col gap-4">
            {slide.explanation ? (
              <p
                data-lecture-ref="explanation"
                className="overflow-hidden text-[18px] leading-relaxed text-slate-600"
              >
                {slide.explanation}
              </p>
            ) : null}
            <ul className="flex min-h-0 flex-1 flex-col justify-start gap-2.5">
              {items.slice(0, 6).map((p, i) => (
                <li
                  key={i}
                  data-lecture-ref={steps.length ? `step-${i}` : `point-${i}`}
                  className="flex items-start gap-2.5"
                >
                  <NumberChip i={i} size="sm" />
                  <span className={pointCls(p.highlight, "text-[16px]")}>{p.text}</span>
                </li>
              ))}
            </ul>
          </div>
          {slide.code ? <CodeBlock slide={slide} /> : null}
        </div>
      );
    }

    case "result":
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          {slide.code ? (
            <div className="h-[210px] shrink-0">
              <CodeBox code={slide.code} small />
            </div>
          ) : null}
          <div className="grid min-h-0 flex-1 grid-cols-[5fr_6fr] gap-6">
            {slide.code?.output ? <OutputBox output={slide.code.output} /> : null}
            <div className="flex min-h-0 flex-col gap-2.5">
              {slide.explanation ? (
                <p
                  data-lecture-ref="explanation"
                  className="text-[16px] leading-snug text-slate-500"
                >
                  {slide.explanation}
                </p>
              ) : null}
              <ul className="flex min-h-0 flex-1 flex-col justify-start gap-2.5">
                {points.slice(0, 4).map((p, i) => (
                  <li key={i} data-lecture-ref={`point-${i}`} className="flex items-start gap-2.5">
                    <NumberChip i={i} size="sm" />
                    <span className={pointCls(false, "text-[17px]")}>{p.text}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      );

    case "case":
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          {slide.scenario ? (
            <div
              data-lecture-ref="scenario"
              className="flex shrink-0 items-center gap-4 overflow-hidden rounded-xl border border-brand-100 bg-brand-50/60 px-5 py-2.5"
            >
              <span className="shrink-0 text-[14px] font-bold tracking-widest text-brand-600">案例背景</span>
              <p className="text-[17px] leading-snug text-slate-700">{slide.scenario}</p>
            </div>
          ) : slide.example && !slide.code ? (
            <div
              data-lecture-ref="example"
              className="shrink-0 overflow-hidden rounded-xl border border-slate-100 bg-slate-50 px-5 py-3"
            >
              <div className="mb-1 text-[14px] font-bold tracking-widest text-brand-600">案例材料</div>
              <p className="text-[17px] leading-snug text-slate-700">{slide.example}</p>
            </div>
          ) : null}
          <div className={`grid min-h-0 flex-1 gap-6 ${slide.code ? "grid-cols-[3fr_2fr]" : "grid-cols-1"}`}>
            {slide.code ? (
              <div className="flex min-h-0 flex-col gap-3">
                <CodeBox code={slide.code} small />
                {slide.code.output ? <OutputBox output={slide.code.output} small /> : null}
              </div>
            ) : null}
            <div className="flex min-h-0 flex-col gap-3">
              <ul className="flex min-h-0 flex-1 flex-col justify-start gap-2.5">
                {points.slice(0, 4).map((p, i) => (
                  <li key={i} data-lecture-ref={`point-${i}`} className="flex items-start gap-2.5">
                    <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-brand-500" />
                    <span className={pointCls(p.highlight, "text-[17px]")}>{p.text}</span>
                  </li>
                ))}
              </ul>
              {slide.note ? (
                <div
                  data-lecture-ref="note"
                  className="overflow-hidden rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-[16px] leading-snug text-amber-800"
                >
                  知识小结：{slide.note}
                </div>
              ) : null}
            </div>
          </div>
        </div>
      );

    case "compare": {
      const cmp = slide.compare;
      if (!cmp || !cmp.rows.length) break;
      return (
        <div className="flex h-full min-h-0 flex-col gap-3">
          <div className="grid shrink-0 grid-cols-[180px_1fr_1fr] gap-2">
            <div className="flex items-center justify-center rounded-xl bg-slate-50 py-2 text-[16px] font-bold text-slate-500">
              对比维度
            </div>
            <div className="flex items-center justify-center rounded-xl bg-brand-600 py-2 text-[18px] font-bold text-white">
              {cmp.a_name}
            </div>
            <div className="flex items-center justify-center rounded-xl bg-violet-600 py-2 text-[18px] font-bold text-white">
              {cmp.b_name}
            </div>
          </div>
          {cmp.rows.slice(0, 5).map((r, i) => (
            <div
              key={i}
              data-lecture-ref={`row-${i}`}
              className="grid min-h-0 flex-1 grid-cols-[180px_1fr_1fr] gap-2"
            >
              <div className="flex items-center justify-center rounded-xl border border-slate-100 bg-slate-50 px-2 text-center text-[16px] font-bold text-slate-800">
                {r.aspect}
              </div>
              <div className="flex items-center rounded-xl border border-slate-100 bg-white px-4 text-[16px] leading-snug text-slate-700">
                {r.a}
              </div>
              <div className="flex items-center rounded-xl border border-slate-100 bg-white px-4 text-[16px] leading-snug text-slate-700">
                {r.b}
              </div>
            </div>
          ))}
          {slide.note ? <NoteStrip note={slide.note} /> : null}
        </div>
      );
    }

    case "flow": {
      const flow = slide.flow || [];
      if (!flow.length) break;
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          {slide.explanation ? (
            <p data-lecture-ref="explanation" className="shrink-0 text-[18px] leading-snug text-slate-500">
              {slide.explanation}
            </p>
          ) : null}
          <div className="flex min-h-0 flex-1 items-stretch">
            {flow.slice(0, 5).map((st, i) => (
              <div key={i} className="flex min-w-0 flex-1 items-stretch">
                {i > 0 ? (
                  <span className="flex w-8 shrink-0 items-center justify-center text-[24px] font-bold text-brand-500">
                    →
                  </span>
                ) : null}
                <div
                  data-lecture-ref={`step-${i}`}
                  className="flex min-w-0 flex-1 flex-col items-center overflow-hidden rounded-2xl border border-slate-100 border-t-4 border-t-brand-500 bg-slate-50 px-4 py-4 text-center"
                >
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand-600 text-[19px] font-bold text-white">
                    {i + 1}
                  </span>
                  <div className="mt-3 text-[19px] font-bold leading-snug text-slate-900">{st.label}</div>
                  {st.desc ? (
                    <p className="mt-2 text-[15px] leading-snug text-slate-500">{st.desc}</p>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
          {slide.note ? <NoteStrip note={slide.note} /> : null}
        </div>
      );
    }

    case "mistakes": {
      const ms = slide.mistakes || [];
      if (!ms.length) break;
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          {ms.slice(0, 4).map((m, i) => (
            <div
              key={i}
              data-lecture-ref={`row-${i}`}
              className="grid min-h-0 flex-1 grid-cols-[1fr_auto_1fr_1.1fr] items-stretch gap-3"
            >
              <div className="overflow-hidden rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5">
                <div className="text-[13px] font-bold text-rose-700">✕ 错误写法</div>
                <pre className="mt-1 overflow-hidden font-mono text-[15px] leading-snug text-rose-700">{m.wrong}</pre>
              </div>
              <span className="flex items-center text-[20px] font-bold text-slate-400">→</span>
              <div className="overflow-hidden rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5">
                <div className="text-[13px] font-bold text-emerald-700">✓ 正确写法</div>
                <pre className="mt-1 overflow-hidden font-mono text-[15px] leading-snug text-emerald-800">{m.fix}</pre>
              </div>
              <div className="overflow-hidden px-1 py-1">
                <div className="text-[13px] font-bold text-slate-500">原因</div>
                <p className="mt-1 text-[15px] leading-snug text-slate-600">{m.why}</p>
              </div>
            </div>
          ))}
          {slide.note ? <NoteStrip note={slide.note} tone="amber" /> : null}
        </div>
      );
    }

    case "answer": {
      const sols = slide.solutions || [];
      if (!sols.length) break;
      return (
        <div className="flex h-full min-h-0 flex-col gap-4">
          <div className={`grid min-h-0 flex-1 gap-4 ${sols.length > 2 ? "grid-cols-2" : "grid-cols-1"}`}>
            {sols.slice(0, 4).map((sol, i) => (
              <div
                key={i}
                data-lecture-ref={`row-${i}`}
                className="min-h-0 overflow-hidden rounded-2xl border border-slate-100 bg-slate-50 px-5 py-3"
              >
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 shrink-0 rounded-md bg-brand-600 px-2 py-0.5 text-[14px] font-bold text-white">
                    Q{i + 1}
                  </span>
                  <span className="text-[16px] font-bold leading-snug text-slate-900">{sol.q}</span>
                </div>
                <p className="mt-1.5 text-[16px] font-semibold leading-snug text-emerald-700">答案：{sol.a}</p>
                {sol.why ? (
                  <p className="mt-1 text-[14px] leading-snug text-slate-500">解析：{sol.why}</p>
                ) : null}
              </div>
            ))}
          </div>
          {slide.note ? <NoteStrip note={slide.note} /> : null}
        </div>
      );
    }

    case "summary":
      return (
        <div className="grid grid-cols-2 gap-6">
          {points.slice(0, 6).map((p, i) => (
            <div
              key={i}
              data-lecture-ref={`point-${i}`}
              className="flex items-start gap-4 rounded-2xl border border-slate-100 bg-slate-50 px-6 py-5 shadow-sm"
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-[18px] font-bold text-white">
                {i + 1}
              </span>
              <span className={pointCls(p.highlight)}>{p.text}</span>
            </div>
          ))}
        </div>
      );

    case "exercise":
      return (
        <div className="flex h-full flex-col gap-5">
          {points.slice(0, 4).map((p, i) => (
            <div
              key={i}
              data-lecture-ref={`point-${i}`}
              className="flex items-start gap-5 rounded-2xl border border-brand-100 bg-brand-50/60 px-6 py-4"
            >
              <span className="text-[24px] font-bold text-brand-600">任务 {i + 1}</span>
              <span className="text-[22px] leading-relaxed text-slate-700">{p.text}</span>
            </div>
          ))}
          {slide.note ? (
            <div
              data-lecture-ref="note"
              className="mt-auto rounded-xl border border-amber-200 bg-amber-50 px-6 py-4 text-[20px] text-amber-800"
            >
              💡 提示：{slide.note}
            </div>
          ) : null}
        </div>
      );
  }

  return (
    <ul className="flex flex-col gap-6">
      {points.slice(0, 5).map((p, i) => (
        <li key={i} data-lecture-ref={`point-${i}`} className="flex items-start gap-4">
          <NumberChip i={i} />
          <span className={pointCls(p.highlight, "text-[24px]")}>{p.text}</span>
        </li>
      ))}
      {slide.note ? (
        <li data-lecture-ref="note" className="mt-2 rounded-xl bg-slate-50 px-6 py-4 text-[20px] text-slate-500">
          {slide.note}
        </li>
      ) : null}
    </ul>
  );
}

function SlideInner({
  slide,
  index,
  total,
  deckTitle,
  audience
}: {
  slide: Slide;
  index: number;
  total: number;
  deckTitle: string;
  audience: string;
}) {
  if (slide.layout === "cover") {
    return <Cover slide={slide} deckTitle={deckTitle} audience={audience} />;
  }

  return (
    <div className="relative flex h-full w-full flex-col bg-white px-16 pb-12 pt-10">
      <div className="mb-1 text-[15px] font-semibold tracking-widest text-brand-500">
        智课 PPT
      </div>
      {slide.title ? (
        <h2
          data-lecture-ref="title"
          className="text-[38px] font-bold leading-snug text-slate-900"
        >
          {slide.title}
        </h2>
      ) : null}
      <div data-slide-anim className="mt-3 h-1.5 w-24 rounded-full bg-gradient-to-r from-brand-500 to-violet-500" />

      <div className="mt-6 min-h-0 flex-1">
        <SlideBody slide={slide} />
      </div>

      <div className="absolute bottom-6 left-16 right-16 flex items-center justify-between text-[15px] text-slate-400">
        <span>{deckTitle}</span>
        <span>
          {index + 1} / {total}
        </span>
      </div>
    </div>
  );
}

interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/**
 * 用布局偏移而非 getBoundingClientRect 计算高亮框位置：
 * 入场动画会带 translateY，若按渲染矩形测量，高亮框会永久停在偏移后的位置。
 */
function boxOf(target: HTMLElement, root: HTMLElement, scale: number): Box | null {
  let x = 0;
  let y = 0;
  let node: HTMLElement | null = target;
  while (node && node !== root) {
    x += node.offsetLeft;
    y += node.offsetTop;
    node = node.offsetParent as HTMLElement | null;
  }
  if (node !== root) {
    const ir = root.getBoundingClientRect();
    const tr = target.getBoundingClientRect();
    return {
      x: (tr.left - ir.left) / scale - 8,
      y: (tr.top - ir.top) / scale - 8,
      w: tr.width / scale + 16,
      h: tr.height / scale + 16
    };
  }
  return { x: x - 8, y: y - 8, w: target.offsetWidth + 16, h: target.offsetHeight + 16 };
}

function SlideView({
  slide,
  index,
  total,
  deckTitle,
  audience,
  highlight,
  animate = false
}: {
  slide: Slide;
  index: number;
  total: number;
  deckTitle: string;
  audience: string;
  highlight?: string | null;
  animate?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const innerRef = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0);
  const [box, setBox] = useState<Box | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => setScale(el.clientWidth / BASE_W);
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useLayoutEffect(() => {
    if (!animate || !innerRef.current || scale <= 0) return;
    const nodes = innerRef.current.querySelectorAll<HTMLElement>(
      "[data-lecture-ref], [data-slide-anim]"
    );
    nodes.forEach((el, i) => {
      el.classList.add("slide-item-enter");
      el.style.animationDelay = `${Math.min(i * 60, 480)}ms`;
    });
  }, [animate, scale, slide, index]);

  useLayoutEffect(() => {
    if (!highlight || !innerRef.current || scale <= 0) {
      setBox(null);
      return;
    }
    const target = innerRef.current.querySelector(
      `[data-lecture-ref="${highlight}"]`
    ) as HTMLElement | null;
    if (!target) {
      setBox(null);
      return;
    }
    setBox(boxOf(target, innerRef.current, scale));
  }, [highlight, scale, slide, index]);

  return (
    <div
      ref={ref}
      className="relative w-full overflow-hidden bg-white"
      style={{ aspectRatio: "16 / 9" }}
    >
      {scale > 0 && (
        <div
          ref={innerRef}
          className="absolute left-0 top-0 origin-top-left"
          style={{
            width: BASE_W,
            height: BASE_H,
            transform: `scale(${scale})`
          }}
        >
          <div className={animate ? "slide-anim-root h-full w-full" : "h-full w-full"}>
            <SlideInner
              slide={slide}
              index={index}
              total={total}
              deckTitle={deckTitle}
              audience={audience}
            />
          </div>
          {box && (
            <div
              className="pointer-events-none absolute rounded-lg border-2 border-brand-500/80 bg-brand-500/[0.08] transition-all duration-300 ease-out"
              style={{
                left: box.x,
                top: box.y,
                width: box.w,
                height: box.h,
                boxShadow:
                  "0 0 0 4px rgba(99,102,241,0.12), 0 0 24px 2px rgba(99,102,241,0.18)"
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}

export default memo(SlideView);