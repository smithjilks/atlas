import type { NextConfig } from "next"

/** Core accepts documents up to 50 MB; leave room for the multipart overhead. */
const UPLOAD_LIMIT = "51mb"

const nextConfig: NextConfig = {
  experimental: {
    // Uploads go through a server action, which passes through the proxy first.
    serverActions: { bodySizeLimit: UPLOAD_LIMIT },
    proxyClientMaxBodySize: UPLOAD_LIMIT,
  },
}

export default nextConfig
