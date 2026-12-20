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

// Modal simple de creación de proyecto (habilitado en rol admin)
const showProjectModal = ref<boolean>(false);
const newProjectName = ref<string>("");
const newProjectScope = ref<string>("");
const newProjectOutOfScope = ref<string>("");
const newProjectLsa = ref<number>(0.75);
const newProjectStrict = ref<boolean>(true);

function goToStep(step: 0 | 1 | 2 | 3) {
  store.showSUSPanel = false;
  store.activeStep = step;
}

async function toggleSUS() {
  store.showSUSPanel = !store.showSUSPanel;
  if (store.showSUSPanel) {
    await store.loadSUSData();
  }
}

function handleProjectSelect(event: Event) {
  const val = (event.target as HTMLSelectElement).value;
  store.selectProject(val === "" ? null : Number(val));
}

async function handleCreateProject() {
  if (!newProjectName.value.trim()) return;
  const created = await store.createProject({
    name: newProjectName.value.trim(),
    scope_description: newProjectScope.value.trim() || undefined,
    out_of_scope: newProjectOutOfScope.value.trim() || undefined,
    lsa_threshold: newProjectLsa.value,
    strict_mode: newProjectStrict.value,
  });
  if (created) {
    newProjectName.value = "";
    newProjectScope.value = "";
    newProjectOutOfScope.value = "";
    newProjectLsa.value = 0.75;
    newProjectStrict.value = true;
    showProjectModal.value = false;
  }
}

onMounted(async () => {
  isDesktop.value = isTauriDesktop();
  if (isDesktop.value) {
    desktopInfo.value = await fetchDesktopRuntimeInfo();
  }
  await store.checkBackendStatus();
  if (store.backendOnline) {
    await store.fetchProjects();
  }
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

        <!-- Estado de Conexión Backend, NLP, Proyecto Activo, Rol, SUS y Stepper -->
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

          <!-- Selector de Proyecto Activo (aislamiento multi-proyecto) -->
          <div class="flex items-center gap-1.5">
            <select
              :value="store.activeProjectId ?? ''"
              aria-label="Proyecto activo"
              data-testid="project-selector"
              @change="handleProjectSelect"
              class="px-2 py-1 rounded-md border border-slate-700 bg-slate-800 text-xs text-slate-200 focus:outline-none focus:border-indigo-500"
            >
              <option value="">Proyecto: Global (sin aislar)</option>
              <option v-for="proj in store.projects" :key="proj.id" :value="proj.id">
                {{ proj.name }}{{ proj.strict_mode ? " [Estricto]" : "" }}
              </option>
            </select>

            <button
              type="button"
              :disabled="store.activeRole !== 'admin'"
              :title="
                store.activeRole === 'admin'
                  ? 'Crear nuevo proyecto de dominio'
                  : 'Cambia al rol Administrador para crear proyectos'
              "
              data-testid="new-project-btn"
              @click="showProjectModal = !showProjectModal"
              class="px-2 py-1 rounded-md border border-indigo-600/70 bg-indigo-950/60 hover:bg-indigo-900/60 disabled:opacity-40 disabled:cursor-not-allowed text-xs font-semibold text-indigo-200 transition"
            >
              + Nuevo Proyecto
            </button>
          </div>

          <select
            v-model="store.activeRole"
            aria-label="Rol activo"
            data-testid="role-selector"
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
              :disabled="!store.canGenerateFormalKB && !store.formalKB && !store.formalBlockedDetail"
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
      <!-- Panel/Modal inline para crear nuevo proyecto de dominio (Rol Administrador) -->
      <div
        v-if="showProjectModal"
        data-testid="create-project-modal"
        class="p-4 rounded-lg border border-indigo-700/70 bg-slate-900 space-y-3 text-xs"
      >
        <div class="flex items-center justify-between">
          <strong class="text-sm text-indigo-300">Nuevo Proyecto de Dominio (Administrador)</strong>
          <button
            type="button"
            @click="showProjectModal = false"
            class="text-slate-400 hover:text-white px-2"
          >
            ✕
          </button>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label class="space-y-1">
            <span class="text-slate-300 font-semibold">Nombre del proyecto</span>
            <input
              v-model="newProjectName"
              type="text"
              placeholder="Ej. Dominio Bancario Estricto"
              class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
            />
          </label>
          <label class="space-y-1">
            <span class="text-slate-300 font-semibold">Umbral LSA (0.1 – 1.0)</span>
            <input
              v-model.number="newProjectLsa"
              type="number"
              min="0.1"
              max="1.0"
              step="0.05"
              class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
            />
          </label>
          <label class="space-y-1">
            <span class="text-slate-300 font-semibold">Alcance del dominio</span>
            <input
              v-model="newProjectScope"
              type="text"
              placeholder="Ej. Gestión de cuentas, depósitos y retiros"
              class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
            />
          </label>
          <label class="space-y-1">
            <span class="text-slate-300 font-semibold">Fuera de alcance</span>
            <input
              v-model="newProjectOutOfScope"
              type="text"
              placeholder="Ej. Diseño de base de datos o UI"
              class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-slate-100"
            />
          </label>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
          <label class="flex items-center gap-2 text-slate-200 cursor-pointer">
            <input v-model="newProjectStrict" type="checkbox" class="rounded border-slate-700" />
            <span>
              <strong>Modo estricto (strict_mode):</strong> exige aprobación humana de KS y bloquea Paso 3 si hay violaciones o polisemia WSD pendiente.
            </span>
          </label>
          <button
            type="button"
            :disabled="store.loading || !newProjectName.trim()"
            @click="handleCreateProject()"
            class="px-4 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 font-semibold text-white"
          >
            Crear y Seleccionar Proyecto
          </button>
        </div>
      </div>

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
