// When BACKEND_URL is set (production), the Next.js server forwards /api/* to
// the FastAPI backend. The browser then only ever talks to the frontend's own
// domain, so the refresh-token cookie is first-party and works in every
// browser, including Safari, which blocks cross-site cookies.
// Locally BACKEND_URL is unset and the app calls NEXT_PUBLIC_API_URL directly.
const backendUrl = process.env.BACKEND_URL?.replace(/\/+$/, '');

/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    if (!backendUrl) return [];
    return [{ source: '/api/:path*', destination: `${backendUrl}/:path*` }];
  },
};

export default nextConfig;
