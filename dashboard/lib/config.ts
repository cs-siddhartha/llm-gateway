const gatewayUrl = process.env.NEXT_PUBLIC_GATEWAY_API_URL?.trim().replace(
  /\/+$/,
  "",
);

/** Require a configured API URL before sending dashboard credentials. */
export function gatewayApiUrl(): string {
  if (!gatewayUrl) {
    throw new Error(
      "Set NEXT_PUBLIC_GATEWAY_API_URL before building the dashboard.",
    );
  }
  return gatewayUrl;
}
