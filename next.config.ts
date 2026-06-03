import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  reactCompiler: true,
  // Docker 컨테이너 빌드용 — .next/standalone/ 산출물 생성. Dockerfile 이 거기서 복사.
  output: 'standalone',
};

export default nextConfig;
