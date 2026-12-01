/** The gateway is the only way in; it checks the token and routes to core. */
export const GATEWAY_URL =
  process.env.ATLAS_GATEWAY_URL ?? "http://localhost:8080"
