"use client";

import { useEffect, useState } from "react";
import { Copy, Check, FileText, Hash, ShieldCheck, X } from "lucide-react";
import type { ClauseDetail } from "@/lib/types";

interface ClauseDrawerProps {
  target: { policyId: string; clauseId: string; highlightQuote?: string } | null;
  onClose: () => void;
}

export function ClauseDrawer({ target, onClose }: ClauseDrawerProps) {
  const targetKey = target ? `${target.policyId}::${target.clauseId}` : "";
  const [result, setResult] = useState<{
    key: string;
    clause: ClauseDetail | null;
    error: string | null;
  }>({ key: "", clause: null, error: null });
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!target) return;
    let cancelled = false;
    const key = `${target.policyId}::${target.clauseId}`;

    fetch(`/api/clauses/${encodeURIComponent(target.policyId)}/${encodeURIComponent(target.clauseId)}`)
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
        if (!cancelled) setResult({ key, clause: data, error: null });
      })
      .catch((err) => {
        if (!cancelled) {
          setResult({
            key,
            clause: null,
            error: err instanceof Error ? err.message : "Failed to load clause",
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [target]);

  if (!target) return null;

  const loading = result.key !== targetKey;
  const clause = loading ? null : result.clause;
  const error = loading ? null : result.error;

  const handleCopySha = () => {
    if (!clause) return;
    navigator.clipboard.writeText(clause.sha);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const renderHighlightedText = (text: string, quote?: string) => {
    if (!quote || quote.trim().length < 6) return text;
    const idx = text.toLowerCase().indexOf(quote.toLowerCase());
    if (idx === -1) return text;
    const before = text.slice(0, idx);
    const match = text.slice(idx, idx + quote.length);
    const after = text.slice(idx + quote.length);
    return (
      <>
        {before}
        <mark className="bg-[var(--refer-bg)] text-[var(--ink)] px-1 py-0.5 border-b-2 border-[var(--accent)]">
          {match}
        </mark>
        {after}
      </>
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/35 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Source Clause Verifier"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl bg-[var(--bg-surface)] h-full border-l border-[var(--border-strong)] shadow-2xl flex flex-col animate-ledger"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-[var(--border)] bg-[var(--bg-elevated)] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <FileText className="w-4 h-4 text-[var(--accent)]" />
            <div>
              <p className="text-[11px] uppercase tracking-[0.12em] text-[var(--ink-muted)] font-semibold">
                Source Clause Verifier
              </p>
              <h3 className="font-mono-tabular text-sm font-semibold">
                {target.policyId} · Clause {target.clauseId}
              </h3>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 border border-[var(--border)] hover:bg-[var(--bg-muted)] transition-colors cursor-pointer"
            aria-label="Close clause drawer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {loading && (
            <div className="p-4 border border-[var(--border)] bg-[var(--bg-elevated)] text-sm text-[var(--ink-muted)]">
              Retrieving canonical wording from policy store…
            </div>
          )}

          {error && (
            <div className="p-4 border border-[var(--reject-border)] bg-[var(--reject-bg)] text-sm text-[var(--reject)]">
              {error}
            </div>
          )}

          {clause && (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <span className="px-2 py-0.5 text-xs font-mono-tabular uppercase border border-[var(--border-strong)] bg-[var(--bg-muted)]">
                  {clause.kind}
                </span>
                <span className="px-2 py-0.5 text-xs font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)]">
                  {clause.section}
                </span>
                <span className="px-2 py-0.5 text-xs font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)]">
                  Page {clause.page} · v{clause.version}
                </span>
              </div>

              <div>
                <h4 className="font-display text-2xl font-semibold text-[var(--ink)]">
                  {clause.clause_id} {clause.title}
                </h4>
              </div>

              <div className="p-5 border border-[var(--border-strong)] bg-[var(--bg-elevated)] leading-relaxed text-[15px] text-[var(--ink)]">
                {renderHighlightedText(clause.text, target.highlightQuote)}
              </div>

              {target.highlightQuote && (
                <div className="flex items-start gap-2.5 p-3.5 border border-[var(--approve-border)] bg-[var(--approve-bg)] text-xs text-[var(--approve)]">
                  <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-semibold">Verbatim Grounding Match</p>
                    <p className="mt-1 opacity-90">
                      Highlighted span verifies the exact text passed to the rules engine or LLM validator.
                    </p>
                  </div>
                </div>
              )}

              <div className="border-t border-[var(--border)] pt-4 space-y-2 text-xs text-[var(--ink-muted)]">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <Hash className="w-3.5 h-3.5" />
                    Chunk SHA-256
                  </span>
                  <button
                    type="button"
                    onClick={handleCopySha}
                    className="inline-flex items-center gap-1.5 font-mono-tabular px-2 py-1 border border-[var(--border)] hover:bg-[var(--bg-muted)] text-[var(--ink)] cursor-pointer"
                  >
                    {clause.sha}
                    {copied ? <Check className="w-3 h-3 text-[var(--approve)]" /> : <Copy className="w-3 h-3" />}
                  </button>
                </div>
                <div className="flex items-center justify-between">
                  <span>Source URI</span>
                  <span className="font-mono-tabular text-[var(--ink)]">{clause.source_uri}</span>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
