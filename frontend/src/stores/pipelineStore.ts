import { computed, ref } from "vue";
import { defineStore } from "pinia";
import { pipelineApi } from "../api/pipelineApi";
import type {
  FormalKnowledgeBase,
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

  // Etapa 2: Símbolos LEL y similitud LSA
  const lelSymbols = ref<LELSymbolItem[]>([]);
  const lsaSimilarPairs = ref<LSASimilarPair[]>([]);

  // Etapa 3: Base de Conocimiento Formal y PlantUML
  const formalKB = ref<FormalKnowledgeBase | null>(null);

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

  function loadPreset(presetKey: "bank" | "agro") {
    sourceInput.value = DOMAIN_PRESETS[presetKey].source;
    originalTextInput.value = DOMAIN_PRESETS[presetKey].text;
    errorMessage.value = null;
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
        quickTestSentence.value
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
      const created = await pipelineApi.createRequirement({
        source: sourceInput.value,
        original_text: originalTextInput.value,
        model: selectedModel.value,
        auto_approve_valid: autoApproveValid.value,
      });
      currentRequirement.value = created;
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
      const updated = await pipelineApi.updateKernelSentence(ksId, sentenceText);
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
      const updated = await pipelineApi.approveKernelSentence(ksId);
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
      const res = await pipelineApi.addKernelSentenceReview(ksId, {
        author_name:
          activeRole.value === "admin"
            ? "Administrador del Proyecto"
            : activeAuthorName.value,
        decision,
        comment_text: commentText,
      });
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
      await pipelineApi.buildLEL({
        requirement_id: currentRequirement.value?.id ?? null,
        require_analyst_approval: true,
      });
      const lelData = await pipelineApi.getLEL();
      lelSymbols.value = lelData.symbols;
      lsaSimilarPairs.value = lelData.lsa_similar_pairs;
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
      const updated = await pipelineApi.updateLELSymbol(symbolId, payload);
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
      await pipelineApi.createLELSymbol({
        ...payload,
        is_disambiguated: true,
      });
      const lelData = await pipelineApi.getLEL();
      lelSymbols.value = lelData.symbols;
      lsaSimilarPairs.value = lelData.lsa_similar_pairs;
    } catch (err) {
      errorMessage.value =
        err instanceof Error ? err.message : "Error al crear símbolo LEL.";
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
    try {
      formalKB.value = await pipelineApi.getFormalKnowledgeBase();
      showSUSPanel.value = false;
      activeStep.value = 3;
    } catch (err) {
      errorMessage.value =
        err instanceof Error
          ? err.message
          : "Error al generar la Base de Conocimiento Formal.";
    } finally {
      loading.value = false;
    }
  }

  async function loadSUSData() {
    errorMessage.value = null;
    try {
      const [qRes, sumRes] = await Promise.all([
        pipelineApi.getSUSQuestions(),
        pipelineApi.getSUSSummary(),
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
      await pipelineApi.submitSUS({
        participant_name: participantName,
        participant_role:
          activeRole.value === "admin"
            ? "Administrador del Proyecto"
            : "Analista / Experto del Dominio",
        responses,
      });
      susSummary.value = await pipelineApi.getSUSSummary();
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
    sourceInput,
    originalTextInput,
    selectedModel,
    autoApproveValid,
    quickTestSentence,
    quickValidationResult,
    currentRequirement,
    ksReviews,
    lelSymbols,
    lsaSimilarPairs,
    formalKB,
    susQuestions,
    susSummary,
    approvedKSCount,
    canBuildLEL,
    canGenerateFormalKB,
    symbolsByCategory,
    loadPreset,
    checkBackendStatus,
    runQuickValidation,
    submitRequirementAndExtractKS,
    rewriteAndRevalidateKS,
    approveKS,
    submitKSReview,
    buildAndFetchLEL,
    updateSymbol,
    createManualSymbol,
    generateFormalKB,
    loadSUSData,
    submitSUSEvaluation,
  };
});
