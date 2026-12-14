"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  Loader2,
  Scale,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { CLAIM_PRESETS } from "@/lib/presets";
import type { ClaimInput, DecisionResponse, PolicySummary } from "@/lib/types";

interface ClaimAdjudicatorProps {
  policies: PolicySummary[];
  onInspectClause: (policyId: string, clauseId: string, highlightQuote?: string) => void;
}

const INR = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

export function ClaimAdjudicator({ policies, onInspectClause }: ClaimAdjudicatorProps) {
  const [form, setForm] = useState<ClaimInput>(CLAIM_PRESETS[0].claim);
  const [activePreset, setActivePreset] = useState<string>(CLAIM_PRESETS[0].id);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DecisionResponse | null>(null);

  const policyOptions = policies.length > 0 ? policies.map((p) => p.policy_id) : ["RHP-2026", "SHP-2026"];

  const applyPreset = (id: string) => {
    const preset = CLAIM_PRESETS.find((p) => p.id === id);
    if (!preset) return;
    setActivePreset(id);
    setForm(preset.claim);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch("/api/claims/adjudicate", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(form),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || `Adjudication failed (${res.status})`);
      }
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to adjudicate claim");
    } finally {
      setSubmitting(false);
    }
  };

  const decisionStyle = (decision: DecisionResponse["decision"]) => {
    switch (decision) {
      case "APPROVE":
        return {
          bg: "bg-[var(--approve-bg)]",
          border: "border-[var(--approve-border)]",
          text: "text-[var(--approve)]",
          Icon: CheckCircle2,
          label: "APPROVED",
        };
      case "REJECT":
        return {
          bg: "bg-[var(--reject-bg)]",
          border: "border-[var(--reject-border)]",
          text: "text-[var(--reject)]",
          Icon: XCircle,
          label: "REJECTED (DETERMINISTIC RULE)",
        };
      default:
        return {
          bg: "bg-[var(--refer-bg)]",
          border: "border-[var(--refer-border)]",
          text: "text-[var(--refer)]",
          Icon: AlertTriangle,
          label: "REFER TO HUMAN ADJUDICATOR",
        };
    }
  };

  return (
    <div className="space-y-6">
      {/* Preset Strip */}
      <section className="border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <div className="flex items-center justify-between mb-3">
          <span className="text-[11px] uppercase tracking-[0.12em] font-semibold text-[var(--ink-muted)]">
            Test Scenarios
          </span>
          <span className="text-xs text-[var(--ink-muted)]">
            Select a scenario or edit any claim field below
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
          {CLAIM_PRESETS.map((preset) => {
            const selected = activePreset === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPreset(preset.id)}
                className={`text-left p-3 border transition-colors cursor-pointer ${
                  selected
                    ? "border-[var(--ink)] bg-[var(--accent-soft)]"
                    : "border-[var(--border)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)]"
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-mono-tabular text-[10px] font-semibold px-1.5 py-0.5 border border-[var(--border-strong)] bg-[var(--bg-surface)]">
                    {preset.badge}
                  </span>
                  <span className="font-mono-tabular text-[10px] text-[var(--ink-muted)]">
                    {preset.claim.policy_id}
                  </span>
                </div>
                <p className="text-xs font-semibold text-[var(--ink)] leading-snug">{preset.label}</p>
                <p className="text-[11px] text-[var(--ink-muted)] mt-1 line-clamp-2">{preset.summary}</p>
              </button>
            );
          })}
        </div>
      </section>

      {/* Split Ledger: Claim Intake + Decision Output */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Intake Form */}
        <form
          onSubmit={handleSubmit}
          className="lg:col-span-5 border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5 space-y-4"
        >
          <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
            <div>
              <p className="text-[11px] uppercase tracking-[0.12em] text-[var(--ink-muted)] font-semibold">
                Intake Dossier
              </p>
              <h2 className="font-display text-2xl font-semibold">Submit Claim</h2>
            </div>
            <Scale className="w-5 h-5 text-[var(--accent)]" />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Claim ID
              </span>
              <input
                type="text"
                required
                value={form.claim_id}
                onChange={(e) => setForm({ ...form, claim_id: e.target.value })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>

            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Policy ID
              </span>
              <select
                value={form.policy_id}
                onChange={(e) => setForm({ ...form, policy_id: e.target.value })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              >
                {policyOptions.map((pid) => (
                  <option key={pid} value={pid}>
                    {pid}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Policy Start
              </span>
              <input
                type="date"
                required
                value={form.policy_start}
                onChange={(e) => setForm({ ...form, policy_start: e.target.value })}
                className="mt-1 w-full px-2.5 py-2 text-xs font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Admission
              </span>
              <input
                type="date"
                required
                value={form.admission_date}
                onChange={(e) => setForm({ ...form, admission_date: e.target.value })}
                className="mt-1 w-full px-2.5 py-2 text-xs font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Insured Age
              </span>
              <input
                type="number"
                min={0}
                max={120}
                required
                value={form.insured_age}
                onChange={(e) => setForm({ ...form, insured_age: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
          </div>

          <label className="block">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Diagnosis
            </span>
            <input
              type="text"
              required
              minLength={2}
              value={form.diagnosis}
              onChange={(e) => setForm({ ...form, diagnosis: e.target.value })}
              className="mt-1 w-full px-3 py-2 text-sm border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
            />
          </label>

          <label className="block">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Procedure
            </span>
            <input
              type="text"
              value={form.procedure}
              onChange={(e) => setForm({ ...form, procedure: e.target.value })}
              className="mt-1 w-full px-3 py-2 text-sm border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
            />
          </label>

          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Billed Amount (₹)
              </span>
              <input
                type="number"
                min={0}
                step="0.01"
                required
                value={form.billed_amount}
                onChange={(e) => setForm({ ...form, billed_amount: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Sum Insured (₹)
              </span>
              <input
                type="number"
                min={1}
                step="0.01"
                required
                value={form.sum_insured}
                onChange={(e) => setForm({ ...form, sum_insured: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Room Rent / Day (₹)
              </span>
              <input
                type="number"
                min={0}
                step="0.01"
                value={form.room_rent_per_day}
                onChange={(e) => setForm({ ...form, room_rent_per_day: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
            <label className="block">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Claimed So Far (₹)
              </span>
              <input
                type="number"
                min={0}
                step="0.01"
                value={form.claimed_so_far}
                onChange={(e) => setForm({ ...form, claimed_so_far: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              />
            </label>
          </div>

          <div className="flex flex-wrap gap-4 pt-1">
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={form.is_accident}
                onChange={(e) => setForm({ ...form, is_accident: e.target.checked })}
                className="accent-[var(--ink)] w-4 h-4"
              />
              Accidental Injury
            </label>
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={form.pre_existing_declared}
                onChange={(e) => setForm({ ...form, pre_existing_declared: e.target.checked })}
                className="accent-[var(--ink)] w-4 h-4"
              />
              Pre-Existing Disease Declared
            </label>
          </div>

          <label className="block">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Discharge Summary (Untrusted Free Text)
            </span>
            <textarea
              rows={3}
              value={form.discharge_summary}
              onChange={(e) => setForm({ ...form, discharge_summary: e.target.value })}
              className="mt-1 w-full px-3 py-2 text-sm border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
              placeholder="Clinical notes, discharge summary, or test PII / injection strings…"
            />
          </label>

          {error && (
            <div className="p-3 border border-[var(--reject-border)] bg-[var(--reject-bg)] text-xs text-[var(--reject)]">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-3 px-4 bg-[var(--ink)] text-white text-sm font-semibold tracking-wide flex items-center justify-center gap-2 hover:bg-[#27313d] disabled:opacity-60 transition-colors cursor-pointer"
          >
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Running Guard → Rules → Hybrid RAG → Validator…
              </>
            ) : (
              <>
                Run Claim Adjudication
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </form>

        {/* Right: Adjudication Ledger */}
        <div className="lg:col-span-7 space-y-5">
          {!result ? (
            <div className="border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-10 text-center space-y-3">
              <ShieldAlert className="w-8 h-8 mx-auto text-[var(--accent)]" />
              <h3 className="font-display text-2xl font-semibold">Awaiting Claim Submission</h3>
              <p className="text-sm text-[var(--ink-muted)] max-w-md mx-auto leading-relaxed">
                ClaimIQ evaluates deterministic waiting periods, room-rent limits, and co-pay rules first, then runs
                policy-isolated hybrid RAG and 5 grounding gates before emitting an auditable decision.
              </p>
            </div>
          ) : (
            <div className="space-y-5 animate-ledger">
              {/* Verdict Stamp */}
              {(() => {
                const style = decisionStyle(result.decision);
                const Icon = style.Icon;
                return (
                  <div className={`border ${style.border} ${style.bg} p-5`}>
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div className="space-y-1">
                        <div className={`inline-flex items-center gap-2 text-xs font-mono-tabular font-semibold ${style.text}`}>
                          <Icon className="w-4 h-4" />
                          {style.label}
                        </div>
                        <h3 className="font-display text-3xl font-semibold text-[var(--ink)]">
                          Claim {result.claim_id}
                        </h3>
                      </div>

                      <div className="text-right">
                        <p className="text-[11px] uppercase tracking-[0.12em] text-[var(--ink-muted)] font-semibold">
                          Payable Amount
                        </p>
                        <p className="font-mono-tabular text-3xl font-semibold text-[var(--ink)]">
                          {INR.format(result.payable_amount)}
                        </p>
                        <p className="text-[11px] font-mono-tabular text-[var(--ink-muted)] mt-0.5">
                          Human sign-off: {result.requires_human_signoff ? "REQUIRED" : "NOT REQUIRED"}
                        </p>
                      </div>
                    </div>

                    <ul className="mt-4 pt-3 border-t border-black/10 space-y-1.5 text-sm text-[var(--ink)]">
                      {result.reasons.map((r, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="font-mono-tabular text-xs mt-1 text-[var(--ink-muted)]">→</span>
                          <span>{r}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })()}

              {/* Deterministic Rules Ledger */}
              <section className="border border-[var(--border)] bg-[var(--bg-surface)]">
                <div className="px-4 py-3 border-b border-[var(--border)] bg-[var(--bg-elevated)] flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink)]">
                    Deterministic Rules Engine
                  </h4>
                  <span className="font-mono-tabular text-[11px] text-[var(--ink-muted)]">
                    {result.rule_results.length} rules evaluated
                  </span>
                </div>
                <div className="divide-y divide-[var(--border)]">
                  {result.rule_results.map((rule) => (
                    <div key={rule.rule_id} className="px-4 py-2.5 flex items-start justify-between gap-3 text-xs">
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <span className="font-mono-tabular font-semibold">{rule.rule_id}</span>
                          <button
                            type="button"
                            onClick={() => onInspectClause(form.policy_id, rule.clause_id)}
                            className="inline-flex items-center gap-1 font-mono-tabular px-1.5 py-0.5 border border-[var(--border)] bg-[var(--bg-elevated)] hover:border-[var(--ink)] cursor-pointer"
                          >
                            Clause {rule.clause_id}
                            <ExternalLink className="w-2.5 h-2.5" />
                          </button>
                        </div>
                        <p className="text-[var(--ink-muted)]">{rule.detail}</p>
                      </div>
                      <span
                        className={`shrink-0 font-mono-tabular px-2 py-0.5 border text-[11px] font-semibold ${
                          rule.outcome === "PASS"
                            ? "bg-[var(--approve-bg)] text-[var(--approve)] border-[var(--approve-border)]"
                            : rule.outcome === "REJECT"
                              ? "bg-[var(--reject-bg)] text-[var(--reject)] border-[var(--reject-border)]"
                              : "bg-[var(--refer-bg)] text-[var(--refer)] border-[var(--refer-border)]"
                        }`}
                      >
                        {rule.outcome}
                      </span>
                    </div>
                  ))}
                </div>
              </section>

              {/* Evidence & Citations */}
              <section className="border border-[var(--border)] bg-[var(--bg-surface)]">
                <div className="px-4 py-3 border-b border-[var(--border)] bg-[var(--bg-elevated)] flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink)]">
                    Traceable Evidence & Grounded Citations
                  </h4>
                  <span className="font-mono-tabular text-[11px] text-[var(--ink-muted)]">
                    {result.evidence.length} items
                  </span>
                </div>
                <div className="divide-y divide-[var(--border)]">
                  {result.evidence.map((ev, i) => (
                    <div key={`${ev.clause_id}-${ev.source}-${i}`} className="p-4 space-y-2 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono-tabular uppercase px-1.5 py-0.5 border border-[var(--border-strong)] bg-[var(--bg-muted)]">
                            {ev.source}
                          </span>
                          <span className="font-mono-tabular font-semibold">
                            {ev.policy_id} · Clause {ev.clause_id}
                          </span>
                          <span className="text-[var(--ink-muted)]">
                            {ev.section} (p.{ev.page})
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => onInspectClause(ev.policy_id, ev.clause_id, ev.quote)}
                          className="inline-flex items-center gap-1 font-mono-tabular text-[var(--accent)] hover:underline cursor-pointer"
                        >
                          Verify Clause
                          <ExternalLink className="w-3 h-3" />
                        </button>
                      </div>
                      <blockquote className="pl-3 border-l-2 border-[var(--accent)] text-[var(--ink)] leading-relaxed">
                        “{ev.quote}”
                      </blockquote>
                      <div className="font-mono-tabular text-[11px] text-[var(--ink-muted)]">
                        chunk_sha: {ev.chunk_sha}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* Retrieval & Audit Footer */}
              <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="border border-[var(--border)] bg-[var(--bg-surface)] p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.12em] mb-2">
                    Hybrid Retrieval (RRF)
                  </h4>
                  {result.retrieval.length === 0 ? (
                    <p className="text-xs text-[var(--ink-muted)]">
                      Skipped LLM retrieval (deterministic rule reject or prompt-injection guardrail triggered).
                    </p>
                  ) : (
                    <div className="space-y-1.5">
                      {result.retrieval.map((hit) => (
                        <div
                          key={hit.clause_id}
                          className="flex items-center justify-between text-xs font-mono-tabular py-1 border-b border-[var(--border)] last:border-b-0"
                        >
                          <button
                            type="button"
                            onClick={() => onInspectClause(form.policy_id, hit.clause_id)}
                            className="text-[var(--accent)] hover:underline cursor-pointer"
                          >
                            Clause {hit.clause_id}
                          </button>
                          <span className="text-[var(--ink-muted)]">
                            rrf={hit.rrf.toFixed(4)} · dense={hit.dense} · bm25={hit.bm25}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="border border-[var(--border)] bg-[var(--bg-surface)] p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.12em] mb-2">
                    Audit Record
                  </h4>
                  <dl className="space-y-1 text-xs font-mono-tabular">
                    <div className="flex justify-between gap-2">
                      <dt className="text-[var(--ink-muted)]">LLM</dt>
                      <dd className="truncate">{result.audit.llm ?? "-"}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-[var(--ink-muted)]">Embedder</dt>
                      <dd>{result.audit.embedder ?? "-"}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-[var(--ink-muted)]">LLM Calls</dt>
                      <dd>{result.audit.llm_calls ?? 0}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-[var(--ink-muted)]">Prompt SHA</dt>
                      <dd>{result.audit.prompt_sha256 ?? "none"}</dd>
                    </div>
                  </dl>
                </div>
              </section>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
