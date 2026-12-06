import type { NextConfig } from "next";

// The dashboard calls its own address (/api/...) and Next.js forwards those requests to the
// FastAPI backend. Same-origin requests are never blocked by browser privacy features or
// extensions, and no CORS setup is needed.
const BACKEND_URL = process.env.DEVFLOW_BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/:path*` }];
  },
  experimental: {
    proxyTimeout: 600_000, // 10 min: CI analysis and AI reviews can be slow
  },
  cacheComponents: true,
  partialPrefetching: true,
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
