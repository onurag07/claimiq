import { proxyBackend } from "@/lib/backend";

export async function GET() {
  return proxyBackend("/policies", { method: "GET" });
}
