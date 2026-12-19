import { invoke } from "@tauri-apps/api/core";

export interface DesktopRuntimeInfo {
  platform: string;
  runtime: string;
  version: string;
}

/**
 * Detecta si la aplicación Vue 3 se está ejecutando dentro del contenedor nativo de Tauri v2.
 */
export function isTauriDesktop(): boolean {
  if (typeof window === "undefined") return false;
  const win = window as unknown as Record<string, unknown>;
  return Boolean(win.__TAURI_INTERNALS__ || win.__TAURI__);
}

/**
 * Consulta información del runtime nativo de escritorio mediante IPC de Tauri v2.
 */
export async function fetchDesktopRuntimeInfo(): Promise<DesktopRuntimeInfo | null> {
  if (!isTauriDesktop()) return null;
  try {
    return await invoke<DesktopRuntimeInfo>("get_desktop_runtime_info");
  } catch {
    return {
      platform: "desktop",
      runtime: "Tauri v2",
      version: "1.0.0",
    };
  }
}

/**
 * Exporta el diagrama PlantUML al sistema de archivos nativo mediante comando Rust de Tauri v2.
 */
export async function exportPlantUMLDesktop(
  filename: string,
  content: string
): Promise<string> {
  if (!isTauriDesktop()) {
    throw new Error("La exportación nativa requiere el entorno de escritorio Tauri v2.");
  }
  return await invoke<string>("export_plantuml_file", {
    filename,
    content,
  });
}
