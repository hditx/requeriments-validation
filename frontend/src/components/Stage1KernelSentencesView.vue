<script setup lang="ts">
import { ref } from "vue";
import { usePipelineStore } from "../stores/pipelineStore";

const store = usePipelineStore();

const editingId = ref<number | null>(null);
const editText = ref<string>("");
const reviewingId = ref<number | null>(null);
const reviewComment = ref<string>("");
const reviewDecision = ref<"comment" | "request_changes" | "approve">("comment");

const ERROR_LABELS: Record<string, string> = {
  multiple_verbs: "Regla 1: Múltiples verbos conjugados (multiple_verbs)",
  missing_verb: "Regla 1: Ausencia de verbo conjugado (missing_verb)",
  passive_voice: "Regla 2: Voz pasiva detectada (passive_voice)",
  missing_explicit_subject: "Regla 3: Sin sujeto nominal explícito (missing_explicit_subject)",
  missing_object: "Regla 1: Estructura S+V+O incompleta sin objeto (missing_object)",
  modal_verb: "Regla 4: Verbo modal de incertidumbre (modal_verb)",
  non_declarative: "Característica 4: Oración no declarativa (non_declarative)",
  vague_negation: "Regla 5 / G5: Negación vaga o doble negación (vague_negation)",
  non_canonical_conditional: "Regla 3 / G3: Condicional no normalizada (non_canonical_conditional)",
};

function startEdit(ksId: number, currentText: string) {
  editingId.value = ksId;
  editText.value = currentText;
}

async function saveEdit(ksId: number) {
  await store.rewriteAndRevalidateKS(ksId, editText.value);
  editingId.value = null;
}

function toggleReview(ksId: number) {
  reviewingId.value = reviewingId.value === ksId ? null : ksId;
  reviewComment.value = "";
  reviewDecision.value = "comment";
}

async function sendReview(ksId: number) {
  if (!reviewComment.value.trim()) return;
  await store.submitKSReview(ksId, reviewDecision.value, reviewComment.value);
  reviewComment.value = "";
}
</script>

<template>
  <section class="space-y-4">
    <div
      v-if="!store.currentRequirement"
      class="p-6 rounded-lg border border-slate-800 bg-slate-900/60 text-center space-y-3"
    >
      <p class="text-sm text-slate-300">
        Aún no se ha procesado ningún requerimiento en esta sesión.
      </p>
      <button
        type="button"
        @click="store.activeStep = 0"
        class="px-4 py-2 rounded-md bg-indigo-600 text-xs font-semibold text-white"
      >
        ← Ir a Etapa 0 (Ingesta de Dominio)
      </button>
    </div>

    <template v-else>
      <div class="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg border border-slate-800 bg-slate-900/80 text-xs">
        <div>
          <span class="text-slate-400">Fuente:</span>
          <strong class="ml-1 text-slate-100">{{ store.currentRequirement.source }}</strong>
          <span class="mx-2 text-slate-600">|</span>
          <span class="text-slate-400">ID Requerimiento:</span>
          <span class="ml-1 font-mono text-indigo-400">#{{ store.currentRequirement.id }}</span>
        </div>
        <div class="font-mono font-semibold text-emerald-400">
          {{ store.approvedKSCount }} Kernel Sentence(s) aprobadas por el analista
        </div>
      </div>

      <!-- Lista de Kernel Sentences -->
      <div class="space-y-2.5">
        <div
          v-for="ks in store.currentRequirement.kernel_sentences"
          :key="ks.id"
          class="p-3.5 rounded-lg border border-slate-800 bg-slate-900/90 space-y-3"
        >
          <div class="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
            <div class="space-y-1.5 flex-1">
              <div v-if="editingId !== ks.id" class="text-sm font-medium text-slate-100">
                <span class="font-mono text-xs text-slate-400 mr-2">#{{ ks.id }}</span>
                {{ ks.sentence_text }}
              </div>

              <!-- Editor inline de reescritura iterativa (Sec. 1.3) -->
              <div v-else class="flex flex-col sm:flex-row gap-2">
                <input
                  v-model="editText"
                  type="text"
                  class="flex-1 px-3 py-1.5 rounded-md border border-indigo-500 bg-slate-950 text-sm font-mono text-slate-100"
                />
                <div class="flex gap-1.5">
                  <button
                    type="button"
                    :disabled="store.loading"
                    @click="saveEdit(ks.id)"
                    class="px-3 py-1.5 rounded-md bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
                  >
                    Revalidar con NLP
                  </button>
                  <button
                    type="button"
                    @click="editingId = null"
                    class="px-2.5 py-1.5 rounded-md border border-slate-700 bg-slate-800 text-xs text-slate-300"
                  >
                    Cancelar
                  </button>
                </div>
              </div>

              <div class="flex flex-wrap items-center gap-2 text-xs">
                <span
                  v-if="ks.is_valid_nlp"
                  class="px-2 py-0.5 rounded bg-emerald-950/70 border border-emerald-700/60 text-emerald-300 font-medium"
                >
                  ● Válida Sintácticamente (spaCy)
                </span>
                <template v-else>
                  <span
                    v-for="err in ks.nlp_errors"
                    :key="err"
                    class="px-2 py-0.5 rounded bg-rose-950/70 border border-rose-700/60 text-rose-300 font-medium"
                  >
                    ✕ {{ ERROR_LABELS[err] || err }}
                  </span>
                </template>
                <span
                  v-if="ks.review_status"
                  class="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-slate-300 font-mono text-[11px]"
                >
                  estado: {{ ks.review_status }}
                </span>
              </div>

              <!-- Pistas de reescritura (4 pasos de Sec. 1.3) -->
              <ul
                v-if="!ks.is_valid_nlp && ks.rewriting_hints?.length"
                class="list-disc list-inside text-xs text-amber-300/90 space-y-0.5 pt-1"
              >
                <li v-for="(hint, idx) in ks.rewriting_hints" :key="idx">
                  {{ hint }}
                </li>
              </ul>
            </div>

            <div class="shrink-0 flex flex-wrap items-center gap-2">
              <button
                type="button"
                @click="startEdit(ks.id, ks.sentence_text)"
                class="px-2.5 py-1.5 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 transition"
              >
                Reescribir
              </button>
              <button
                type="button"
                @click="toggleReview(ks.id)"
                class="px-2.5 py-1.5 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 transition"
              >
                Peer Review ({{ (store.ksReviews[ks.id] || []).length }})
              </button>
              <button
                v-if="ks.is_valid_nlp"
                type="button"
                :disabled="ks.is_approved_analyst || store.loading"
                @click="store.approveKS(ks.id)"
                class="px-3 py-1.5 rounded-md text-xs font-semibold border transition"
                :class="
                  ks.is_approved_analyst
                    ? 'bg-emerald-600 border-emerald-500 text-white cursor-default'
                    : 'bg-slate-800 hover:bg-indigo-600 border-slate-700 hover:border-indigo-500 text-slate-200 hover:text-white'
                "
              >
                {{ ks.is_approved_analyst ? "✓ Aprobada por Analista" : "Aprobar KS" }}
              </button>
              <span
                v-else
                class="px-3 py-1.5 rounded-md border border-slate-800 bg-slate-950 text-xs text-slate-400 cursor-not-allowed"
              >
                Bloqueada por Filtro NLP
              </span>
            </div>
          </div>

          <!-- Panel de Peer Review (Sección 4.1) -->
          <div
            v-if="reviewingId === ks.id"
            class="p-3 rounded-md border border-slate-800 bg-slate-950/80 space-y-2 text-xs"
          >
            <div class="font-semibold text-slate-300">
              Revisión entre Pares (Peer Review — Sec. 4.1)
            </div>
            <div v-if="(store.ksReviews[ks.id] || []).length" class="space-y-1">
              <div
                v-for="rev in store.ksReviews[ks.id]"
                :key="rev.id"
                class="p-2 rounded bg-slate-900 border border-slate-800 flex items-center justify-between gap-2"
              >
                <span>
                  <strong class="text-indigo-300">{{ rev.author_name }}</strong>:
                  {{ rev.comment_text }}
                </span>
                <span class="px-1.5 py-0.5 rounded bg-slate-800 font-mono text-[10px] text-slate-300">
                  {{ rev.decision }}
                </span>
              </div>
            </div>
            <div class="flex flex-col sm:flex-row gap-2">
              <select
                v-model="reviewDecision"
                class="px-2 py-1.5 rounded border border-slate-700 bg-slate-900 text-xs text-slate-200"
              >
                <option value="comment">Comentario</option>
                <option value="request_changes">Solicitar cambios</option>
                <option value="approve" :disabled="!ks.is_valid_nlp">Aprobar revisión</option>
              </select>
              <input
                v-model="reviewComment"
                type="text"
                placeholder="Observación de revisión entre pares..."
                class="flex-1 px-2.5 py-1.5 rounded border border-slate-700 bg-slate-900 text-xs text-slate-100"
              />
              <button
                type="button"
                @click="sendReview(ks.id)"
                class="px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
              >
                Registrar
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Barra de navegación inferior -->
      <div class="flex items-center justify-between pt-3 border-t border-slate-800">
        <button
          type="button"
          @click="store.activeStep = 0"
          class="px-3 py-2 rounded-md border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-medium text-slate-300"
        >
          ← Volver a Etapa 0
        </button>

        <button
          type="button"
          :disabled="!store.canBuildLEL || store.loading"
          @click="store.buildAndFetchLEL()"
          class="px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed text-xs font-semibold text-white transition"
        >
          {{
            store.loading
              ? "Construyendo LEL..."
              : "Construir Símbolos LEL desde KS Aprobadas (Paso 2) →"
          }}
        </button>
      </div>
    </template>
  </section>
</template>
