import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import App from "../src/App.vue";

describe("Frontend Methodology Compliance (NLP Badge, Rewriting, WSD, Formal Rules 1-4, SUS)", () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    setActivePinia(createPinia());
    mockFetch.mockReset();
    vi.stubGlobal("fetch", mockFetch);
  });

  it("muestra el badge NLP completo, delimitaciones y permite abrir y enviar la evaluación SUS", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        status: "ok",
        nlp: {
          spacy_model: "es_core_news_lg",
          spacy_pipes: ["parser", "morphologizer", "lemmatizer"],
          has_pos_and_dep: true,
          wordnet_spa_available: true,
          nlp_mode: "full",
        },
      }),
    });

    const wrapper = mount(App, {
      global: { plugins: [createPinia()] },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("NLP Completo (es_core_news_lg + WordNet)");
    expect(wrapper.text()).toContain("Alcance y Delimitaciones:");

    // Abrir panel SUS (GET /sus/questions + GET /sus/summary)
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          questions: [
            { id: 1, polarity: "positive", text: "Me gustaría utilizar este enfoque con frecuencia." },
            { id: 2, polarity: "negative", text: "Encuentro este enfoque innecesariamente complejo." },
            { id: 3, polarity: "positive", text: "Pensé que el enfoque era fácil de usar." },
            { id: 4, polarity: "negative", text: "Creo que necesitaría el apoyo de un técnico para poder utilizar este enfoque." },
            { id: 5, polarity: "positive", text: "Encontré que las diversas funciones de este enfoque estaban bien integradas." },
            { id: 6, polarity: "negative", text: "Pensé que había demasiada inconsistencia en este enfoque." },
            { id: 7, polarity: "positive", text: "Imagino que la mayoría de la gente aprendería a usar este enfoque muy rápidamente." },
            { id: 8, polarity: "negative", text: "Encuentro que el enfoque es muy enrevesado/costoso de usar." },
            { id: 9, polarity: "positive", text: "Me sentí muy seguro al utilizar el enfoque." },
            { id: 10, polarity: "negative", text: "Necesitaba aprender muchas cosas antes de poder empezar con este enfoque." },
          ],
          empirical_benchmark: {
            mean_score: 88.5,
            sample_size: 5,
            grade: "Excelente",
            reference: "McLellan et al. (2012)",
          },
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          count: 0,
          mean_score: null,
          overall_grade: null,
          empirical_benchmark: {
            mean_score: 88.5,
            sample_size: 5,
            grade: "Excelente",
            reference: "McLellan et al. (2012)",
          },
          evaluations: [],
        }),
      });

    const susBtn = wrapper.findAll("button").find((b) => b.text().includes("Evaluación SUS"));
    expect(susBtn).toBeDefined();
    await susBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Escala SUS (Sección 4.2 · Brooke, 1996)");
    expect(wrapper.text()).toContain("90 / 100");
    expect(wrapper.text()).toContain("88.5 / 100 — Excelente");

    // Guardar evaluación SUS
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          id: 1,
          participant_name: "Analista de Requisitos",
          sus_score: 90.0,
          usability_grade: "Excelente",
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          count: 1,
          mean_score: 90.0,
          overall_grade: "Excelente",
          empirical_benchmark: {
            mean_score: 88.5,
            sample_size: 5,
            grade: "Excelente",
            reference: "McLellan et al. (2012)",
          },
          evaluations: [
            {
              id: 1,
              participant_name: "Analista de Requisitos",
              participant_role: "Analista / Experto del Dominio",
              sus_score: 90.0,
              usability_grade: "Excelente",
            },
          ],
        }),
      });

    const saveSusBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Guardar Evaluación SUS"));
    await saveSusBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("90 / 100 — Excelente");
  });

  it("permite reescribir una KS bloqueada por voz pasiva y revalidarla con NLP en Etapa 1", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const wrapper = mount(App, {
      global: { plugins: [createPinia()] },
    });
    await flushPromises();

    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        id: 1,
        source: "Manual Bancario",
        original_text: "La cuenta es abierta.",
        kernel_sentences: [
          {
            id: 10,
            sentence_text: "La cuenta es abierta.",
            is_valid_nlp: false,
            nlp_errors: ["passive_voice"],
            rewriting_hints: ["Paso 2 (Pasiva → Activa): Recupera el agente ejecutor."],
            is_approved_analyst: false,
            review_status: "nlp_blocked",
          },
        ],
      }),
    });

    const extractBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Extraer y Validar KS con spaCy"));
    await extractBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Paso 2 (Pasiva → Activa)");
    const rewriteBtn = wrapper.findAll("button").find((b) => b.text() === "Reescribir");
    await rewriteBtn!.trigger("click");

    const editInput = wrapper.find("input[type='text']");
    await editInput.setValue("El cliente abre una cuenta.");

    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        id: 10,
        sentence_text: "El cliente abre una cuenta.",
        is_valid_nlp: true,
        nlp_errors: [],
        rewriting_hints: [],
        is_approved_analyst: false,
        review_status: "in_review",
      }),
    });

    const revalidateBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Revalidar con NLP"));
    await revalidateBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("El cliente abre una cuenta.");
    expect(wrapper.text()).toContain("Válida Sintácticamente (spaCy)");
    expect(wrapper.text()).toContain("Aprobar KS");
  });
});
