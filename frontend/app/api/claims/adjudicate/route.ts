import { NextRequest } from "next/server";
import { proxyBackend } from "@/lib/backend";

export async function POST(req: NextRequest) {
  const body = await req.text();
  return proxyBackend("/claims/adjudicate", {
    method: "POST",
    body,
  });
}
