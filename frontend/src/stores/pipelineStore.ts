import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { ApiHttpError, pipelineApi } from "../api/pipelineApi";
import type {
  DomainProjectItem,
  FormalKnowledgeBase,
  FormalStrictBlockedDetail,
  LELCategory,
  LELSymbolItem,
  LSASimilarPair,
  NLPCapabilities,
  RequirementItem,
  ReviewCommentItem,
  SUSQuestion,
  SUSSummary,
  UserRole,
  ValidationResult,
} from "../types/pipeline";

export const DOMAIN_PRESETS = {
  bank: {
    source: "Manual Bancario v2.1",
    text: "El cliente abre una cuenta. Si la cuenta tiene un saldo positivo entonces el banco provee el dinero al cliente. La cuenta es abierta.",
  },
  agro: {
    source: "Manual de Invernadero Agrícola",
    text: "El agricultor riega los tomates. El agricultor evalúa la temperatura. Se riega los tomates.",
  },
  agroNormalized: {
    source: "Manual Agrícola Normalizado",
    text: "El agricultor evalúa la temperatura. Si la temperatura es alta entonces el agricultor riega los tomates. El riego protege los tomates.",
  },
};

export const LEL_GUIDING_QUESTIONS_FALLBACK: Record<
  LELCategory,
  { notion: string; behavioral_responses: string }
> = {
  Sujeto: {
    notion: "¿Quién es el agente o actor activo del dominio?",
    behavioral_responses: "¿Qué acciones realiza activamente dentro del sistema?",
  },
  Objeto: {
    notion: "¿Qué es el elemento pasivo o instrumento operado?",
    behavioral_responses: "¿Qué acciones o transformaciones recibe de otros símbolos?",
  },
  Verbo: {
    notion: "¿Qué objetivo o meta funcional persigue la acción?",
    behavioral_responses: "¿Cómo se alcanza empíricamente dicho objetivo o qué pasos se ejecutan?",
  },
  Estado: {
    notion: "¿Qué situación o condición representa en el sistema?",
    behavioral_responses: "¿Cómo se verifica, comprueba o valida cuantitativamente dicha situación?",
  },
};

export const usePipelineStore = defineStore("pipeline", () => {
  const activeStep = ref<0 | 1 | 2 | 3>(0);
  const showSUSPanel = ref<boolean>(false);
  const backendOnline = ref<boolean>(false);
  const nlpCapabilities = ref<NLPCapabilities | null>(null);
  const activeRole = ref<UserRole>("analyst");
  const activeAuthorName = ref<string>("Analista de Dominio");
  const loading = ref<boolean>(false);
  const errorMessage = ref<string | null>(null);

  // Gestión de Proyectos de Dominio (aislamiento multi-proyecto)
  const projects = ref<DomainProjectItem[]>([]);
  const activeProjectId = ref<number | null>(null);
  const activeProject = computed<DomainProjectItem | null>(() => {
    if (activeProjectId.value === null) return null;
    return projects.value.find((p) => p.id === activeProjectId.value) ?? null;
  });
  const isStrictProject = computed<boolean>(() => Boolean(activeProject.value?.strict_mode));

  // Etapa 0: Formulario de Dominio
  const sourceInput = ref<string>(DOMAIN_PRESETS.bank.source);
  const originalTextInput = ref<string>(DOMAIN_PRESETS.bank.text);
  const selectedModel = ref<string>("llama3.1");
  const autoApproveValid = ref<boolean>(false);

  // Validador rápido en vivo
  const quickTestSentence = ref<string>("El cliente abre una cuenta.");
  const quickValidationResult = ref<ValidationResult | null>(null);

  // Etapa 1: Requerimiento actual, sus Kernel Sentences y Peer Reviews
  const currentRequirement = ref<RequirementItem | null>(null);
  const ksReviews = ref<Record<number, ReviewCommentItem[]>>({});

  // Etapa 2: Símbolos LEL, Peer Reviews LEL y similitud LSA
  const lelSymbols = ref<LELSymbolItem[]>([]);
  const lelReviews = ref<Record<number, ReviewCommentItem[]>>({});
  const lsaSimilarPairs = ref<LSASimilarPair[]>([]);
  const lsaLowSampleWarning = ref<boolean>(false);
  const lsaMode = ref<"lsi" | "bow_small_glossary" | null>(null);

  // Etapa 3: Base de Conocimiento Formal, Bloqueo 409 y PlantUML
  const formalKB = ref<FormalKnowledgeBase | null>(null);
  const formalBlockedDetail = ref<FormalStrictBlockedDetail | null>(null);

  // Evaluación SUS (Sección 4.2)
  const susQuestions = ref<SUSQuestion[]>([]);
  const susSummary = ref<SUSSummary | null>(null);

  // Guardas del Strict Pipeline
  const approvedKSCount = computed(() => {
    if (!currentRequirement.value) return 0;
    return currentRequirement.value.kernel_sentences.filter(
      (ks) => ks.is_valid_nlp && ks.is_approved_analyst
    ).length;
  });

  const canBuildLEL = computed(() => approvedKSCount.value > 0);
  const canGenerateFormalKB = computed(() => lelSymbols.value.length > 0);

  const symbolsByCategory = computed(() => {
    const groups: Record<LELCategory, LELSymbolItem[]> = {
      Sujeto: [],
      Verbo: [],
      Objeto: [],
      Estado: [],
    };
    for (const sym of lelSymbols.value) {
      if (groups[sym.category]) {
        groups[sym.category].push(sym);
      }
    }
    return groups;
  });

  function loadPreset(presetKey: "bank" | "agro" | "agroNormalized") {
    sourceInput.value = DOMAIN_PRESETS[presetKey].source;
    originalTextInput.value = DOMAIN_PRESETS[presetKey].text;
    errorMessage.value = null;
  }

  async function fetchProjects() {
    try {
      const list = await pipelineApi.listProjects(activeRole.value);
      if (Array.isArray(list)) {
        projects.value = list;
      }
    } catch {
      // Silencioso en arranque si aún no hay proyectos o API offline
    }
  }

  function selectProject(projectId: number | null) {
    activeProjectId.value = projectId;
    currentRequirement.value = null;
    ksReviews.value = {};
    lelSymbols.value = [];
    lelReviews.value = {};
    lsaSimilarPairs.value = [];
    lsaLowSampleWarning.value = false;
    lsaMode.value = null;
    formalKB.value = null;
    formalBlockedDetail.value = null;
    errorMessage.value = null;
    if (isStrictProject.value) {
      autoApproveValid.value = false;
    }
    activeStep.value = 0;
  }

  async function createProject(payload: {
    name: string;
    scope_description?: string;
    out_of_scope?: string;
    lsa_threshold?: number;
    strict_mode?: boolean;
  }): Promise<DomainProjectItem | null> {
    loading.value = true;
    errorMessage.value = null;
    try {
      const created = await pipelineApi.createProject(payload, activeRole.value);
      projects.value = [...projects.value, created];
      selectProject(created.id);
      return created;
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al crear proyecto de dominio.";
      return null;
    } finally {
      loading.value = false;
    }
  }

  async function checkBackendStatus() {
    try {
      const res = await pipelineApi.checkHealth();
      backendOnline.value = res.status === "ok";
      nlpCapabilities.value = res.nlp ?? null;
    } catch {
      backendOnline.value = false;
      nlpCapabilities.value = null;
    }
  }

  async function runQuickValidation() {
    if (!quickTestSentence.value.trim()) return;
    errorMessage.value = null;
    try {
      quickValidationResult.value = await pipelineApi.validateSentence(
        quickTestSentence.value,
        activeRole.value
      );
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al validar oración.";
    }
  }

  async function submitRequirementAndExtractKS() {
    if (!originalTextInput.value.trim()) return;
    loading.value = true;
    errorMessage.value = null;
    try {
      const created = await pipelineApi.createRequirement(
        {
          ...(activeProjectId.value !== null ? { project_id: activeProjectId.value } : {}),
          source: sourceInput.value,
          original_text: originalTextInput.value,
          model: selectedModel.value,
          auto_approve_valid: isStrictProject.value ? false : autoApproveValid.value,
        },
        activeRole.value
      );
      currentRequirement.value = created;
      formalBlockedDetail.value = null;
      showSUSPanel.value = false;
      activeStep.value = 1;
    } catch (err) {
      errorMessage.value =
        err instanceof Error
          ? err.message
          : "No se pudo procesar el requerimiento.";
    } finally {
      loading.value = false;
    }
  }

  async function rewriteAndRevalidateKS(ksId: number, sentenceText: string) {
    if (!currentRequirement.value || !sentenceText.trim()) return;
    loading.value = true;
    errorMessage.value = null;
    try {
      const updated = await pipelineApi.updateKernelSentence(
        ksId,
        sentenceText,
        activeRole.value
      );
      const idx = currentRequirement.value.kernel_sentences.findIndex(
        (k) => k.id === ksId
      );
      if (idx !== -1) {
        currentRequirement.value.kernel_sentences[idx] = updated;
      }
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al reescribir la KS.";
    } finally {
      loading.value = false;
    }
  }

  async function approveKS(ksId: number) {
    if (!currentRequirement.value) return;
    loading.value = true;
    errorMessage.value = null;
    try {
      const updated = await pipelineApi.approveKernelSentence(ksId, activeRole.value);
      const target = currentRequirement.value.kernel_sentences.find(
        (k) => k.id === ksId
      );
      if (target) {
        target.is_approved_analyst = updated.is_approved_analyst;
        if (updated.review_status) {
          target.review_status = updated.review_status;
        }
      }
    } catch (err) {
      errorMessage.value =
        err instanceof Error
          ? err.message
          : "Error al aprobar la Kernel Sentence.";
    } finally {
      loading.value = false;
    }
  }

  async function submitKSReview(
    ksId: number,
    decision: "comment" | "request_changes" | "approve",
    commentText: string
  ) {
    if (!currentRequirement.value || !commentText.trim()) return;
    loading.value = true;
    errorMessage.value = null;
    try {
      const res = await pipelineApi.addKernelSentenceReview(
        ksId,
        {
          author_name:
            activeRole.value === "admin"
              ? "Administrador del Proyecto"
              : activeAuthorName.value,
          decision,
          comment_text: commentText,
        },
        activeRole.value
      );
      const idx = currentRequirement.value.kernel_sentences.findIndex(
        (k) => k.id === ksId
      );
      if (idx !== -1) {
        currentRequirement.value.kernel_sentences[idx] = res.kernel_sentence;
      }
      ksReviews.value[ksId] = [...(ksReviews.value[ksId] || []), res.review];
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al registrar revisión.";
    } finally {
      loading.value = false;
    }
  }

  async function buildAndFetchLEL() {
    if (!canBuildLEL.value) {
      errorMessage.value =
        "Orden estricto: Debes aprobar al menos una Kernel Sentence válida antes de construir el LEL.";
      return;
    }
    loading.value = true;
    errorMessage.value = null;
    try {
      await pipelineApi.buildLEL(
        {
          requirement_id: currentRequirement.value?.id ?? null,
          ...(activeProjectId.value !== null ? { project_id: activeProjectId.value } : {}),
          require_analyst_approval: true,
        },
        activeRole.value
      );
      const lelData = await pipelineApi.getLEL(activeProjectId.value, activeRole.value);
      lelSymbols.value = lelData.symbols;
      lsaSimilarPairs.value = lelData.lsa_similar_pairs;
      lsaLowSampleWarning.value = Boolean(lelData.lsa_low_sample_warning);
      lsaMode.value = lelData.lsa_mode ?? null;
      formalBlockedDetail.value = null;
      showSUSPanel.value = false;
      activeStep.value = 2;
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al construir el LEL.";
    } finally {
      loading.value = false;
    }
  }

  async function updateSymbol(
    symbolId: number,
    payload: {
      category?: LELCategory;
      notion?: string;
      is_disambiguated?: boolean;
      selected_sense?: string;
    }
  ) {
    loading.value = true;
    errorMessage.value = null;
    try {
      const updated = await pipelineApi.updateLELSymbol(
        symbolId,
        payload,
        activeRole.value
      );
      const idx = lelSymbols.value.findIndex((s) => s.id === symbolId);
      if (idx !== -1) {
        lelSymbols.value[idx] = updated;
      }
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al actualizar símbolo LEL.";
    } finally {
      loading.value = false;
    }
  }

  async function createManualSymbol(payload: {
    lemma_name: string;
    category: LELCategory;
    notion?: string;
    behavioral_responses?: string[];
  }) {
    loading.value = true;
    errorMessage.value = null;
    try {
      await pipelineApi.createLELSymbol(
        {
          ...payload,
          ...(activeProjectId.value !== null ? { project_id: activeProjectId.value } : {}),
          is_disambiguated: true,
        },
        activeRole.value
      );
      const lelData = await pipelineApi.getLEL(activeProjectId.value, activeRole.value);
      lelSymbols.value = lelData.symbols;
      lsaSimilarPairs.value = lelData.lsa_similar_pairs;
      lsaLowSampleWarning.value = Boolean(lelData.lsa_low_sample_warning);
      lsaMode.value = lelData.lsa_mode ?? null;
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al crear símbolo LEL.";
    } finally {
      loading.value = false;
    }
  }

  async function submitLELReview(
    symbolId: number,
    decision: "comment" | "request_changes" | "approve",
    commentText: string
  ) {
    if (!commentText.trim()) return;
    loading.value = true;
    errorMessage.value = null;
    try {
      const res = await pipelineApi.addLELSymbolReview(
        symbolId,
        {
          author_name:
            activeRole.value === "admin"
              ? "Administrador del Proyecto"
              : activeAuthorName.value,
          decision,
          comment_text: commentText,
        },
        activeRole.value
      );
      const idx = lelSymbols.value.findIndex((s) => s.id === symbolId);
      if (idx !== -1) {
        lelSymbols.value[idx] = res.symbol;
      }
      lelReviews.value[symbolId] = [...(lelReviews.value[symbolId] || []), res.review];
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al registrar revisión LEL.";
    } finally {
      loading.value = false;
    }
  }

  async function generateFormalKB() {
    if (!canGenerateFormalKB.value) {
      errorMessage.value =
        "Orden estricto: Debes construir el LEL antes de generar la Base de Conocimiento Formal.";
      return;
    }
    loading.value = true;
    errorMessage.value = null;
    formalBlockedDetail.value = null;
    try {
      formalKB.value = await pipelineApi.getFormalKnowledgeBase(
        activeProjectId.value,
        undefined,
        activeRole.value
      );
      showSUSPanel.value = false;
      activeStep.value = 3;
    } catch (err) {
      if (
        err instanceof ApiHttpError &&
        err.status === 409 &&
        typeof err.detail === "object" &&
        err.detail !== null &&
        "guidelines_audit" in err.detail
      ) {
        formalBlockedDetail.value = err.detail as FormalStrictBlockedDetail;
        formalKB.value = null;
        showSUSPanel.value = false;
        activeStep.value = 3;
        errorMessage.value = err.message;
      } else {
        errorMessage.value =
          err instanceof Error
            ? err.message
            : "Error al generar la Base de Conocimiento Formal.";
      }
    } finally {
      loading.value = false;
    }
  }

  async function loadSUSData() {
    errorMessage.value = null;
    try {
      const [qRes, sumRes] = await Promise.all([
        pipelineApi.getSUSQuestions(activeRole.value),
        pipelineApi.getSUSSummary(activeProjectId.value, activeRole.value),
      ]);
      susQuestions.value = qRes.questions;
      susSummary.value = sumRes;
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al cargar evaluación SUS.";
    }
  }

  async function submitSUSEvaluation(participantName: string, responses: number[]) {
    loading.value = true;
    errorMessage.value = null;
    try {
      await pipelineApi.submitSUS(
        {
          ...(activeProjectId.value !== null ? { project_id: activeProjectId.value } : {}),
          participant_name: participantName,
          participant_role:
            activeRole.value === "admin"
              ? "Administrador del Proyecto"
              : "Analista / Experto del Dominio",
          responses,
        },
        activeRole.value
      );
      susSummary.value = await pipelineApi.getSUSSummary(
        activeProjectId.value,
        activeRole.value
      );
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al registrar evaluación SUS.";
    } finally {
      loading.value = false;
    }
  }

  return {
    activeStep,
    showSUSPanel,
    backendOnline,
    nlpCapabilities,
    activeRole,
    activeAuthorName,
    loading,
    errorMessage,
    projects,
    activeProjectId,
    activeProject,
    isStrictProject,
    sourceInput,
    originalTextInput,
    selectedModel,
    autoApproveValid,
    quickTestSentence,
    quickValidationResult,
    currentRequirement,
    ksReviews,
    lelSymbols,
    lelReviews,
    lsaSimilarPairs,
    lsaLowSampleWarning,
    lsaMode,
    formalKB,
    formalBlockedDetail,
    susQuestions,
    susSummary,
    approvedKSCount,
    canBuildLEL,
    canGenerateFormalKB,
    symbolsByCategory,
    loadPreset,
    fetchProjects,
    selectProject,
    createProject,
    checkBackendStatus,
    runQuickValidation,
    submitRequirementAndExtractKS,
    rewriteAndRevalidateKS,
    approveKS,
    submitKSReview,
    buildAndFetchLEL,
    updateSymbol,
    createManualSymbol,
    submitLELReview,
    generateFormalKB,
    loadSUSData,
    submitSUSEvaluation,
  };
});
