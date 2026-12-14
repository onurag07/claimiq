"use client";

import { useState } from "react";
import { BookOpen, ExternalLink, Loader2, Search, ShieldAlert, ShieldCheck } from "lucide-react";
import { QUESTION_PRESETS } from "@/lib/presets";
import type { AnswerResponse, PolicySummary } from "@/lib/types";

interface PolicyQAProps {
  policies: PolicySummary[];
  onInspectClause: (policyId: string, clauseId: string, highlightQuote?: string) => void;
}

export function PolicyQA({ policies, onInspectClause }: PolicyQAProps) {
  const policyOptions = policies.length > 0 ? policies.map((p) => p.policy_id) : ["RHP-2026", "SHP-2026"];
  const [policyId, setPolicyId] = useState<string>(policyOptions[0]);
  const [question, setQuestion] = useState<string>(QUESTION_PRESETS["RHP-2026"][0]);
  const [topK, setTopK] = useState<number>(5);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<AnswerResponse | null>(null);

  const quickQuestions = QUESTION_PRESETS[policyId] ?? QUESTION_PRESETS["RHP-2026"];

  const askQuestion = async (qText: string, targetPolicy = policyId) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/policy/ask", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ policy_id: targetPolicy, question: qText, top_k: topK }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Policy Q&A failed (${res.status})`);
      setAnswer(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to query policy");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (question.trim().length < 3) return;
    askQuestion(question.trim());
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Query Controls */}
      <form
        onSubmit={handleSubmit}
        className="lg:col-span-5 border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5 space-y-4"
      >
        <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
          <div>
            <p className="text-[11px] uppercase tracking-[0.12em] text-[var(--ink-muted)] font-semibold">
              Grounded Policy RAG
            </p>
            <h2 className="font-display text-2xl font-semibold">Ask Policy Wording</h2>
          </div>
          <BookOpen className="w-5 h-5 text-[var(--accent)]" />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Policy Scope
            </span>
            <select
              value={policyId}
              onChange={(e) => {
                const next = e.target.value;
                setPolicyId(next);
                const firstPreset = QUESTION_PRESETS[next]?.[0];
                if (firstPreset) setQuestion(firstPreset);
              }}
              className="mt-1 w-full px-3 py-2 text-sm font-mono-tabular border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
            >
              {policyOptions.map((pid) => (
                <option key={pid} value={pid}>
                  {pid}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Top-K Clauses ({topK})
            </span>
            <input
              type="range"
              min={1}
              max={15}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="mt-3 w-full accent-[var(--ink)]"
            />
          </label>
        </div>

        <label className="block">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            Question
          </span>
          <textarea
            rows={3}
            required
            minLength={3}
            maxLength={500}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about coverage, waiting periods, limits, or exclusions…"
            className="mt-1 w-full px-3 py-2 text-sm border border-[var(--border)] bg-[var(--bg-elevated)] focus:outline-none focus:border-[var(--ink)]"
          />
        </label>

        {error && (
          <div className="p-3 border border-[var(--reject-border)] bg-[var(--reject-bg)] text-xs text-[var(--reject)]">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full py-3 px-4 bg-[var(--ink)] text-white text-sm font-semibold tracking-wide flex items-center justify-center gap-2 hover:bg-[#27313d] disabled:opacity-60 transition-colors cursor-pointer"
        >
          {loading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              Searching & Validating Citations…
            </>
          ) : (
            <>
              <Search className="w-4 h-4" />
              Ask Policy
            </>
          )}
        </button>

        <div className="pt-2 border-t border-[var(--border)]">
          <p className="text-[11px] uppercase tracking-[0.12em] font-semibold text-[var(--ink-muted)] mb-2">
            Sample Prompts for {policyId}
          </p>
          <div className="flex flex-col gap-1.5">
            {quickQuestions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => {
                  setQuestion(q);
                  askQuestion(q);
                }}
                className="text-left text-xs px-3 py-2 border border-[var(--border)] bg-[var(--bg-elevated)] hover:border-[var(--ink)] transition-colors cursor-pointer"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      </form>

      {/* Answer Panel */}
      <div className="lg:col-span-7 space-y-5">
        {!answer ? (
          <div className="border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] p-10 text-center space-y-3">
            <BookOpen className="w-8 h-8 mx-auto text-[var(--accent)]" />
            <h3 className="font-display text-2xl font-semibold">Closed-Book Policy Q&A</h3>
            <p className="text-sm text-[var(--ink-muted)] max-w-md mx-auto leading-relaxed">
              Retrieval filters strictly by <code className="font-mono-tabular">policy_id</code> before ranking,
              requires verbatim quotes from retrieved clauses, and automatically abstains on out-of-scope questions.
            </p>
          </div>
        ) : (
          <div className="space-y-5 animate-ledger">
            <div
              className={`border p-5 ${
                answer.answerable
                  ? "border-[var(--approve-border)] bg-[var(--approve-bg)]"
                  : "border-[var(--refer-border)] bg-[var(--refer-bg)]"
              }`}
            >
              <div className="flex items-center gap-2 text-xs font-mono-tabular font-semibold mb-2">
                {answer.answerable ? (
                  <>
                    <ShieldCheck className="w-4 h-4 text-[var(--approve)]" />
                    <span className="text-[var(--approve)]">GROUNDED ANSWER ({policyId})</span>
                  </>
                ) : (
                  <>
                    <ShieldAlert className="w-4 h-4 text-[var(--refer)]" />
                    <span className="text-[var(--refer)]">ABSTAINED / OUT OF SCOPE</span>
                  </>
                )}
              </div>
              <p className="text-base text-[var(--ink)] leading-relaxed">{answer.answer}</p>
            </div>

            {answer.citations.length > 0 && (
              <section className="border border-[var(--border)] bg-[var(--bg-surface)]">
                <div className="px-4 py-3 border-b border-[var(--border)] bg-[var(--bg-elevated)] flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-[0.12em]">
                    Verified Clause Citations
                  </h4>
                  <span className="font-mono-tabular text-[11px] text-[var(--ink-muted)]">
                    {answer.citations.length} cited
                  </span>
                </div>
                <div className="divide-y divide-[var(--border)]">
                  {answer.citations.map((c, idx) => (
                    <div key={`${c.clause_id}-${idx}`} className="p-4 space-y-2 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono-tabular font-semibold">
                          {c.policy_id} · Clause {c.clause_id} · {c.section} (p.{c.page})
                        </span>
                        <button
                          type="button"
                          onClick={() => onInspectClause(c.policy_id, c.clause_id, c.quote)}
                          className="inline-flex items-center gap-1 font-mono-tabular text-[var(--accent)] hover:underline cursor-pointer"
                        >
                          Open Source
                          <ExternalLink className="w-3 h-3" />
                        </button>
                      </div>
                      <blockquote className="pl-3 border-l-2 border-[var(--accent)] text-[var(--ink)] leading-relaxed">
                        “{c.quote}”
                      </blockquote>
                      <div className="font-mono-tabular text-[11px] text-[var(--ink-muted)]">
                        chunk_sha: {c.chunk_sha}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <section className="border border-[var(--border)] bg-[var(--bg-surface)] p-4">
              <h4 className="text-xs font-semibold uppercase tracking-[0.12em] mb-2">
                Hybrid Retrieval Candidates ({answer.retrieval.length})
              </h4>
              <div className="space-y-1.5">
                {answer.retrieval.map((hit) => (
                  <div
                    key={hit.clause_id}
                    className="flex items-center justify-between text-xs font-mono-tabular py-1 border-b border-[var(--border)] last:border-b-0"
                  >
                    <button
                      type="button"
                      onClick={() => onInspectClause(policyId, hit.clause_id)}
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
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
