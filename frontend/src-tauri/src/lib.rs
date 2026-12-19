use std::fs;
use std::path::PathBuf;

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
pub fn export_plantuml_file(filename: String, content: String) -> Result<String, String> {
    let safe_name = if filename.ends_with(".puml") {
        filename
    } else {
        format!("{}.puml", filename)
    };
    let mut path = std::env::temp_dir();
    path.push(PathBuf::from(safe_name));
    fs::write(&path, content).map_err(|e| e.to_string())?;
    Ok(path.to_string_lossy().to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            get_desktop_runtime_info,
            export_plantuml_file
        ])
        .run(tauri::generate_context!())
        .expect("Error al ejecutar la aplicación Tauri de escritorio");
}
