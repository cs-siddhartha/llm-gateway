import { gatewayApiUrl } from "@/lib/config";

export const providers = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  gemini: "Gemini",
};

export type ProviderId = keyof typeof providers;

export type Provider = {
  id: ProviderId;
  alias: string;
  model: string;
  endpoint: string;
  timeout: number;
  key_name: string;
  key_source: "saved" | "environment" | null;
};

/** Send the dashboard token to the configured gateway and surface API errors. */
export async function gatewayRequest(
  path: string,
  token: string,
  options?: RequestInit,
): Promise<Response> {
  const response = await fetch(`${gatewayApiUrl()}${path}`, {
    ...options,
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.error?.message ?? body?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : `Request failed (HTTP ${response.status}).`,
    );
  }
  return response;
}

/** Load credential status for the provider settings page. */
export async function listProviders(token: string): Promise<Provider[]> {
  const response = await gatewayRequest("/api/providers", token);
  return response.json();
}
