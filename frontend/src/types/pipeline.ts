export type LELCategory = "Sujeto" | "Objeto" | "Verbo" | "Estado";
export type UserRole = "admin" | "analyst";

export interface DomainProjectItem {
  id: number;
  name: string;
  scope_description: string | null;
  out_of_scope: string | null;
  lsa_threshold: number;
  strict_mode: boolean;
}

export interface FormalStrictBlockedDetail {
  message: string;
  guidelines_audit: GuidelinesAudit;
  wsd_warnings: WSDWarningItem[];
}

export interface NLPCapabilities {
  spacy_model: string;
  spacy_pipes: string[];
  has_pos_and_dep: boolean;
  wordnet_spa_available: boolean;
  nlp_mode: "full" | "degraded";
}

export interface HealthResponse {
  status: string;
  nlp?: NLPCapabilities;
  scope?: {
    language: string;
    architecture: string;
    llm_role: string;
    human_in_the_loop: boolean;
  };
}

export interface TokenInfo {
  text: string;
  lemma: string;
  pos: string;
  dep: string;
  head: string;
}

export interface ValidationResult {
  is_valid: boolean;
  errors: string[];
  rewriting_hints?: string[];
  tokens: TokenInfo[];
}

export interface KernelSentenceItem {
  id: number;
  requirement_id?: number;
  sentence_text: string;
  is_valid_nlp: boolean;
  nlp_errors: string[];
  rewriting_hints?: string[];
  is_approved_analyst: boolean;
  review_status?: string;
}

export interface ReviewCommentItem {
  id: number;
  target_type: string;
  target_id: number;
  author_id?: number | null;
  author_name: string;
  decision: "comment" | "request_changes" | "approve";
  comment_text: string;
}

export interface RequirementItem {
  id: number;
  project_id?: number | null;
  source: string;
  original_text: string;
  kernel_sentences: KernelSentenceItem[];
}

export interface WSDSense {
  synset: string;
  definition: string;
  lemmas_spa: string[];
}

export interface WSDInfo {
  lemma: string;
  category: string;
  sense_count: number;
  is_polysemous: boolean;
  needs_disambiguation: boolean;
  warning: string | null;
  candidate_senses: WSDSense[];
}

export interface LELSymbolItem {
  id: number;
  project_id?: number | null;
  lemma_name: string;
  category: LELCategory;
  notion: string | null;
  is_disambiguated?: boolean;
  selected_sense?: string | null;
  review_status?: string;
  guiding_questions?: {
    notion?: string;
    behavioral_responses?: string;
  };
  wsd?: WSDInfo;
  behavioral_responses: string[];
}

export interface LSASimilarPair {
  symbol_a: string;
  symbol_b: string;
  category_a: LELCategory;
  category_b: LELCategory;
  similarity: number;
}

export interface LELResponse {
  project_id?: number | null;
  lsa_threshold?: number;
  lsa_mode?: "lsi" | "bow_small_glossary";
  lsa_low_sample_warning?: boolean;
  symbols: LELSymbolItem[];
  lsa_similar_pairs: LSASimilarPair[];
  guiding_questions?: Record<LELCategory, { notion: string; behavioral_responses: string }>;
}

export interface GuidelineViolation {
  guideline: string;
  detail: string;
}

export interface WSDWarningItem {
  symbol: string;
  category: string;
  sense_count: number;
  detail: string;
}

export interface GuidelinesAudit {
  is_valid: boolean;
  violations: GuidelineViolation[];
  wsd_warnings?: WSDWarningItem[];
  audited_guidelines?: string[];
  checked_symbols: number;
  checked_responses: number;
}

export interface FormalRuleItem {
  kernel_sentence_id: number;
  type: "declarative_assertion" | "conditional_rule";
  condition: string | null;
  consequence: string;
  formal_expression: string;
  source_sentence: string;
}

export interface FormalConceptItem {
  id: string;
  lemma: string;
  display_name: string;
  category: LELCategory;
  notion: string | null;
}

export interface FormalRelationItem {
  origin: string;
  relation: string;
  target: string;
  formal_expression: string;
  arrow_notation: string;
  source_sentence: string;
  kernel_sentence_id: number;
}

export interface FormalConditionItem {
  state: string;
  display_name: string;
  predicate_id: string;
  verification: string;
  formal_definition: string;
}

export interface RestrictedTupleItem {
  origin: string;
  relation: string;
  target: string;
  condition_state: string;
  predicate_id: string;
  formal_tuple: string;
  fol_notation: string;
  condition_source_sentence: string;
  kernel_sentence_id: number;
}

export interface FormalModel {
  concepts: FormalConceptItem[];
  relations: FormalRelationItem[];
  conditions: FormalConditionItem[];
  restricted_tuples: RestrictedTupleItem[];
}

export interface FormalKnowledgeBase {
  snapshot_id?: number;
  project_id?: number | null;
  facts: string[];
  rules: FormalRuleItem[];
  formal_model?: FormalModel;
  guidelines_audit: GuidelinesAudit;
  plantuml: string;
}

export interface SUSQuestion {
  id: number;
  polarity: "positive" | "negative";
  text: string;
}

export interface SUSSummary {
  count: number;
  mean_score: number | null;
  overall_grade: string | null;
  empirical_benchmark: {
    mean_score: number;
    sample_size: number;
    grade: string;
    reference: string;
  };
  evaluations: Array<{
    id: number;
    participant_name: string;
    participant_role: string;
    sus_score: number;
    usability_grade: string;
  }>;
}
