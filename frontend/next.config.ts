import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // 엑셀 업로드(화면 제한 10MB)를 Server Action으로 전달합니다.
    serverActions: { bodySizeLimit: "11mb" },
  },
  async redirects() {
    // 첫 화면(대시보드) 디자인을 구현하기 전까지 행사 관리로 보냅니다.
    return [{ source: "/", destination: "/events", permanent: false }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
