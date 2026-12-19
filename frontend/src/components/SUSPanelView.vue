<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { usePipelineStore } from "../stores/pipelineStore";

const store = usePipelineStore();
const participantName = ref<string>("Analista de Requisitos");
const answers = ref<number[]>([5, 1, 5, 2, 4, 1, 5, 1, 4, 2]);
const submittedMessage = ref<string | null>(null);

const previewScore = computed(() => {
  const odd =
    (answers.value[0] - 1) +
    (answers.value[2] - 1) +
    (answers.value[4] - 1) +
    (answers.value[6] - 1) +
    (answers.value[8] - 1);
  const even =
    (5 - answers.value[1]) +
    (5 - answers.value[3]) +
    (5 - answers.value[5]) +
    (5 - answers.value[7]) +
    (5 - answers.value[9]);
  return Math.round(2.5 * (odd + even) * 100) / 100;
});

const previewGrade = computed(() => {
  if (previewScore.value >= 85) return "Excelente";
  if (previewScore.value >= 70) return "Bueno";
  if (previewScore.value >= 50) return "Aceptable";
  return "Deficiente";
});

async function handleSubmit() {
  if (!participantName.value.trim()) return;
  await store.submitSUSEvaluation(participantName.value, [...answers.value]);
  submittedMessage.value = `Evaluación registrada (${previewScore.value} / 100 — ${previewGrade.value}).`;
}

onMounted(async () => {
  if (store.susQuestions.length === 0) {
    await store.loadSUSData();
  }
});
</script>

<template>
  <section class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2 p-4 rounded-lg border border-teal-800/60 bg-slate-900/80">
      <div>
        <h2 class="text-sm font-bold text-teal-300">
          Evaluación de Usabilidad — Escala SUS (Sección 4.2 · Brooke, 1996)
        </h2>
        <p class="text-xs text-slate-400">
          Cuestionario psicométrico de 10 ítems (escala Likert 1–5) con clasificación normativa de McLellan et al. (2012).
        </p>
      </div>
      <div class="text-right font-mono">
        <div class="text-lg font-bold text-teal-300">
          {{ previewScore }} / 100
        </div>
        <div class="text-xs text-slate-400">
          Vista previa: {{ previewGrade }}
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <!-- Formulario de 10 ítems -->
      <div class="lg:col-span-2 p-4 rounded-lg border border-slate-800 bg-slate-900/80 space-y-3">
        <label class="block text-xs space-y-1">
          <span class="text-slate-300 font-semibold">Nombre del participante</span>
          <input
            v-model="participantName"
            type="text"
            class="w-full px-3 py-1.5 rounded border border-slate-700 bg-slate-950 text-sm text-slate-100"
          />
        </label>

        <div class="space-y-2">
          <div
            v-for="(q, idx) in store.susQuestions"
            :key="q.id"
            class="p-2.5 rounded border border-slate-800 bg-slate-950 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
          >
            <span class="text-slate-200">
              <strong class="font-mono text-teal-400 mr-1.5">{{ q.id }}.</strong>
              {{ q.text }}
            </span>
            <div class="flex items-center gap-1.5 shrink-0">
              <button
                v-for="val in [1, 2, 3, 4, 5]"
                :key="val"
                type="button"
                @click="answers[idx] = val"
                class="w-7 h-7 rounded font-mono font-bold border transition"
                :class="
                  answers[idx] === val
                    ? 'bg-teal-600 border-teal-400 text-white'
                    : 'bg-slate-900 border-slate-700 text-slate-400 hover:bg-slate-800'
                "
              >
                {{ val }}
              </button>
            </div>
          </div>
        </div>

        <div class="flex items-center justify-between pt-2 border-t border-slate-800">
          <span v-if="submittedMessage" class="text-xs text-emerald-300 font-mono">
            ✓ {{ submittedMessage }}
          </span>
          <span v-else class="text-xs text-slate-400">
            1 = Totalmente en desacuerdo · 5 = Totalmente de acuerdo
          </span>
          <button
            type="button"
            :disabled="store.loading"
            @click="handleSubmit()"
            class="px-4 py-2 rounded-md bg-teal-600 hover:bg-teal-500 text-xs font-semibold text-white transition"
          >
            Guardar Evaluación SUS
          </button>
        </div>
      </div>

      <!-- Resumen acumulado y Benchmark empírico -->
      <div class="p-4 rounded-lg border border-slate-800 bg-slate-900/80 space-y-4 text-xs">
        <div class="font-semibold uppercase tracking-wider text-slate-400">
          Resultados Empíricos & Benchmark
        </div>

        <div class="p-3 rounded border border-slate-800 bg-slate-950 space-y-1">
          <div class="text-slate-400">Referencia del documento (Antonelli et al.):</div>
          <div class="text-base font-mono font-bold text-emerald-300">
            88.5 / 100 — Excelente
          </div>
          <div class="text-slate-500">
            Muestra n=5 · Rango Excelente (85–100, McLellan et al., 2012)
          </div>
        </div>

        <div v-if="store.susSummary" class="space-y-2">
          <div class="p-3 rounded border border-teal-800/60 bg-teal-950/20 space-y-1">
            <div class="text-slate-400">Promedio de esta instancia (n={{ store.susSummary.count }}):</div>
            <div class="text-base font-mono font-bold text-teal-300">
              {{
                store.susSummary.mean_score !== null
                  ? `${store.susSummary.mean_score} / 100 — ${store.susSummary.overall_grade}`
                  : "Sin evaluaciones registradas"
              }}
            </div>
          </div>

          <div v-if="store.susSummary.evaluations.length" class="space-y-1">
            <div class="text-slate-400 font-semibold">Historial de participantes:</div>
            <div
              v-for="ev in store.susSummary.evaluations"
              :key="ev.id"
              class="p-2 rounded bg-slate-950 border border-slate-800 flex items-center justify-between"
            >
              <span>{{ ev.participant_name }}</span>
              <span class="font-mono text-teal-300 font-semibold">
                {{ ev.sus_score }} ({{ ev.usability_grade }})
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
