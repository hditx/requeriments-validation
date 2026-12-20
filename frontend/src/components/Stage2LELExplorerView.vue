<script setup lang="ts">
import { ref } from "vue";
import {
  LEL_GUIDING_QUESTIONS_FALLBACK,
  usePipelineStore,
} from "../stores/pipelineStore";
import type { LELCategory, LELSymbolItem } from "../types/pipeline";

const store = usePipelineStore();

const CATEGORIES: LELCategory[] = ["Sujeto", "Verbo", "Objeto", "Estado"];

// Edición de símbolo / Desambiguación WSD
const editingSymbolId = ref<number | null>(null);
const editNotion = ref<string>("");
const editCategory = ref<LELCategory>("Sujeto");
const editSense = ref<string>("");
const highlightedSymbol = ref<string | null>(null);

// Peer Review de símbolos LEL (Sección 4.1)
const reviewingSymbolId = ref<number | null>(null);
const lelReviewComment = ref<string>("");
const lelReviewDecision = ref<"comment" | "request_changes" | "approve">("comment");

// Alta manual de símbolo LEL con preguntas guía (Tabla 2.2)
const showCreateForm = ref<boolean>(false);
const newLemma = ref<string>("");
const newCategory = ref<LELCategory>("Sujeto");
const newNotion = ref<string>("");
const newResponse = ref<string>("");

function startEditSymbol(sym: LELSymbolItem) {
  editingSymbolId.value = sym.id;
  editNotion.value = sym.notion || "";
  editCategory.value = sym.category;
  editSense.value = sym.selected_sense || "";
}

async function saveSymbolEdit(symbolId: number) {
  await store.updateSymbol(symbolId, {
    category: editCategory.value,
    notion: editNotion.value,
    is_disambiguated: true,
    selected_sense: editSense.value || undefined,
  });
  editingSymbolId.value = null;
}

async function submitNewSymbol() {
  if (!newLemma.value.trim()) return;
  await store.createManualSymbol({
    lemma_name: newLemma.value,
    category: newCategory.value,
    notion: newNotion.value || undefined,
    behavioral_responses: newResponse.value.trim() ? [newResponse.value.trim()] : [],
  });
  newLemma.value = "";
  newNotion.value = "";
  newResponse.value = "";
  showCreateForm.value = false;
}

function toggleLELReview(symbolId: number) {
  reviewingSymbolId.value = reviewingSymbolId.value === symbolId ? null : symbolId;
  lelReviewComment.value = "";
  lelReviewDecision.value = "comment";
}

async function sendLELReview(symbolId: number) {
  if (!lelReviewComment.value.trim()) return;
  await store.submitLELReview(symbolId, lelReviewDecision.value, lelReviewComment.value);
  lelReviewComment.value = "";
}

function findLinkedSymbols(responseText: string): string[] {
  const lower = responseText.toLowerCase();
  return store.lelSymbols
    .map((s) => s.lemma_name)
    .filter((lemma) => lower.includes(lemma.toLowerCase()));
}
</script>

<template>
  <section class="space-y-4">
    <div
      v-if="store.lelSymbols.length === 0"
      class="p-6 rounded-lg border border-slate-800 bg-slate-900/60 text-center space-y-3"
    >
      <p class="text-sm text-slate-300">
        El Léxico Extendido del Lenguaje (LEL) aún no ha sido construido.
      </p>
      <button
        type="button"
        @click="store.activeStep = 1"
        class="px-4 py-2 rounded-md bg-indigo-600 text-xs font-semibold text-white"
      >
        ← Volver a Etapa 1 (Aprobar Kernel Sentences)
      </button>
    </div>

    <template v-else>
      <!-- Barra superior de curación LEL -->
      <div class="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg border border-slate-800 bg-slate-900/80 text-xs">
        <div class="text-slate-300">
          <strong>Curación LEL (Tabla 2.2 + Regla NLP 6 WSD):</strong>
          Edita nociones, confirma acepciones polisémicas y navega la red hipertextual cerrada (Guideline 2).
        </div>
        <button
          type="button"
          @click="showCreateForm = !showCreateForm"
          class="px-3 py-1.5 rounded-md border border-indigo-500/60 bg-indigo-950/60 hover:bg-indigo-900/60 text-xs font-semibold text-indigo-200 transition"
        >
          {{ showCreateForm ? "Cerrar formulario" : "+ Curar Símbolo LEL Manual" }}
        </button>
      </div>

      <!-- Formulario de alta manual guiado por Tabla 2.2 -->
      <div
        v-if="showCreateForm"
        class="p-4 rounded-lg border border-indigo-800/60 bg-slate-900/90 space-y-3 text-xs"
      >
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label class="space-y-1">
            <span class="text-slate-300 font-semibold">Símbolo (Lema)</span>
            <input
              v-model="newLemma"
              type="text"
              placeholder="Ej. saldo positivo, retirar, cliente"
              class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
            />
          </label>
          <label class="space-y-1">
            <span class="text-slate-300 font-semibold">Categoría LEL</span>
            <select
              v-model="newCategory"
              class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
            >
              <option v-for="c in CATEGORIES" :key="c" :value="c">{{ c }}</option>
            </select>
          </label>
        </div>
        <label class="block space-y-1">
          <span class="text-slate-300 font-semibold">
            Noción — <em class="text-indigo-300">{{ LEL_GUIDING_QUESTIONS_FALLBACK[newCategory].notion }}</em>
          </span>
          <input
            v-model="newNotion"
            type="text"
            placeholder="Denotación estática del símbolo en el dominio..."
            class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
          />
        </label>
        <label class="block space-y-1">
          <span class="text-slate-300 font-semibold">
            Respuesta Comportamental (Guideline 1) —
            <em class="text-indigo-300">{{ LEL_GUIDING_QUESTIONS_FALLBACK[newCategory].behavioral_responses }}</em>
          </span>
          <input
            v-model="newResponse"
            type="text"
            placeholder="Oración nuclear válida (ej. 'El saldo es mayor o igual a cero.')"
            class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 font-mono text-slate-100"
          />
        </label>
        <div class="flex justify-end">
          <button
            type="button"
            :disabled="store.loading || !newLemma.trim()"
            @click="submitNewSymbol()"
            class="px-4 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
          >
            Guardar Símbolo Validado
          </button>
        </div>
      </div>

      <!-- Cuadrícula de las 4 categorías del LEL -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div
          v-for="cat in CATEGORIES"
          :key="cat"
          class="p-3.5 rounded-lg border border-slate-800 bg-slate-900/80 space-y-3"
        >
          <div class="border-b border-slate-800 pb-2 space-y-1">
            <div class="flex items-center justify-between">
              <span class="text-xs font-bold uppercase tracking-wider text-indigo-400">
                {{ cat }}
              </span>
              <span class="px-2 py-0.5 rounded bg-slate-800 text-xs font-mono text-slate-300">
                {{ store.symbolsByCategory[cat].length }}
              </span>
            </div>
            <p class="text-[11px] text-slate-400 leading-snug">
              {{ LEL_GUIDING_QUESTIONS_FALLBACK[cat].notion }}
            </p>
          </div>

          <div class="space-y-2">
            <div
              v-for="sym in store.symbolsByCategory[cat]"
              :key="sym.id"
              class="p-2.5 rounded-md border bg-slate-950 space-y-1.5 text-xs transition"
              :class="
                highlightedSymbol === sym.lemma_name
                  ? 'border-indigo-500 ring-1 ring-indigo-500'
                  : 'border-slate-800'
              "
            >
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-1.5 flex-wrap">
                  <span class="font-mono font-bold text-slate-100">
                    {{ sym.lemma_name }}
                  </span>
                  <span
                    v-if="sym.review_status"
                    class="px-1.5 py-0.2 rounded bg-slate-800 text-[10px] font-mono text-slate-300"
                  >
                    {{ sym.review_status }}
                  </span>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    @click="toggleLELReview(sym.id)"
                    class="text-[11px] text-cyan-400 hover:text-cyan-300"
                  >
                    Review ({{ (store.lelReviews[sym.id] || []).length }})
                  </button>
                  <button
                    type="button"
                    @click="startEditSymbol(sym)"
                    class="text-[11px] text-indigo-400 hover:text-indigo-300"
                  >
                    Editar / WSD
                  </button>
                </div>
              </div>

              <!-- Alerta de polisemia WSD (Regla NLP 6) -->
              <div
                v-if="sym.wsd?.needs_disambiguation"
                class="p-1.5 rounded border border-amber-700/60 bg-amber-950/30 text-[11px] text-amber-300"
              >
                ⚠ Polisemia ({{ sym.wsd.sense_count }} acepciones WordNet) — Confirmar Noción
              </div>

              <!-- Editor inline de Noción + WSD -->
              <div
                v-if="editingSymbolId === sym.id"
                class="p-2 rounded border border-indigo-700/60 bg-slate-900 space-y-2"
              >
                <select
                  v-model="editCategory"
                  class="w-full px-2 py-1 rounded border border-slate-700 bg-slate-950 text-xs text-slate-200"
                >
                  <option v-for="c in CATEGORIES" :key="c" :value="c">{{ c }}</option>
                </select>
                <textarea
                  v-model="editNotion"
                  rows="2"
                  class="w-full px-2 py-1 rounded border border-slate-700 bg-slate-950 text-xs text-slate-100"
                />
                <select
                  v-if="sym.wsd?.candidate_senses?.length"
                  v-model="editSense"
                  class="w-full px-2 py-1 rounded border border-slate-700 bg-slate-950 text-[11px] text-slate-300"
                >
                  <option value="">Seleccionar acepción WordNet (opcional)</option>
                  <option
                    v-for="s in sym.wsd.candidate_senses"
                    :key="s.synset"
                    :value="s.synset"
                  >
                    {{ s.synset }}: {{ s.definition }}
                  </option>
                </select>
                <div class="flex gap-1.5 justify-end">
                  <button
                    type="button"
                    @click="editingSymbolId = null"
                    class="px-2 py-1 rounded border border-slate-700 text-[11px] text-slate-300"
                  >
                    Cancelar
                  </button>
                  <button
                    type="button"
                    @click="saveSymbolEdit(sym.id)"
                    class="px-2 py-1 rounded bg-emerald-600 text-[11px] font-semibold text-white"
                  >
                    Confirmar
                  </button>
                </div>
              </div>

              <p v-else class="text-slate-400 leading-relaxed">
                <strong class="text-slate-300">Noción:</strong>
                {{ sym.notion || "Sin noción definida" }}
              </p>

              <div class="pt-1 border-t border-slate-900 space-y-1">
                <div class="text-slate-400 font-semibold">
                  Respuestas Comportamentales (G1):
                </div>
                <ul class="list-disc list-inside text-slate-300 space-y-1">
                  <li v-for="(resp, idx) in sym.behavioral_responses" :key="idx">
                    {{ resp }}
                    <div class="flex flex-wrap gap-1 mt-0.5 pl-3">
                      <button
                        v-for="refSym in findLinkedSymbols(resp)"
                        :key="refSym"
                        type="button"
                        @click="highlightedSymbol = refSym"
                        class="px-1.5 py-0.2 rounded bg-indigo-950/70 border border-indigo-800/70 text-[10px] font-mono text-indigo-300 hover:bg-indigo-800/70"
                      >
                        ↗ {{ refSym }}
                      </button>
                    </div>
                  </li>
                </ul>
              </div>
              <!-- Panel desplegable de Peer Review para el símbolo LEL -->
              <div
                v-if="reviewingSymbolId === sym.id"
                class="p-2 rounded border border-cyan-800/60 bg-slate-900 space-y-2 text-[11px]"
              >
                <div class="font-semibold text-cyan-300">Peer Review LEL (Sec. 4.1)</div>
                <div v-if="(store.lelReviews[sym.id] || []).length" class="space-y-1">
                  <div
                    v-for="rev in store.lelReviews[sym.id]"
                    :key="rev.id"
                    class="p-1.5 rounded bg-slate-950 border border-slate-800 flex items-center justify-between gap-1"
                  >
                    <span>
                      <strong class="text-indigo-300">{{ rev.author_name }}</strong>:
                      {{ rev.comment_text }}
                    </span>
                    <span class="px-1 py-0.2 rounded bg-slate-800 font-mono text-[10px] text-slate-300">
                      {{ rev.decision }}
                    </span>
                  </div>
                </div>
                <select
                  v-model="lelReviewDecision"
                  class="w-full px-2 py-1 rounded border border-slate-700 bg-slate-950 text-[11px] text-slate-200"
                >
                  <option value="comment">Comentario</option>
                  <option value="request_changes">Solicitar cambios</option>
                  <option value="approve">Aprobar símbolo</option>
                </select>
                <input
                  v-model="lelReviewComment"
                  type="text"
                  placeholder="Observación sobre el símbolo LEL..."
                  class="w-full px-2 py-1 rounded border border-slate-700 bg-slate-950 text-[11px] text-slate-100"
                />
                <div class="flex justify-end">
                  <button
                    type="button"
                    @click="sendLELReview(sym.id)"
                    class="px-2.5 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-[11px] font-semibold text-white"
                  >
                    Registrar Review
                  </button>
                </div>
              </div>
            </div>

            <div
              v-if="store.symbolsByCategory[cat].length === 0"
              class="text-xs text-slate-400 italic py-3 text-center"
            >
              Sin símbolos en esta categoría
            </div>
          </div>
        </div>
      </div>

      <!-- Panel de Similitud Semántica LSA (gensim) -->
      <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
        <div class="space-y-1">
          <div class="font-semibold text-slate-200">
            Análisis Semántico LSA (gensim) & WordNet (NLTK)
          </div>
          <p v-if="store.lsaLowSampleWarning" class="text-[11px] text-cyan-300/90">
            ℹ Glosario pequeño (&lt;5 símbolos): usando similitud coseno BoW directa para evitar falsos positivos de SVD.
          </p>
          <p v-if="store.lsaSimilarPairs.length === 0" class="text-slate-400">
            ✓ No se detectaron símbolos redundantes o superpuestos por encima del umbral configurado.
          </p>
          <ul v-else class="space-y-1 text-amber-300">
            <li v-for="(pair, idx) in store.lsaSimilarPairs" :key="idx">
              ⚠ Posible solapamiento semántico:
              <strong class="font-mono">{{ pair.symbol_a }}</strong> ({{ pair.category_a }}) ↔
              <strong class="font-mono">{{ pair.symbol_b }}</strong> ({{ pair.category_b }}) —
              Similitud LSA: {{ pair.similarity }}
            </li>
          </ul>
        </div>

        <button
          type="button"
          :disabled="!store.canGenerateFormalKB || store.loading"
          @click="store.generateFormalKB()"
          class="px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white shrink-0 transition"
        >
          {{
            store.loading
              ? "Generando Base Formal..."
              : "Generar Base de Conocimiento Formal & PlantUML (Paso 3) →"
          }}
        </button>
      </div>
    </template>
  </section>
</template>
