// 用真实 frontend/components/SlideView.tsx 做 SSR，提取每页真实存在的 data-lecture-ref。
// 只读取 SlideView.tsx，不修改它；转译产物写到临时目录。
//
// 用法：node render_slideview.cjs <cases.json> <out.json> <SlideView.tsx> <workdir>
const fs = require("fs");
const path = require("path");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const { transform } = require("sucrase");

const [, , casesPath, outPath, srcPath, workdir] = process.argv;
if (!casesPath || !outPath || !srcPath || !workdir) {
  console.error("usage: node render_slideview.cjs <cases.json> <out.json> <SlideView.tsx> <workdir>");
  process.exit(2);
}

const src = fs.readFileSync(srcPath, "utf8");
// SlideInner / Cover / SlideBody 在原文件里没有导出，这里只追加导出语句，
// 不改动任何渲染逻辑。
const augmented = src + "\nexport { SlideInner, Cover, SlideBody };\n";
const { code } = transform(augmented, {
  transforms: ["typescript", "jsx", "imports"],
  jsxRuntime: "automatic",
  production: true,
});
const outFile = path.join(workdir, "SlideView.cjs");
fs.writeFileSync(outFile, code, "utf8");

const { SlideInner } = require(outFile);
const cases = JSON.parse(fs.readFileSync(casesPath, "utf8"));

const out = {};
for (const c of cases) {
  const html = renderToStaticMarkup(
    React.createElement(SlideInner, {
      slide: c.slide,
      index: c.index,
      total: c.total,
      deckTitle: c.deckTitle,
      audience: c.audience,
    })
  );
  const all = [...html.matchAll(/data-lecture-ref="([^"]*)"/g)].map((m) => m[1]);
  const seen = new Set();
  const unique = [];
  for (const r of all) {
    if (!seen.has(r)) {
      seen.add(r);
      unique.push(r);
    }
  }
  out[c.name] = { all, unique, duplicates: all.length - unique.length };
}

fs.writeFileSync(outPath, JSON.stringify(out, null, 2), "utf8");
console.log(JSON.stringify({ rendered: Object.keys(out).length }));
