import type {
  FormalKnowledgeBase,
  GuidelinesAudit,
  HealthResponse,
  KernelSentenceItem,
  LELCategory,
  LELResponse,
  LELSymbolItem,
  RequirementItem,
  ReviewCommentItem,
  SUSQuestion,
  SUSSummary,
  ValidationResult,
} from "../types/pipeline";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function requestJson<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status}`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        errorDetail =
          typeof errBody.detail === "string"
            ? errBody.detail
            : JSON.stringify(errBody.detail);
      }
    } catch {
      // Ignorar si no es JSON
    }
    throw new Error(errorDetail);
  }

  return (await response.json()) as T;
}

export const pipelineApi = {
  checkHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/health");
  },

  validateSentence(sentence: string): Promise<ValidationResult> {
    return requestJson<ValidationResult>("/kernel-sentences/validate", {
      method: "POST",
      body: JSON.stringify({ sentence }),
    });
  },

  createRequirement(payload: {
    source: string;
    original_text: string;
    model: string;
    auto_approve_valid: boolean;
  }): Promise<RequirementItem> {
    return requestJson<RequirementItem>("/requirements", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listRequirements(): Promise<RequirementItem[]> {
    return requestJson<RequirementItem[]>("/requirements");
  },

  updateKernelSentence(
    ksId: number,
    sentence_text: string
  ): Promise<KernelSentenceItem> {
    return requestJson<KernelSentenceItem>(`/kernel-sentences/${ksId}`, {
      method: "PATCH",
      body: JSON.stringify({ sentence_text }),
    });
  },

  approveKernelSentence(ksId: number): Promise<KernelSentenceItem> {
    return requestJson<KernelSentenceItem>(
      `/kernel-sentences/${ksId}/approve`,
      {
        method: "POST",
      }
    );
  },

  addKernelSentenceReview(
    ksId: number,
    payload: {
      author_name: string;
      decision: "comment" | "request_changes" | "approve";
      comment_text: string;
    }
  ): Promise<{ review: ReviewCommentItem; kernel_sentence: KernelSentenceItem }> {
    return requestJson<{
      review: ReviewCommentItem;
      kernel_sentence: KernelSentenceItem;
    }>(`/kernel-sentences/${ksId}/reviews`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listKernelSentenceReviews(ksId: number): Promise<ReviewCommentItem[]> {
    return requestJson<ReviewCommentItem[]>(
      `/kernel-sentences/${ksId}/reviews`
    );
  },

  buildLEL(payload: {
    requirement_id?: number | null;
    require_analyst_approval: boolean;
  }): Promise<{ built_symbols_count: number; symbols: LELSymbolItem[] }> {
    return requestJson<{
      built_symbols_count: number;
      symbols: LELSymbolItem[];
    }>("/lel/build", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getLEL(): Promise<LELResponse> {
    return requestJson<LELResponse>("/lel");
  },

  createLELSymbol(payload: {
    lemma_name: string;
    category: LELCategory;
    notion?: string;
    is_disambiguated?: boolean;
    behavioral_responses?: string[];
  }): Promise<LELSymbolItem> {
    return requestJson<LELSymbolItem>("/lel/symbols", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateLELSymbol(
    symbolId: number,
    payload: {
      category?: LELCategory;
      notion?: string;
      is_disambiguated?: boolean;
      selected_sense?: string;
    }
  ): Promise<LELSymbolItem> {
    return requestJson<LELSymbolItem>(`/lel/symbols/${symbolId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  getFormalKnowledgeBase(): Promise<FormalKnowledgeBase> {
    return requestJson<FormalKnowledgeBase>("/formal/knowledge-base");
  },

  getFormalAudit(): Promise<GuidelinesAudit> {
    return requestJson<GuidelinesAudit>("/formal/audit");
  },

  getPlantUML(): Promise<{ plantuml: string }> {
    return requestJson<{ plantuml: string }>("/formal/plantuml");
  },

  getSUSQuestions(): Promise<{
    questions: SUSQuestion[];
    empirical_benchmark: SUSSummary["empirical_benchmark"];
  }> {
    return requestJson("/sus/questions");
  },

  submitSUS(payload: {
    participant_name: string;
    participant_role: string;
    responses: number[];
  }): Promise<{
    id: number;
    participant_name: string;
    sus_score: number;
    usability_grade: string;
  }> {
    return requestJson("/sus", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getSUSSummary(): Promise<SUSSummary> {
    return requestJson<SUSSummary>("/sus/summary");
  },
};
