import { NextRequest } from "next/server";
import { proxyBackend } from "@/lib/backend";

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ policyId: string; clauseId: string }> }
) {
  const { policyId, clauseId } = await context.params;
  const safePolicy = encodeURIComponent(policyId);
  const safeClause = encodeURIComponent(clauseId);
  return proxyBackend(`/clauses/${safePolicy}/${safeClause}`, { method: "GET" });
}
