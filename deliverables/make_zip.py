import os
import zipfile

ROOT = r"F:\tz"
OUT = os.path.join(ROOT, "deliverables", "智课PPT-智能体应用.zip")

RUN_GUIDE = """# 智课 PPT · 运行说明

在线访问（已部署）：https://zhike-ppt-gtsvu5458fb.qoder.zone

## 本地运行（前后端分离）

1. 配置 AI 密钥（仅后端，绝不进前端）：
   cd backend
   copy .env.example .env   （Linux/macOS 用 cp）
   编辑 .env 填写 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL（OpenAI 兼容接口均可）。
2. 启动后端（Python 3.10+，端口 8000）：
   cd backend
   python -m venv .venv && .venv\\Scripts\\activate
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   健康检查 http://localhost:8000/api/health 的 ai_configured 应为 true。
3. 启动前端（Node 18+，端口 3000）：
   cd frontend
   npm install
   npm run dev
   打开 http://localhost:3000。
   后端不在本机 8000 时，在 frontend/.env.local 设 NEXT_PUBLIC_API_URL。

## 云端部署（Qoder Sites）

- 云端实现位于 frontend/functions/（Edge Function + 云数据库 + 云 Storage）。
- 静态导出构建：
  MSYS2_ENV_CONV_EXCL='*' BUILD_TARGET=export NEXT_PUBLIC_API_URL=/functions/v1/app npx next build
- 密钥通过站点 Secrets 注入 LLM_API_KEY，不写入代码。
- 发布后在线地址即上方链接。

## 访问模型

无账户体系，全员游客；课程数据全局共享同步（不隔离）。

## 更多

完整功能 / 架构 / API 说明见 README.md 与《智课PPT-说明文档.pdf》。
"""

INCLUDE_FRONT = [
    "app", "components", "functions", "lib",
    "package.json", "package-lock.json", "next.config.mjs",
    "postcss.config.js", "tailwind.config.js", "tsconfig.json",
    "next-env.d.ts", ".智课 PPT.qoder.site",
]
INCLUDE_BACK = ["app", "requirements.txt", "tests", ".env.example"]

SKIP_DIRS = {"node_modules", ".next", "out", "__pycache__", ".venv", "data", ".git"}
SKIP_FILES = {".env", "uvicorn.log", "tsconfig.tsbuildinfo"}


def add_tree(zf, base, rel_prefix, names):
    for name in names:
        src = os.path.join(base, name)
        if os.path.isfile(src):
            if name in SKIP_FILES:
                continue
            zf.write(src, os.path.join(rel_prefix, name))
        elif os.path.isdir(src):
            for dirpath, dirnames, filenames in os.walk(src):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for f in filenames:
                    if f in SKIP_FILES or f.endswith(".pyc"):
                        continue
                    full = os.path.join(dirpath, f)
                    arc = os.path.join(rel_prefix, os.path.relpath(full, base))
                    zf.write(full, arc)


with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
    zf.write(os.path.join(ROOT, "README.md"), "README.md")
    zf.writestr("运行说明.md", RUN_GUIDE)
    add_tree(zf, os.path.join(ROOT, "frontend"), "frontend", INCLUDE_FRONT)
    add_tree(zf, os.path.join(ROOT, "backend"), "backend", INCLUDE_BACK)
    zf.write(os.path.join(ROOT, "dev", "schema.sql"), "dev/schema.sql")

names = zipfile.ZipFile(OUT).namelist()
bad = [n for n in names if ".env" in n and not n.endswith(".env.example")]
print("entries:", len(names))
print("secret-leak:", bad)
print("size_MB:", round(os.path.getsize(OUT) / 1e6, 2))