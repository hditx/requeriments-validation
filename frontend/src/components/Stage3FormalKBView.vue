<script setup lang="ts">
import { ref } from "vue";
import { usePipelineStore } from "../stores/pipelineStore";
import { exportPlantUMLDesktop, isTauriDesktop } from "../utils/desktopBridge";
import FormalDiagramSvg from "./FormalDiagramSvg.vue";

const store = usePipelineStore();
const copied = ref(false);
const exportedPath = ref<string | null>(null);
const diagramTab = ref<"code" | "svg">("code");
const inDesktop = isTauriDesktop();

async function copyPlantUML() {
  if (!store.formalKB?.plantuml) return;
  await navigator.clipboard.writeText(store.formalKB.plantuml);
  copied.value = true;
  setTimeout(() => {
    copied.value = false;
  }, 2000);
}

async function savePlantUMLNative() {
  if (!store.formalKB?.plantuml) return;
  try {
    const saved = await exportPlantUMLDesktop(
      "lel_diagram.puml",
      store.formalKB.plantuml
    );
    if (saved) {
      exportedPath.value = saved;
    }
  } catch (err) {
    store.errorMessage =
      err instanceof Error ? err.message : "Error al exportar archivo PlantUML.";
  }
}
</script>

<template>
  <section class="space-y-4">
    <!-- Panel de bloqueo por strict_mode (HTTP 409 Conflict) -->
    <div
      v-if="store.formalBlockedDetail"
      data-testid="strict-blocked-panel"
      class="p-5 rounded-lg border border-amber-700/80 bg-amber-950/30 space-y-4 text-xs"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-bold text-amber-300">
            Paso 3 Bloqueado por Modo Estricto (HTTP 409)
          </h2>
          <p class="text-slate-300 mt-1">
            {{ store.formalBlockedDetail.message }}
          </p>
        </div>
        <button
          type="button"
          @click="store.activeStep = 2"
          class="px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white transition"
        >
          ← Corregir en Etapa 2 (Léxico LEL)
        </button>
      </div>

      <div
        v-if="store.formalBlockedDetail.guidelines_audit.violations.length > 0"
        class="p-3 rounded border border-rose-800 bg-rose-950/40 space-y-1.5 text-rose-200"
      >
        <div class="font-semibold text-rose-300">Violaciones de Guidelines detectadas:</div>
        <div
          v-for="(v, idx) in store.formalBlockedDetail.guidelines_audit.violations"
          :key="idx"
        >
          <strong>{{ v.guideline }}:</strong> {{ v.detail }}
        </div>
      </div>

      <div
        v-if="store.formalBlockedDetail.wsd_warnings.length > 0"
        class="p-3 rounded border border-amber-800 bg-slate-950/70 space-y-1.5 text-amber-200"
      >
        <div class="font-semibold text-amber-300">
          Símbolos polisémicos pendientes de desambiguación WSD (Regla NLP 6):
        </div>
        <div
          v-for="(w, idx) in store.formalBlockedDetail.wsd_warnings"
          :key="idx"
        >
          ⚠ <strong class="font-mono">{{ w.symbol }}</strong> ({{ w.category }}, {{ w.sense_count }} acepciones):
          {{ w.detail }}
        </div>
      </div>
    </div>

    <div
      v-else-if="!store.formalKB"
      class="p-6 rounded-lg border border-slate-800 bg-slate-900/60 text-center space-y-3"
    >
      <p class="text-sm text-slate-300">
        La Base de Conocimiento Formal aún no ha sido generada.
      </p>
      <button
        type="button"
        @click="store.activeStep = 2"
        class="px-4 py-2 rounded-md bg-indigo-600 text-xs font-semibold text-white"
      >
        ← Volver a Etapa 2 (Léxico LEL)
      </button>
    </div>

    <template v-else>
      <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <!-- Columna 1: Auditoría Guidelines 1-6 + WSD -->
        <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/80 space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Auditoría Guidelines LEL (1–6)
            </span>
            <span
              class="px-2 py-0.5 rounded text-xs font-semibold"
              :class="
                store.formalKB.guidelines_audit.is_valid
                  ? 'bg-emerald-950 text-emerald-300 border border-emerald-700'
                  : 'bg-rose-950 text-rose-300 border border-rose-700'
              "
            >
              {{
                store.formalKB.guidelines_audit.is_valid
                  ? "✓ Cumplimiento 100%"
                  : "✕ Violaciones detectadas"
              }}
            </span>
          </div>

          <ul class="space-y-1.5 text-xs text-slate-300">
            <li class="flex items-start gap-2">
              <span class="text-emerald-400 font-bold">✓</span>
              <span><strong>Guideline 1:</strong> Respuestas comportamentales como Oraciones Nucleares validadas.</span>
            </li>
            <li class="flex items-start gap-2">
              <span class="text-emerald-400 font-bold">✓</span>
              <span><strong>Guideline 2:</strong> Trazabilidad cruzada completa de lemas en el LEL.</span>
            </li>
            <li class="flex items-start gap-2">
              <span class="text-emerald-400 font-bold">✓</span>
              <span><strong>Guideline 3:</strong> Condicionales en formato <em>"Si [condición] entonces [acción]"</em>.</span>
            </li>
            <li class="flex items-start gap-2">
              <span class="text-emerald-400 font-bold">✓</span>
              <span><strong>Guideline 4:</strong> Toda condición referencia un símbolo de categoría <em>Estado</em>.</span>
            </li>
            <li class="flex items-start gap-2">
              <span class="text-emerald-400 font-bold">✓</span>
              <span><strong>Guideline 5:</strong> Negación <code>no</code> restringida a condición o prohibición categórica.</span>
            </li>
            <li class="flex items-start gap-2">
              <span class="text-emerald-400 font-bold">✓</span>
              <span><strong>Guideline 6:</strong> Conjunción <code>y</code> solo para sujetos/objetos con la misma acción.</span>
            </li>
          </ul>

          <div
            v-if="store.formalKB.guidelines_audit.violations.length > 0"
            class="p-2.5 rounded border border-rose-800 bg-rose-950/40 space-y-1 text-xs text-rose-300"
          >
            <div
              v-for="(v, i) in store.formalKB.guidelines_audit.violations"
              :key="i"
            >
              <strong>{{ v.guideline }}:</strong> {{ v.detail }}
            </div>
          </div>

          <div
            v-if="store.formalKB.guidelines_audit.wsd_warnings?.length"
            class="p-2.5 rounded border border-amber-800/70 bg-amber-950/30 space-y-1 text-xs text-amber-300"
          >
            <div class="font-semibold">Alertas WSD (Regla NLP 6 — Polisemia):</div>
            <div
              v-for="(w, idx) in store.formalKB.guidelines_audit.wsd_warnings"
              :key="idx"
            >
              ⚠ <strong>{{ w.symbol }}</strong> ({{ w.sense_count }} acepciones)
            </div>
          </div>

          <div class="pt-2 border-t border-slate-800 text-xs font-mono text-slate-400">
            Símbolos auditados: {{ store.formalKB.guidelines_audit.checked_symbols }} ·
            Respuestas: {{ store.formalKB.guidelines_audit.checked_responses }}
            <span v-if="store.formalKB.snapshot_id">
              · Snapshot DB #{{ store.formalKB.snapshot_id }}
            </span>
          </div>
        </div>

        <!-- Columna 2: Reglas Formales 1-4 (C, R, P, Tuplas Restringidas) + Hechos/Reglas -->
        <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/80 space-y-3">
          <div class="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Base de Conocimiento Formal (Reglas 1–4)
          </div>

          <!-- Reglas 1-4 estructuradas (Sección 5.1) -->
          <div v-if="store.formalKB.formal_model" class="space-y-2.5 text-xs">
            <div class="p-2.5 rounded-md bg-slate-950 border border-slate-800 space-y-1">
              <div class="text-indigo-300 font-semibold">
                Regla 1 — Conceptos C = S_LEL ∪ O_LEL:
              </div>
              <div class="font-mono text-slate-200">
                C = { {{ store.formalKB.formal_model.concepts.map((c) => c.display_name).join(", ") }} }
              </div>
            </div>

            <div
              v-if="store.formalKB.formal_model.relations.length"
              class="p-2.5 rounded-md bg-slate-950 border border-slate-800 space-y-1"
            >
              <div class="text-indigo-300 font-semibold">
                Regla 2 — Relaciones Dirigidas (R ⊆ C × C):
              </div>
              <div
                v-for="(rel, i) in store.formalKB.formal_model.relations"
                :key="i"
                class="font-mono text-cyan-300"
              >
                {{ rel.arrow_notation }}
              </div>
            </div>

            <div
              v-if="store.formalKB.formal_model.conditions.length"
              class="p-2.5 rounded-md bg-slate-950 border border-slate-800 space-y-1"
            >
              <div class="text-indigo-300 font-semibold">
                Regla 3 — Condiciones Lógicas (P):
              </div>
              <div
                v-for="(cond, i) in store.formalKB.formal_model.conditions"
                :key="i"
                class="font-mono text-amber-300"
              >
                {{ cond.formal_definition }}
              </div>
            </div>

            <div
              v-if="store.formalKB.formal_model.restricted_tuples.length"
              class="p-2.5 rounded-md bg-emerald-950/30 border border-emerald-700/60 space-y-1"
            >
              <div class="text-emerald-300 font-semibold">
                Regla 4 — Tuplas Restringidas (&lt;c₁, r, c₂&gt; | Pₑ):
              </div>
              <div
                v-for="(tup, i) in store.formalKB.formal_model.restricted_tuples"
                :key="i"
                class="font-mono font-bold text-emerald-200"
              >
                {{ tup.formal_tuple }}
              </div>
            </div>
          </div>

          <div class="space-y-2">
            <div class="text-xs text-slate-400 font-medium">Hechos Lógicos:</div>
            <pre class="p-2.5 rounded-md bg-slate-950 border border-slate-800 text-xs font-mono text-indigo-300 overflow-x-auto leading-relaxed">{{ store.formalKB.facts.join("\n") }}</pre>
          </div>

          <div class="space-y-2">
            <div class="text-xs text-slate-400 font-medium">Reglas de Producción Derivadas:</div>
            <div class="space-y-1.5">
              <div
                v-for="(rule, idx) in store.formalKB.rules"
                :key="idx"
                class="p-2.5 rounded-md bg-slate-950 border border-slate-800 text-xs space-y-1"
              >
                <div class="font-mono font-semibold text-emerald-300">
                  {{ rule.formal_expression }}
                </div>
                <div class="text-slate-400">
                  Origen KS #{{ rule.kernel_sentence_id }}: "{{ rule.source_sentence }}"
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Columna 3: Diagrama PlantUML + Vista Previa Visual SVG local -->
        <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/80 space-y-3 flex flex-col justify-between">
          <div class="space-y-2.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Diagrama Conceptual &amp; PlantUML
              </span>
              <div class="flex items-center gap-1.5">
                <button
                  v-if="inDesktop"
                  type="button"
                  @click="savePlantUMLNative()"
                  class="px-2.5 py-1 rounded border border-purple-600/80 bg-purple-950/60 hover:bg-purple-900/60 text-xs font-mono text-purple-200 transition"
                >
                  Guardar .puml (Tauri)
                </button>
                <button
                  type="button"
                  @click="copyPlantUML()"
                  class="px-2.5 py-1 rounded border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 transition"
                >
                  {{ copied ? "✓ Copiado" : "Copiar PlantUML" }}
                </button>
              </div>
            </div>

            <!-- Pestañas Código PlantUML vs Vista Previa SVG -->
            <div class="flex items-center gap-1 text-xs">
              <button
                type="button"
                @click="diagramTab = 'code'"
                class="px-2.5 py-1 rounded font-semibold transition"
                :class="
                  diagramTab === 'code'
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                "
              >
                Código PlantUML
              </button>
              <button
                v-if="store.formalKB.formal_model"
                type="button"
                data-testid="tab-svg-preview"
                @click="diagramTab = 'svg'"
                class="px-2.5 py-1 rounded font-semibold transition"
                :class="
                  diagramTab === 'svg'
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                "
              >
                Vista Previa SVG
              </button>
            </div>

            <div
              v-if="exportedPath"
              class="p-2 rounded border border-emerald-700/60 bg-emerald-950/40 text-xs font-mono text-emerald-300"
            >
              ✓ Archivo guardado nativamente: {{ exportedPath }}
            </div>

            <FormalDiagramSvg
              v-if="diagramTab === 'svg' && store.formalKB.formal_model"
              :formal-model="store.formalKB.formal_model"
            />
            <pre
              v-else
              class="p-3 rounded-md bg-slate-950 border border-slate-800 text-xs font-mono text-slate-200 overflow-x-auto leading-relaxed max-h-96"
            >{{ store.formalKB.plantuml }}</pre>
          </div>

          <div class="text-xs text-slate-400 pt-2 border-t border-slate-800">
            Conceptos <code>&lt;&lt;Sujeto&gt;&gt;</code>/<code>&lt;&lt;Objeto&gt;&gt;</code> como nodos, verbos como relaciones dirigidas y condiciones <code>&lt;&lt;Estado&gt;&gt;</code> como guardas <code>[Estado]</code>.
          </div>
        </div>
      </div>
    </template>
  </section>
</template>
