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

  it("gestiona proyectos con strict_mode, bloquea auto_approve_valid, muestra HTTP 409, permite Peer Review LEL y vista previa SVG", async () => {
    const calls: Array<{ url: string; method: string; headers: Record<string, string>; body?: string }> = [];

    mockFetch.mockImplementation(async (input: string, init?: RequestInit) => {
      const method = (init?.method || "GET").toUpperCase();
      const headers = (init?.headers as Record<string, string>) || {};
      calls.push({ url: input, method, headers, body: init?.body as string | undefined });

      if (input.endsWith("/health")) {
        return { ok: true, json: async () => ({ status: "ok" }) };
      }
      if (input.endsWith("/projects") && method === "GET") {
        return {
          ok: true,
          json: async () => [
            {
              id: 7,
              name: "Proyecto Bancario Estricto",
              scope_description: "Cuentas y retiros",
              out_of_scope: "UI",
              lsa_threshold: 0.75,
              strict_mode: true,
            },
          ],
        };
      }
      if (input.endsWith("/requirements") && method === "POST") {
        return {
          ok: true,
          json: async () => ({
            id: 1,
            project_id: 7,
            source: "Manual Bancario v2.1",
            original_text: "El cliente abre una cuenta.",
            kernel_sentences: [
              {
                id: 11,
                requirement_id: 1,
                sentence_text: "El cliente abre una cuenta.",
                is_valid_nlp: true,
                nlp_errors: [],
                is_approved_analyst: false,
                review_status: "draft",
              },
            ],
          }),
        };
      }
      if (input.includes("/kernel-sentences/11/approve")) {
        return {
          ok: true,
          json: async () => ({
            id: 11,
            sentence_text: "El cliente abre una cuenta.",
            is_valid_nlp: true,
            nlp_errors: [],
            is_approved_analyst: true,
            review_status: "approved",
          }),
        };
      }
      if (input.endsWith("/lel/build")) {
        return { ok: true, json: async () => ({ built_symbols_count: 3, symbols: [] }) };
      }
      if (input.includes("/lel?project_id=7") && method === "GET") {
        return {
          ok: true,
          json: async () => ({
            project_id: 7,
            lsa_mode: "bow_small_glossary",
            lsa_low_sample_warning: true,
            symbols: [
              {
                id: 101,
                project_id: 7,
                lemma_name: "cliente",
                category: "Sujeto",
                notion: "Titular bancario.",
                is_disambiguated: true,
                review_status: "draft",
                behavioral_responses: ["El cliente abre una cuenta."],
              },
              {
                id: 102,
                project_id: 7,
                lemma_name: "cuenta",
                category: "Objeto",
                notion: "Cuenta bancaria.",
                is_disambiguated: false,
                review_status: "draft",
                wsd: {
                  lemma: "cuenta",
                  category: "Objeto",
                  sense_count: 3,
                  is_polysemous: true,
                  needs_disambiguation: true,
                  warning: "El término 'cuenta' presenta 3 acepciones en WordNet.",
                  candidate_senses: [],
                },
                behavioral_responses: ["El cliente abre una cuenta."],
              },
            ],
            lsa_similar_pairs: [],
          }),
        };
      }
      if (input.includes("/lel/symbols/101/reviews") && method === "POST") {
        return {
          ok: true,
          json: async () => ({
            review: {
              id: 50,
              target_type: "lel",
              target_id: 101,
              author_name: "Administrador del Proyecto",
              decision: "approve",
              comment_text: "Símbolo validado.",
            },
            symbol: {
              id: 101,
              project_id: 7,
              lemma_name: "cliente",
              category: "Sujeto",
              notion: "Titular bancario.",
              is_disambiguated: true,
              review_status: "approved",
              behavioral_responses: ["El cliente abre una cuenta."],
            },
          }),
        };
      }
      if (input.includes("/formal/knowledge-base?project_id=7")) {
        // Primera vez devuelve 409 por polisemia WSD pendiente; segunda vez 200
        const formalCalls = calls.filter((c) => c.url.includes("/formal/knowledge-base")).length;
        if (formalCalls === 1) {
          return {
            ok: false,
            status: 409,
            json: async () => ({
              detail: {
                message: "Modo estricto activo: desambigua 'cuenta' antes de continuar.",
                guidelines_audit: {
                  is_valid: true,
                  violations: [],
                  wsd_warnings: [
                    {
                      symbol: "cuenta",
                      category: "Objeto",
                      sense_count: 3,
                      detail: "El término 'cuenta' presenta 3 acepciones en WordNet.",
                    },
                  ],
                  checked_symbols: 2,
                  checked_responses: 2,
                },
                wsd_warnings: [
                  {
                    symbol: "cuenta",
                    category: "Objeto",
                    sense_count: 3,
                    detail: "El término 'cuenta' presenta 3 acepciones en WordNet.",
                  },
                ],
              },
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            snapshot_id: 9,
            project_id: 7,
            facts: ["sujeto(cliente).", "objeto(cuenta)."],
            rules: [],
            formal_model: {
              concepts: [
                { id: "cliente", lemma: "cliente", display_name: "Cliente", category: "Sujeto", notion: "Titular" },
                { id: "cuenta", lemma: "cuenta", display_name: "Cuenta", category: "Objeto", notion: "Cuenta" },
              ],
              relations: [
                {
                  origin: "cliente",
                  relation: "abrir",
                  target: "cuenta",
                  formal_expression: "abrir(cliente, cuenta)",
                  arrow_notation: "(Cliente) —Abrir→ (Cuenta)",
                  source_sentence: "El cliente abre una cuenta.",
                  kernel_sentence_id: 11,
                },
              ],
              conditions: [],
              restricted_tuples: [],
            },
            guidelines_audit: {
              is_valid: true,
              violations: [],
              wsd_warnings: [],
              checked_symbols: 2,
              checked_responses: 2,
            },
            plantuml: "@startuml\ncliente --> cuenta : abrir\n@enduml",
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    });

    const wrapper = mount(App, {
      global: { plugins: [createPinia()] },
    });
    await flushPromises();

    // Cambiar a rol admin y seleccionar proyecto estricto #7
    await wrapper.find("[data-testid='role-selector']").setValue("admin");
    expect((wrapper.find("[data-testid='new-project-btn']").element as HTMLButtonElement).disabled).toBe(false);

    await wrapper.find("[data-testid='project-selector']").setValue("7");
    await flushPromises();

    // Verificar bloqueo visual de auto_approve_valid bajo strict_mode
    const autoCheckbox = wrapper.find("[data-testid='auto-approve-checkbox']").element as HTMLInputElement;
    expect(autoCheckbox.disabled).toBe(true);
    expect(wrapper.find("[data-testid='strict-mode-notice']").exists()).toBe(true);

    // Enviar requerimiento y verificar que viaja project_id=7 y X-User-Role: admin
    const extractBtn = wrapper.findAll("button").find((b) => b.text().includes("Extraer y Validar KS"));
    await extractBtn!.trigger("click");
    await flushPromises();

    const reqCall = calls.find((c) => c.url.endsWith("/requirements") && c.method === "POST");
    expect(reqCall).toBeDefined();
    expect(reqCall!.headers["X-User-Role"]).toBe("admin");
    expect(JSON.parse(reqCall!.body!).project_id).toBe(7);

    // Aprobar KS y construir LEL
    await wrapper.findAll("button").find((b) => b.text().includes("Aprobar KS"))!.trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("Construir Símbolos LEL"))!.trigger("click");
    await flushPromises();

    // Probar Peer Review sobre símbolo LEL 'cliente'
    const reviewBtn = wrapper.findAll("button").find((b) => b.text().startsWith("Review ("));
    await reviewBtn!.trigger("click");
    await wrapper.find("input[placeholder*='símbolo LEL']").setValue("Símbolo validado.");
    await wrapper.findAll("button").find((b) => b.text().includes("Registrar Review"))!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Símbolo validado.");

    // Intentar Paso 3 -> debe mostrar panel de bloqueo HTTP 409
    await wrapper.findAll("button").find((b) => b.text().includes("Generar Base de Conocimiento Formal"))!.trigger("click");
    await flushPromises();
    expect(wrapper.find("[data-testid='strict-blocked-panel']").exists()).toBe(true);
    expect(wrapper.text()).toContain("Paso 3 Bloqueado por Modo Estricto (HTTP 409)");

    // Volver a Etapa 2 y reintentar Paso 3 (segunda llamada devuelve 200) -> comprobar pestaña SVG
    await wrapper.findAll("button").find((b) => b.text().includes("Corregir en Etapa 2"))!.trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((b) => b.text().includes("Generar Base de Conocimiento Formal"))!.trigger("click");
    await flushPromises();

    await wrapper.find("[data-testid='tab-svg-preview']").trigger("click");
    expect(wrapper.find("[data-testid='formal-diagram-svg']").exists()).toBe(true);
    expect(wrapper.find("[data-testid='formal-diagram-svg']").text()).toContain("Cliente");
    expect(wrapper.find("[data-testid='formal-diagram-svg']").text()).toContain("abrir");
  });
});
