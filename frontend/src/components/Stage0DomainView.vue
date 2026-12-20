<script setup lang="ts">
import { usePipelineStore } from "../stores/pipelineStore";

const store = usePipelineStore();
</script>

<template>
  <section class="space-y-4">
    <!-- Panel de Alcance y Delimitaciones Metodológicas -->
    <div class="p-3.5 rounded-lg border border-indigo-900/60 bg-indigo-950/20 text-xs text-slate-300 flex flex-wrap items-center justify-between gap-2">
      <div>
        <strong class="text-indigo-300">Alcance y Delimitaciones:</strong>
        Dominio en <strong>español</strong> sin detalles prematuros de implementación ·
        Filtro NLP (<code>spaCy</code> + <code>WordNet</code>) actúa como <strong>árbitro sintáctico bloqueante</strong> (no inventa agentes elididos) ·
        Ollama es un <strong>asistente opcional de borrador</strong> (requiere validación humana).
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <!-- Panel izquierdo: Configuración de Ingesta -->
      <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/80 space-y-4">
        <div class="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Configuración de Ingesta (Paso 0)
        </div>

        <label class="block text-sm space-y-1">
          <span class="text-slate-300">Fuente documental</span>
          <input
            v-model="store.sourceInput"
            type="text"
            placeholder="Ej. Manual Bancario / Entrevista"
            class="w-full px-3 py-2 rounded-md border border-slate-700 bg-slate-950 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
          />
        </label>

        <label class="block text-sm space-y-1">
          <span class="text-slate-300">Modelo LLM Local (Ollama — Asistente Borrador)</span>
          <select
            v-model="store.selectedModel"
            class="w-full px-3 py-2 rounded-md border border-slate-700 bg-slate-950 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
          >
            <option value="llama3.1">llama3.1 (Salida JSON estricta)</option>
            <option value="qwen2.5">qwen2.5 (Salida JSON estricta)</option>
          </select>
        </label>

        <div class="space-y-1">
          <label
            class="flex items-center gap-2 text-sm cursor-pointer"
            :class="store.isStrictProject ? 'text-slate-500 cursor-not-allowed' : 'text-slate-300'"
          >
            <input
              v-model="store.autoApproveValid"
              type="checkbox"
              :disabled="store.isStrictProject"
              data-testid="auto-approve-checkbox"
              class="rounded border-slate-700 bg-slate-950 text-indigo-500 disabled:opacity-40"
            />
            <span>Auto-aprobar KS que pasen el filtro NLP</span>
          </label>
          <p
            v-if="store.isStrictProject"
            data-testid="strict-mode-notice"
            class="text-[11px] text-amber-300/90 leading-snug"
          >
            Deshabilitado por <strong>strict_mode</strong> del proyecto activo: toda KS requiere validación humana explícita.
          </p>
        </div>

        <div class="pt-2 border-t border-slate-800 space-y-2">
          <div class="text-xs text-slate-400">Cargar casos de estudio de regresión:</div>
          <div class="flex flex-wrap gap-2">
            <button
              type="button"
              @click="store.loadPreset('bank')"
              class="px-3 py-1.5 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-medium transition"
            >
              Caso Bancario
            </button>
            <button
              type="button"
              @click="store.loadPreset('agro')"
              class="px-3 py-1.5 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-medium transition"
            >
              Caso Agrícola
            </button>
            <button
              type="button"
              @click="store.loadPreset('agroNormalized')"
              class="px-3 py-1.5 rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-medium transition"
            >
              Agrícola Normalizado
            </button>
          </div>
        </div>
      </div>

      <!-- Panel derecho: Editor de Conocimiento del Dominio -->
      <div class="lg:col-span-2 p-4 rounded-lg border border-slate-800 bg-slate-900/80 flex flex-col justify-between space-y-4">
        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Conocimiento del Dominio en Lenguaje Natural
            </span>
            <span class="text-xs font-mono text-indigo-400">POST /requirements</span>
          </div>
          <textarea
            v-model="store.originalTextInput"
            rows="6"
            placeholder="Escribe aquí los requerimientos del dominio en lenguaje natural..."
            class="w-full p-3 rounded-md border border-slate-700 bg-slate-950 text-sm font-mono text-slate-100 leading-relaxed focus:outline-none focus:border-indigo-500"
          />
        </div>

        <div class="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-800">
          <span class="text-xs text-slate-400">
            Restricción metodológica: prohibido generar símbolos del LEL sin validar primero las Kernel Sentences.
          </span>
          <button
            type="button"
            :disabled="store.loading || !store.originalTextInput.trim()"
            @click="store.submitRequirementAndExtractKS()"
            class="px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-semibold text-white transition"
          >
            {{ store.loading ? "Procesando..." : "Extraer y Validar KS con spaCy →" }}
          </button>
        </div>
      </div>
    </div>

    <!-- Probador rápido de una oración aislada (POST /kernel-sentences/validate) -->
    <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/60 space-y-3">
      <div class="flex items-center justify-between">
        <span class="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Probador Sintáctico Rápido (Filtro Algorítmico spaCy — Reglas 1–5)
        </span>
        <span class="text-xs font-mono text-slate-400">POST /kernel-sentences/validate</span>
      </div>
      <div class="flex flex-col sm:flex-row gap-2">
        <input
          v-model="store.quickTestSentence"
          type="text"
          class="flex-1 px-3 py-2 rounded-md border border-slate-700 bg-slate-950 text-sm font-mono text-slate-100"
          placeholder="Prueba una oración (ej. 'La cuenta es abierta.' o 'El agricultor riega los tomates.')"
        />
        <button
          type="button"
          @click="store.runQuickValidation()"
          class="px-4 py-2 rounded-md border border-indigo-500/60 bg-indigo-950/60 hover:bg-indigo-900/60 text-xs font-semibold text-indigo-200 transition"
        >
          Validar Oración
        </button>
      </div>
      <div
        v-if="store.quickValidationResult"
        class="p-3 rounded-md border text-xs font-mono space-y-2"
        :class="
          store.quickValidationResult.is_valid
            ? 'border-emerald-700/60 bg-emerald-950/30 text-emerald-300'
            : 'border-rose-700/60 bg-rose-950/30 text-rose-300'
        "
      >
        <div class="flex items-center justify-between">
          <span>
            {{
              store.quickValidationResult.is_valid
                ? "✓ Oración Nuclear Válida (Sujeto explícito + Verbo único en voz activa)"
                : `✕ Rechazada por reglas NLP: ${store.quickValidationResult.errors.join(", ")}`
            }}
          </span>
          <span class="text-slate-400">
            {{ store.quickValidationResult.tokens.length }} tokens analizados
          </span>
        </div>
        <ul
          v-if="!store.quickValidationResult.is_valid && store.quickValidationResult.rewriting_hints?.length"
          class="list-disc list-inside text-amber-200 font-sans space-y-0.5 pt-1 border-t border-rose-800/50"
        >
          <li v-for="(hint, idx) in store.quickValidationResult.rewriting_hints" :key="idx">
            {{ hint }}
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>
