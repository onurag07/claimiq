"use client";

import { useEffect, useState } from "react";
import { Activity, BookOpen, RefreshCw, Scale } from "lucide-react";
import { ClaimAdjudicator } from "./ClaimAdjudicator";
import { ClauseDrawer } from "./ClauseDrawer";
import { PolicyQA } from "./PolicyQA";
import type { HealthResponse, PolicySummary } from "@/lib/types";

export function ClaimIQWorkbench() {
  const [tab, setTab] = useState<"adjudicate" | "ask">("adjudicate");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [policies, setPolicies] = useState<PolicySummary[]>([]);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [clauseTarget, setClauseTarget] = useState<{
    policyId: string;
    clauseId: string;
    highlightQuote?: string;
  } | null>(null);

  const loadMetadata = async () => {
    const [hRes, pRes] = await Promise.all([fetch("/api/health"), fetch("/api/policies")]);
    const hData = await hRes.json();
    if (!hRes.ok) throw new Error(hData.error || `Health check failed (${hRes.status})`);
    if (typeof hData?.clauses !== "number" || typeof hData?.llm !== "string") {
      throw new Error("Connected endpoint is not a ClaimIQ API server (check CLAIMIQ_API_URL / port).");
    }
    const pData = pRes.ok ? await pRes.json() : [];
    return { health: hData as HealthResponse, policies: Array.isArray(pData) ? (pData as PolicySummary[]) : [] };
  };

  const fetchBackendMetadata = async () => {
    setLoadingStatus(true);
    setHealthError(null);
    try {
      const data = await loadMetadata();
      setHealth(data.health);
      setPolicies(data.policies);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Backend unavailable");
    } finally {
      setLoadingStatus(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    loadMetadata()
      .then((data) => {
        if (cancelled) return;
        setHealth(data.health);
        setPolicies(data.policies);
        setHealthError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setHealth(null);
        setHealthError(err instanceof Error ? err.message : "Backend unavailable");
      })
      .finally(() => {
        if (!cancelled) setLoadingStatus(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      {/* Masthead */}
      <header className="border-b border-[var(--border-strong)] bg-[var(--bg-surface)]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 flex flex-col md:flex-row md:items-end md:justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2.5 text-[11px] uppercase tracking-[0.16em] font-semibold text-[var(--accent)]">
              <span>Underwriting & Claims Ledger</span>
              <span>·</span>
              <span>Rules Engine + Grounded RAG</span>
            </div>
            <h1 className="font-display text-4xl font-semibold tracking-tight text-[var(--ink)]">
              ClaimIQ Workbench
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {/* Live Telemetry Pill */}
            <div className="flex items-center gap-2.5 px-3 py-2 border border-[var(--border)] bg-[var(--bg-elevated)] text-xs">
              <Activity
                className={`w-3.5 h-3.5 ${
                  health ? "text-[var(--approve)]" : "text-[var(--reject)]"
                }`}
              />
              {loadingStatus ? (
                <span className="text-[var(--ink-muted)]">Checking API…</span>
              ) : health ? (
                <div className="flex flex-wrap items-center gap-2 font-mono-tabular">
                  <span className="font-semibold text-[var(--approve)]">ONLINE</span>
                  <span className="text-[var(--border-strong)]">|</span>
                  <span>{health.llm}</span>
                  <span className="text-[var(--border-strong)]">|</span>
                  <span className="text-[var(--ink-muted)]">{health.clauses} clauses</span>
                </div>
              ) : (
                <span className="text-[var(--reject)] font-medium">API Offline</span>
              )}
              <button
                type="button"
                onClick={fetchBackendMetadata}
                title="Refresh backend status"
                className="p-1 hover:bg-[var(--bg-muted)] transition-colors cursor-pointer"
              >
                <RefreshCw className="w-3 h-3 text-[var(--ink-muted)]" />
              </button>
            </div>

            {/* Mode Switcher */}
            <div className="inline-flex border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-0.5">
              <button
                type="button"
                onClick={() => setTab("adjudicate")}
                className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                  tab === "adjudicate"
                    ? "bg-[var(--ink)] text-white"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                }`}
              >
                <Scale className="w-3.5 h-3.5" />
                Adjudicate Claim
              </button>
              <button
                type="button"
                onClick={() => setTab("ask")}
                className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                  tab === "ask"
                    ? "bg-[var(--ink)] text-white"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                }`}
              >
                <BookOpen className="w-3.5 h-3.5" />
                Policy Q&A
              </button>
            </div>
          </div>
        </div>

        {healthError && (
          <div className="border-t border-[var(--reject-border)] bg-[var(--reject-bg)]">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2.5 text-xs text-[var(--reject)] flex flex-wrap items-center justify-between gap-2">
              <span>{healthError}</span>
              <span className="font-mono-tabular">
                Local dev: run <code className="font-semibold">cd backend && uvicorn app.api:app --reload</code>
              </span>
            </div>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {tab === "adjudicate" ? (
          <ClaimAdjudicator
            policies={policies}
            onInspectClause={(policyId, clauseId, highlightQuote) =>
              setClauseTarget({ policyId, clauseId, highlightQuote })
            }
          />
        ) : (
          <PolicyQA
            policies={policies}
            onInspectClause={(policyId, clauseId, highlightQuote) =>
              setClauseTarget({ policyId, clauseId, highlightQuote })
            }
          />
        )}
      </main>

      <footer className="border-t border-[var(--border)] bg-[var(--bg-surface)] py-3">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--ink-muted)]">
          <span>
            Loaded Policies:{" "}
            <span className="font-mono-tabular text-[var(--ink)]">
              {policies.length > 0
                ? policies.map((p) => `${p.policy_id} (${p.clauses})`).join(", ")
                : "RHP-2026, SHP-2026"}
            </span>
          </span>
          <span>
            Deterministic rules compute payouts; LLM output is gated by 5 verbatim grounding checks.
          </span>
        </div>
      </footer>

      <ClauseDrawer target={clauseTarget} onClose={() => setClauseTarget(null)} />
    </div>
  );
}
