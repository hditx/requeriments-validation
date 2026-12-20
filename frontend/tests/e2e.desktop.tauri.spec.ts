import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { clearMocks, mockIPC } from "@tauri-apps/api/mocks";
import App from "../src/App.vue";

describe("Desktop End-to-End Flow (Tauri v2 Native Runtime + IPC + Strict Pipeline)", () => {
  const mockFetch = vi.fn();
  const ipcCalls: Array<{ cmd: string; payload: Record<string, unknown> }> = [];

  beforeEach(() => {
    setActivePinia(createPinia());
    mockFetch.mockReset();
    ipcCalls.length = 0;
    vi.stubGlobal("fetch", mockFetch);

    // Activar el runtime simulado oficial de Tauri v2 (window.__TAURI_INTERNALS__)
    mockIPC((cmd, payload) => {
      ipcCalls.push({
        cmd,
        payload: (payload as Record<string, unknown>) || {},
      });

      if (cmd === "get_desktop_runtime_info") {
        return {
          platform: "linux",
          runtime: "Tauri v2",
          version: "1.0.0",
        };
      }

      if (cmd === "plugin:dialog|save") {
        return "/home/hditx/Documentos/lel_diagram.puml";
      }

      if (cmd === "export_plantuml_file") {
        const args = payload as { filename: string; content: string; targetPath?: string };
        return args.targetPath || `/tmp/${args.filename}`;
      }

      return null;
    });
  });

  afterEach(() => {
    clearMocks();
  });

  it("detecta el runtime de escritorio Tauri v2 e invoca el comando Rust get_desktop_runtime_info vía IPC", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const wrapper = mount(App, {
      global: {
        plugins: [createPinia()],
      },
    });
    await flushPromises();

    // Verificar que se invocó el comando IPC de Rust al montar la ventana de escritorio
    expect(ipcCalls.some((c) => c.cmd === "get_desktop_runtime_info")).toBe(true);
    expect(wrapper.text()).toContain("Escritorio Tauri v2 (linux)");
    expect(wrapper.text()).toContain("API FastAPI Conectada");
  });

  it("ejecuta el flujo End-to-End completo en Modo Escritorio (Caso Agrícola) y exporta nativamente el archivo .puml mediante IPC de Tauri v2", async () => {
    // 1. GET /health
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const wrapper = mount(App, {
      global: {
        plugins: [createPinia()],
      },
    });
    await flushPromises();

    // Seleccionar Caso Agrícola en Etapa 0
    const agroBtn = wrapper
      .findAll("button")
      .find((b) => b.text() === "Caso Agrícola");
    expect(agroBtn).toBeDefined();
    await agroBtn!.trigger("click");

    // 2. POST /requirements (Etapa 0 -> Etapa 1)
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        id: 2,
        source: "Manual de Invernadero Agrícola",
        original_text:
          "El agricultor riega los tomates. El agricultor evalúa la temperatura. Se riega los tomates.",
        kernel_sentences: [
          {
            id: 10,
            sentence_text: "El agricultor riega los tomates.",
            is_valid_nlp: true,
            nlp_errors: [],
            is_approved_analyst: false,
          },
          {
            id: 11,
            sentence_text: "El agricultor evalúa la temperatura.",
            is_valid_nlp: true,
            nlp_errors: [],
            is_approved_analyst: false,
          },
          {
            id: 12,
            sentence_text: "Se riega los tomates.",
            is_valid_nlp: false,
            nlp_errors: ["missing_explicit_subject"],
            is_approved_analyst: false,
          },
        ],
      }),
    });

    const extractBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Extraer y Validar KS con spaCy"));
    await extractBtn!.trigger("click");
    await flushPromises();

    // Verificar que "Se riega los tomates." es bloqueada por Regla 3 en la ventana de escritorio
    expect(wrapper.text()).toContain(
      "Regla 3: Sin sujeto nominal explícito (missing_explicit_subject)"
    );

    // 3. Aprobar las 2 KS válidas (POST /kernel-sentences/{id}/approve)
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          id: 10,
          sentence_text: "El agricultor riega los tomates.",
          is_valid_nlp: true,
          is_approved_analyst: true,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          id: 11,
          sentence_text: "El agricultor evalúa la temperatura.",
          is_valid_nlp: true,
          is_approved_analyst: true,
        }),
      });

    const approveBtns = wrapper
      .findAll("button")
      .filter((b) => b.text() === "Aprobar KS");
    expect(approveBtns.length).toBe(2);
    await approveBtns[0].trigger("click");
    await flushPromises();
    await approveBtns[1].trigger("click");
    await flushPromises();

    // 4. Construir LEL (POST /lel/build + GET /lel -> Etapa 2)
    const agroSymbols = [
      {
        id: 1,
        lemma_name: "agricultor",
        category: "Sujeto",
        notion: "Actor o entidad activa del dominio: 'agricultor'.",
        behavioral_responses: [
          "El agricultor riega los tomates.",
          "El agricultor evalúa la temperatura.",
        ],
      },
      {
        id: 2,
        lemma_name: "regar",
        category: "Verbo",
        notion: "Acción o proceso ejecutado en el dominio: 'regar'.",
        behavioral_responses: ["El agricultor riega los tomates."],
      },
      {
        id: 3,
        lemma_name: "evaluar",
        category: "Verbo",
        notion: "Acción o proceso ejecutado en el dominio: 'evaluar'.",
        behavioral_responses: ["El agricultor evalúa la temperatura."],
      },
      {
        id: 4,
        lemma_name: "tomate",
        category: "Objeto",
        notion: "Entidad pasiva o recurso del dominio: 'tomate'.",
        behavioral_responses: ["El agricultor riega los tomates."],
      },
      {
        id: 5,
        lemma_name: "temperatura",
        category: "Objeto",
        notion: "Entidad pasiva o recurso del dominio: 'temperatura'.",
        behavioral_responses: ["El agricultor evalúa la temperatura."],
      },
    ];

    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          built_symbols_count: 5,
          symbols: agroSymbols,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          symbols: agroSymbols,
          lsa_similar_pairs: [],
        }),
      });

    const buildLelBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Construir Símbolos LEL desde KS Aprobadas"));
    await buildLelBtn!.trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("agricultor");
    expect(wrapper.text()).toContain("temperatura");

    // 5. Generar Base de Conocimiento Formal (GET /formal/knowledge-base -> Etapa 3)
    const expectedPlantUml =
      '@startuml\nclass "agricultor" as agricultor <<Sujeto>>\nclass "tomate" as tomate <<Objeto>>\nagricultor --> tomate : regar\n@enduml';

    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        snapshot_id: 2,
        facts: [
          "sujeto(agricultor).",
          "verbo(regar).",
          "verbo(evaluar).",
          "objeto(tomate).",
          "objeto(temperatura).",
        ],
        rules: [
          {
            kernel_sentence_id: 10,
            type: "declarative_assertion",
            condition: null,
            consequence: "regar(agricultor, tomate)",
            formal_expression: "regar(agricultor, tomate)",
            source_sentence: "El agricultor riega los tomates.",
          },
        ],
        guidelines_audit: {
          is_valid: true,
          violations: [],
          checked_symbols: 5,
          checked_responses: 6,
        },
        plantuml: expectedPlantUml,
      }),
    });

    const genFormalBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Generar Base de Conocimiento Formal & PlantUML"));
    await genFormalBtn!.trigger("click");
    await flushPromises();

    // 6. Probar botón exclusivo de Escritorio: "Guardar .puml (Tauri)" vía IPC Rust
    const saveDesktopBtn = wrapper
      .findAll("button")
      .find((b) => b.text().includes("Guardar .puml (Tauri)"));
    expect(saveDesktopBtn).toBeDefined();
    await saveDesktopBtn!.trigger("click");
    await flushPromises();

    const dialogCall = ipcCalls.find((c) => c.cmd === "plugin:dialog|save");
    expect(dialogCall).toBeDefined();

    const exportCall = ipcCalls.find((c) => c.cmd === "export_plantuml_file");
    expect(exportCall).toBeDefined();
    expect(exportCall!.payload.filename).toBe("lel_diagram.puml");
    expect(exportCall!.payload.content).toBe(expectedPlantUml);
    expect(exportCall!.payload.targetPath).toBe("/home/hditx/Documentos/lel_diagram.puml");

    expect(wrapper.text()).toContain(
      "✓ Archivo guardado nativamente: /home/hditx/Documentos/lel_diagram.puml"
    );
  });

  it("valida la configuración nativa de Tauri v2 (tauri.conf.json, uso exclusivo de pnpm, CSP, plugin-dialog y comandos Rust)", () => {
    const tauriConfPath = path.resolve(__dirname, "../src-tauri/tauri.conf.json");
    const tauriConf = JSON.parse(fs.readFileSync(tauriConfPath, "utf-8"));

    // Debe usar exclusivamente pnpm en los comandos de Tauri
    expect(tauriConf.build.beforeDevCommand).toBe("pnpm run dev");
    expect(tauriConf.build.beforeBuildCommand).toBe("pnpm run build");
    expect(tauriConf.build.frontendDist).toBe("../dist");
    expect(tauriConf.app.security.csp).toContain("http://localhost:8000");

    // Verificar plugin-dialog en Cargo.toml y capabilities/default.json
    const cargoToml = fs.readFileSync(
      path.resolve(__dirname, "../src-tauri/Cargo.toml"),
      "utf-8"
    );
    expect(cargoToml).toContain('tauri-plugin-dialog = "2"');

    const capabilities = JSON.parse(
      fs.readFileSync(
        path.resolve(__dirname, "../src-tauri/capabilities/default.json"),
        "utf-8"
      )
    );
    expect(capabilities.permissions).toContain("dialog:default");

    // Verificar registro de comandos IPC y plugin en src-tauri/src/lib.rs
    const libRsPath = path.resolve(__dirname, "../src-tauri/src/lib.rs");
    const libRsContent = fs.readFileSync(libRsPath, "utf-8");
    expect(libRsContent).toContain("pub fn get_desktop_runtime_info()");
    expect(libRsContent).toContain("pub fn export_plantuml_file(");
    expect(libRsContent).toContain("tauri_plugin_dialog::init()");
    expect(libRsContent).toContain("tauri::generate_handler![");
  });
});
