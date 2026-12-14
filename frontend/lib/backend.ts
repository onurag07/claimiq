import { NextResponse } from "next/server";

const DEFAULT_API_URL = "http://127.0.0.1:8000";

export function getBackendConfig() {
  const baseUrl = (process.env.CLAIMIQ_API_URL || DEFAULT_API_URL).replace(/\/+$/, "");
  const apiKey = process.env.CLAIMIQ_API_KEY ?? "";
  return { baseUrl, apiKey };
}

export async function proxyBackend(path: string, init?: RequestInit): Promise<NextResponse> {
  const { baseUrl, apiKey } = getBackendConfig();
  const headers = new Headers(init?.headers);
  if (apiKey) {
    headers.set("x-api-key", apiKey);
  }
  if (init?.body && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }

  try {
    const res = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });

    const text = await res.text();
    const contentType = res.headers.get("content-type") || "application/json";

    if (!res.ok) {
      let detail = text;
      try {
        const parsed = JSON.parse(text);
        detail = parsed.detail || parsed.message || text;
      } catch {
        // Keep raw text when upstream response is not JSON
      }
      return NextResponse.json(
        { error: detail || `Backend responded with ${res.status}` },
        { status: res.status }
      );
    }

    return new NextResponse(text, {
      status: res.status,
      headers: { "content-type": contentType },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Failed to reach ClaimIQ backend";
    return NextResponse.json(
      {
        error: `Cannot connect to ClaimIQ API at ${baseUrl}. Start the FastAPI server or check CLAIMIQ_API_URL. (${message})`,
      },
      { status: 502 }
    );
  }
}
