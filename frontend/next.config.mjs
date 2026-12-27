/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig = {
  reactStrictMode: true,
  devIndicators: false,

  // Next 16 blocks cross-origin requests for dev assets (HMR, chunks) by default. When this app is
  // opened through a proxy or a remote preview host, that block stops the client bundle from
  // loading and the page sits on "Loading…" with no working buttons. Allow the hosts we actually
  // serve through: localhost, loopback, and the sandbox preview domain.
  allowedDevOrigins: [
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "*.e2b.app",
    "*.arena.ai",
  ],

  async rewrites() {
    return [
      // the dashboard talks to the API on the same origin, so no CORS and no localhost calls
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
      { source: "/health", destination: `${backend}/health` },
      // the standalone dashboard, served live by the API at its own origin
      { source: "/standalone", destination: `${backend}/preview` },
    ];
  },
};
export default nextConfig;
