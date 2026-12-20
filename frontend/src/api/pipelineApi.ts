import type {
  DomainProjectItem,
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
  UserRole,
  ValidationResult,
} from "../types/pipeline";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export class ApiHttpError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
    this.detail = detail;
  }
}

function buildQuery(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined) {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function requestJson<T>(
  path: string,
  options?: RequestInit,
  role?: UserRole
): Promise<T> {
  const roleHeaders: Record<string, string> = role ? { "X-User-Role": role } : {};
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...roleHeaders,
      ...(options?.headers || {}),
    },
  });

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status}`;
    let rawDetail: unknown = undefined;
    try {
      const errBody = await response.json();
      if (errBody?.detail !== undefined) {
        rawDetail = errBody.detail;
        if (typeof errBody.detail === "string") {
          errorDetail = errBody.detail;
        } else if (
          typeof errBody.detail === "object" &&
          errBody.detail !== null &&
          "message" in errBody.detail &&
          typeof (errBody.detail as { message: unknown }).message === "string"
        ) {
          errorDetail = (errBody.detail as { message: string }).message;
        } else {
          errorDetail = JSON.stringify(errBody.detail);
        }
      }
    } catch {
      // Ignorar si no es JSON
    }
    throw new ApiHttpError(response.status, errorDetail, rawDetail);
  }

  return (await response.json()) as T;
}

export const pipelineApi = {
  checkHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/health");
  },

  listProjects(role?: UserRole): Promise<DomainProjectItem[]> {
    return requestJson<DomainProjectItem[]>("/projects", undefined, role);
  },

  createProject(
    payload: {
      name: string;
      scope_description?: string | null;
      out_of_scope?: string | null;
      lsa_threshold?: number;
      strict_mode?: boolean;
    },
    role?: UserRole
  ): Promise<DomainProjectItem> {
    return requestJson<DomainProjectItem>(
      "/projects",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  updateProject(
    projectId: number,
    payload: {
      name?: string;
      scope_description?: string | null;
      out_of_scope?: string | null;
      lsa_threshold?: number;
      strict_mode?: boolean;
    },
    role?: UserRole
  ): Promise<DomainProjectItem> {
    return requestJson<DomainProjectItem>(
      `/projects/${projectId}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  validateSentence(sentence: string, role?: UserRole): Promise<ValidationResult> {
    return requestJson<ValidationResult>(
      "/kernel-sentences/validate",
      {
        method: "POST",
        body: JSON.stringify({ sentence }),
      },
      role
    );
  },

  createRequirement(
    payload: {
      project_id?: number | null;
      source: string;
      original_text: string;
      model: string;
      auto_approve_valid: boolean;
    },
    role?: UserRole
  ): Promise<RequirementItem> {
    return requestJson<RequirementItem>(
      "/requirements",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  listRequirements(projectId?: number | null, role?: UserRole): Promise<RequirementItem[]> {
    const qs = buildQuery({ project_id: projectId });
    return requestJson<RequirementItem[]>(`/requirements${qs}`, undefined, role);
  },

  updateKernelSentence(
    ksId: number,
    sentence_text: string,
    role?: UserRole
  ): Promise<KernelSentenceItem> {
    return requestJson<KernelSentenceItem>(
      `/kernel-sentences/${ksId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ sentence_text }),
      },
      role
    );
  },

  approveKernelSentence(ksId: number, role?: UserRole): Promise<KernelSentenceItem> {
    return requestJson<KernelSentenceItem>(
      `/kernel-sentences/${ksId}/approve`,
      {
        method: "POST",
      },
      role
    );
  },

  addKernelSentenceReview(
    ksId: number,
    payload: {
      author_name: string;
      decision: "comment" | "request_changes" | "approve";
      comment_text: string;
    },
    role?: UserRole
  ): Promise<{ review: ReviewCommentItem; kernel_sentence: KernelSentenceItem }> {
    return requestJson<{
      review: ReviewCommentItem;
      kernel_sentence: KernelSentenceItem;
    }>(
      `/kernel-sentences/${ksId}/reviews`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  listKernelSentenceReviews(ksId: number, role?: UserRole): Promise<ReviewCommentItem[]> {
    return requestJson<ReviewCommentItem[]>(
      `/kernel-sentences/${ksId}/reviews`,
      undefined,
      role
    );
  },

  buildLEL(
    payload: {
      requirement_id?: number | null;
      project_id?: number | null;
      require_analyst_approval: boolean;
    },
    role?: UserRole
  ): Promise<{ built_symbols_count: number; symbols: LELSymbolItem[] }> {
    return requestJson<{
      built_symbols_count: number;
      symbols: LELSymbolItem[];
    }>(
      "/lel/build",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  getLEL(projectId?: number | null, role?: UserRole): Promise<LELResponse> {
    const qs = buildQuery({ project_id: projectId });
    return requestJson<LELResponse>(`/lel${qs}`, undefined, role);
  },

  createLELSymbol(
    payload: {
      project_id?: number | null;
      lemma_name: string;
      category: LELCategory;
      notion?: string;
      is_disambiguated?: boolean;
      behavioral_responses?: string[];
    },
    role?: UserRole
  ): Promise<LELSymbolItem> {
    return requestJson<LELSymbolItem>(
      "/lel/symbols",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  updateLELSymbol(
    symbolId: number,
    payload: {
      category?: LELCategory;
      notion?: string;
      is_disambiguated?: boolean;
      selected_sense?: string;
    },
    role?: UserRole
  ): Promise<LELSymbolItem> {
    return requestJson<LELSymbolItem>(
      `/lel/symbols/${symbolId}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  addLELSymbolReview(
    symbolId: number,
    payload: {
      author_name: string;
      decision: "comment" | "request_changes" | "approve";
      comment_text: string;
    },
    role?: UserRole
  ): Promise<{ review: ReviewCommentItem; symbol: LELSymbolItem }> {
    return requestJson<{ review: ReviewCommentItem; symbol: LELSymbolItem }>(
      `/lel/symbols/${symbolId}/reviews`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  listLELSymbolReviews(symbolId: number, role?: UserRole): Promise<ReviewCommentItem[]> {
    return requestJson<ReviewCommentItem[]>(
      `/lel/symbols/${symbolId}/reviews`,
      undefined,
      role
    );
  },

  getFormalKnowledgeBase(
    projectId?: number | null,
    enforceStrict?: boolean,
    role?: UserRole
  ): Promise<FormalKnowledgeBase> {
    const qs = buildQuery({ project_id: projectId, enforce_strict: enforceStrict });
    return requestJson<FormalKnowledgeBase>(`/formal/knowledge-base${qs}`, undefined, role);
  },

  getFormalAudit(projectId?: number | null, role?: UserRole): Promise<GuidelinesAudit> {
    const qs = buildQuery({ project_id: projectId });
    return requestJson<GuidelinesAudit>(`/formal/audit${qs}`, undefined, role);
  },

  getPlantUML(
    projectId?: number | null,
    enforceStrict?: boolean,
    role?: UserRole
  ): Promise<{ plantuml: string }> {
    const qs = buildQuery({ project_id: projectId, enforce_strict: enforceStrict });
    return requestJson<{ plantuml: string }>(`/formal/plantuml${qs}`, undefined, role);
  },

  getSUSQuestions(role?: UserRole): Promise<{
    questions: SUSQuestion[];
    empirical_benchmark: SUSSummary["empirical_benchmark"];
  }> {
    return requestJson("/sus/questions", undefined, role);
  },

  submitSUS(
    payload: {
      project_id?: number | null;
      participant_name: string;
      participant_role: string;
      responses: number[];
    },
    role?: UserRole
  ): Promise<{
    id: number;
    participant_name: string;
    sus_score: number;
    usability_grade: string;
  }> {
    return requestJson(
      "/sus",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      role
    );
  },

  getSUSSummary(projectId?: number | null, role?: UserRole): Promise<SUSSummary> {
    const qs = buildQuery({ project_id: projectId });
    return requestJson<SUSSummary>(`/sus/summary${qs}`, undefined, role);
  },
};
