<script setup lang="ts">
import { onMounted, ref } from "vue";
import { usePipelineStore } from "./stores/pipelineStore";
import {
  fetchDesktopRuntimeInfo,
  isTauriDesktop,
  type DesktopRuntimeInfo,
} from "./utils/desktopBridge";
import Stage0DomainView from "./components/Stage0DomainView.vue";
import Stage1KernelSentencesView from "./components/Stage1KernelSentencesView.vue";
import Stage2LELExplorerView from "./components/Stage2LELExplorerView.vue";
import Stage3FormalKBView from "./components/Stage3FormalKBView.vue";
import SUSPanelView from "./components/SUSPanelView.vue";

const store = usePipelineStore();
const isDesktop = ref<boolean>(false);
const desktopInfo = ref<DesktopRuntimeInfo | null>(null);

function goToStep(step: 0 | 1 | 2 | 3) {
  store.showSUSPanel = false;
  store.activeStep = step;
}

async function toggleSUS() {
  store.showSUSPanel = !store.showSUSPanel;
  if (store.showSUSPanel && store.susQuestions.length === 0) {
    await store.loadSUSData();
  }
}

onMounted(async () => {
  isDesktop.value = isTauriDesktop();
  if (isDesktop.value) {
    desktopInfo.value = await fetchDesktopRuntimeInfo();
  }
  await store.checkBackendStatus();
});
</script>

<template>
  <div class="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
    <!-- Barra Superior -->
    <header class="border-b border-slate-800 bg-slate-900/90 px-6 py-3.5">
      <div class="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <span class="px-2.5 py-1 rounded-md bg-indigo-600 text-xs font-bold uppercase tracking-wider text-white">
            Strict Pipeline
          </span>
          <span
            class="px-2 py-0.5 rounded border text-xs font-mono"
            :class="
              isDesktop
                ? 'border-purple-600/80 bg-purple-950/60 text-purple-200'
                : 'border-slate-700 bg-slate-800 text-slate-300'
            "
          >
            {{
              isDesktop
                ? `Escritorio ${desktopInfo?.runtime || 'Tauri v2'} (${desktopInfo?.platform || 'native'})`
                : "Modo Web"
            }}
          </span>
          <div>
            <h1 class="text-base font-bold text-slate-100">
              Ingeniería de Requerimientos Asistida por IA
            </h1>
            <p class="text-xs text-slate-400">
              Conocimiento del Dominio → Kernel Sentences → Léxico LEL → Base de Conocimiento Formal (Reglas 1–4)
            </p>
          </div>
        </div>

        <!-- Estado de Conexión Backend, NLP, Rol, SUS y Stepper -->
        <div class="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            @click="store.checkBackendStatus()"
            class="px-2.5 py-1 rounded-full border text-xs font-medium flex items-center gap-1.5"
            :class="
              store.backendOnline
                ? 'border-emerald-700/70 bg-emerald-950/50 text-emerald-300'
                : 'border-amber-700/70 bg-amber-950/50 text-amber-300'
            "
          >
            <span class="w-2 h-2 rounded-full" :class="store.backendOnline ? 'bg-emerald-400' : 'bg-amber-400'" />
            {{ store.backendOnline ? "API FastAPI Conectada" : "API Offline (Verifica puerto 8000)" }}
          </button>

          <span
            v-if="store.nlpCapabilities"
            class="px-2 py-1 rounded-full border text-[11px] font-mono"
            :class="
              store.nlpCapabilities.nlp_mode === 'full'
                ? 'border-cyan-700/70 bg-cyan-950/50 text-cyan-300'
                : 'border-amber-700/70 bg-amber-950/50 text-amber-300'
            "
          >
            {{
              store.nlpCapabilities.nlp_mode === "full"
                ? `NLP Completo (${store.nlpCapabilities.spacy_model} + WordNet)`
                : `NLP Degradado (${store.nlpCapabilities.spacy_model})`
            }}
          </span>

          <select
            v-model="store.activeRole"
            aria-label="Rol activo"
            class="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 text-xs text-slate-200 focus:outline-none focus:border-indigo-500"
          >
            <option value="analyst">Rol: Experto / Analista</option>
            <option value="admin">Rol: Administrador</option>
          </select>

          <button
            type="button"
            @click="toggleSUS()"
            class="px-2.5 py-1.5 rounded-md border text-xs font-semibold transition"
            :class="
              store.showSUSPanel
                ? 'border-teal-500 bg-teal-600 text-white'
                : 'border-slate-700 bg-slate-800 text-teal-300 hover:bg-slate-700'
            "
          >
            Evaluación SUS
          </button>

          <nav class="flex items-center gap-1 text-xs">
            <button
              type="button"
              @click="goToStep(0)"
              class="px-3 py-1.5 rounded-md font-semibold transition"
              :class="
                !store.showSUSPanel && store.activeStep === 0
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
              "
            >
              0. Dominio
            </button>
            <span class="text-slate-600">→</span>
            <button
              type="button"
              @click="goToStep(1)"
              class="px-3 py-1.5 rounded-md font-semibold transition"
              :class="
                !store.showSUSPanel && store.activeStep === 1
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
              "
            >
              1. Kernel Sentences
            </button>
            <span class="text-slate-600">→</span>
            <button
              type="button"
              :disabled="!store.canBuildLEL && store.lelSymbols.length === 0"
              @click="goToStep(2)"
              class="px-3 py-1.5 rounded-md font-semibold transition disabled:opacity-40 disabled:cursor-not-allowed"
              :class="
                !store.showSUSPanel && store.activeStep === 2
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
              "
            >
              2. Léxico LEL
            </button>
            <span class="text-slate-600">→</span>
            <button
              type="button"
              :disabled="!store.canGenerateFormalKB && !store.formalKB"
              @click="goToStep(3)"
              class="px-3 py-1.5 rounded-md font-semibold transition disabled:opacity-40 disabled:cursor-not-allowed"
              :class="
                !store.showSUSPanel && store.activeStep === 3
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
              "
            >
              3. Base Formal & UML
            </button>
          </nav>
        </div>
      </div>
    </header>

    <!-- Contenido Principal -->
    <main class="flex-1 max-w-7xl w-full mx-auto px-6 py-6 space-y-4">
      <div
        v-if="store.errorMessage"
        class="p-3 rounded-lg border border-rose-700 bg-rose-950/60 text-xs text-rose-200 flex items-center justify-between"
      >
        <span><strong>Error:</strong> {{ store.errorMessage }}</span>
        <button
          type="button"
          @click="store.errorMessage = null"
          class="text-rose-300 hover:text-white font-bold px-2"
        >
          ✕
        </button>
      </div>

      <SUSPanelView v-if="store.showSUSPanel" />
      <Stage0DomainView v-else-if="store.activeStep === 0" />
      <Stage1KernelSentencesView v-else-if="store.activeStep === 1" />
      <Stage2LELExplorerView v-else-if="store.activeStep === 2" />
      <Stage3FormalKBView v-else-if="store.activeStep === 3" />
    </main>
  </div>
</template>
