export interface HealthResponse {
  status: string;
  llm: string;
  embedder: string;
  clauses: number;
}

export interface PolicySummary {
  policy_id: string;
  version: string;
  clauses: number;
}

export interface ClaimInput {
  claim_id: string;
  policy_id: string;
  policy_start: string;
  admission_date: string;
  insured_age: number;
  diagnosis: string;
  procedure: string;
  is_accident: boolean;
  pre_existing_declared: boolean;
  room_rent_per_day: number;
  billed_amount: number;
  sum_insured: number;
  claimed_so_far: number;
  discharge_summary: string;
}

export interface Evidence {
  source: "rule" | "rag";
  rule_id?: string | null;
  outcome?: string | null;
  policy_id: string;
  version: string;
  clause_id: string;
  section: string;
  page: number;
  source_uri: string;
  quote: string;
  chunk_sha: string;
}

export interface RuleResult {
  rule_id: string;
  clause_id: string;
  outcome: "PASS" | "REJECT" | "ADJUST";
  detail: string;
}

export interface RetrievalHit {
  clause_id: string;
  rrf: number;
  dense: number;
  bm25: number;
  ranks: Record<string, number>;
}

export interface DecisionResponse {
  claim_id: string;
  decision: "APPROVE" | "REJECT" | "REFER_TO_HUMAN";
  payable_amount: number;
  requires_human_signoff: boolean;
  reasons: string[];
  evidence: Evidence[];
  rule_results: RuleResult[];
  retrieval: RetrievalHit[];
  audit: {
    ts?: string;
    llm?: string;
    embedder?: string;
    top_k?: number;
    k_candidates?: number;
    llm_calls?: number;
    prompt_sha256?: string | null;
    policy_version?: string | null;
  };
}

export interface QuestionInput {
  policy_id: string;
  question: string;
  top_k?: number | null;
}

export interface AnswerResponse {
  answerable: boolean;
  answer: string;
  citations: Evidence[];
  retrieval: RetrievalHit[];
  errors: string[];
}

export interface ClauseDetail {
  policy_id: string;
  version: string;
  clause_id: string;
  section: string;
  title: string;
  text: string;
  page: number;
  source_uri: string;
  kind: string;
  sha: string;
}
