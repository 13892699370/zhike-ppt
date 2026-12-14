/** @type {import('next').NextConfig} */
const isExport = process.env.BUILD_TARGET === "export";

const nextConfig = {
  reactStrictMode: true,
  ...(isExport
    ? {
        output: "export",
        distDir: "out",
        images: { unoptimized: true }
      }
    : {})
};

export default nextConfig;