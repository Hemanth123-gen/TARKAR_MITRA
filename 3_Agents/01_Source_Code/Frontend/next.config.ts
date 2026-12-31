import type { NextConfig } from "next";

// Static security headers for every page. The Content-Security-Policy is set per request (with a fresh
// nonce) in src/proxy.ts. Caddy adds HSTS in front of this; the API sets its own stricter headers.
const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self), payment=(), usb=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
];

// Local dev/test only: forward /api/* to the local Caddy (e.g. API_PROXY_TARGET=https://localhost). Leave it unset
// for the Docker image: in production Caddy routes /api/* to the API before requests ever reach this server.
const devApiTarget = process.env.API_PROXY_TARGET || undefined;

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  productionBrowserSourceMaps: false,
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
      {
        source: "/fonts/:file*",
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
    ];
  },
  async rewrites() {
    if (!devApiTarget) return [];
    return [{ source: "/api/:path*", destination: `${devApiTarget}/api/:path*` }];
  },
};

export default nextConfig;
