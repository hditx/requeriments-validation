use std::fs;
use std::path::{Component, Path, PathBuf};

#[derive(serde::Serialize)]
pub struct DesktopRuntimeInfo {
    pub platform: String,
    pub runtime: String,
    pub version: String,
}

#[tauri::command]
pub fn get_desktop_runtime_info() -> DesktopRuntimeInfo {
    DesktopRuntimeInfo {
        platform: std::env::consts::OS.to_string(),
        runtime: "Tauri v2".to_string(),
        version: env!("CARGO_PKG_VERSION").to_string(),
    }
}

#[tauri::command]
pub fn export_plantuml_file(
    filename: String,
    content: String,
    target_path: Option<String>,
) -> Result<String, String> {
    let dest_path: PathBuf = if let Some(raw_target) = target_path {
        let trimmed = raw_target.trim();
        if trimmed.is_empty() {
            return Err("La ruta de destino no puede estar vacía.".to_string());
        }
        let mut chosen = PathBuf::from(trimmed);
        if chosen.components().any(|c| matches!(c, Component::ParentDir)) {
            return Err("Ruta de destino inválida: no se permiten segmentos '..'.".to_string());
        }
        if chosen.extension().and_then(|e| e.to_str()) != Some("puml") {
            chosen.set_extension("puml");
        }
        chosen
    } else {
        // Fallback seguro sin path traversal al directorio temporal del sistema
        let clean_name = Path::new(&filename)
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("lel_diagram.puml")
            .to_string();
        let safe_name = if clean_name.ends_with(".puml") {
            clean_name
        } else {
            format!("{}.puml", clean_name)
        };
        let mut path = std::env::temp_dir();
        path.push(PathBuf::from(safe_name));
        path
    };

    fs::write(&dest_path, content).map_err(|e| e.to_string())?;
    Ok(dest_path.to_string_lossy().to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![
            get_desktop_runtime_info,
            export_plantuml_file
        ])
        .run(tauri::generate_context!())
        .expect("Error al ejecutar la aplicación Tauri de escritorio");
}
