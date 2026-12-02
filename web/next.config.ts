import type { NextConfig } from "next"

/** Core accepts documents up to 50 MB; leave room for the multipart overhead. */
const UPLOAD_LIMIT = "51mb"

const nextConfig: NextConfig = {
  // The Docker image runs .next/standalone/server.js (the server and only the files it needs);
  // its build sets NEXT_OUTPUT. `next start` elsewhere needs the default output.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  experimental: {
    // Uploads go through a server action, which passes through the proxy first.
    serverActions: { bodySizeLimit: UPLOAD_LIMIT },
    proxyClientMaxBodySize: UPLOAD_LIMIT,
  },
}

export default nextConfig
