import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // small self-contained server for Docker
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
};

export default nextConfig;
