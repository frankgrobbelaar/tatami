//! Windows' own dialogs. The shell opens them, so the window needs no dialog permission. Each
//! belongs to Tatami's window: it stays in front of it, and the window waits for its answer, so
//! a picker never falls behind the window or opens twice.

use tauri::{AppHandle, WebviewWindow};
use tauri_plugin_dialog::{DialogExt, FilePath};

/// The videos Shrink's file picker shows: every kind Tatami reads, the ones it leaves alone too
/// (it says why on Shrink).
pub const VIDEOS: &[&str] = &[
    "mkv", "mp4", "m4v", "mov", "ts", "m2ts", "mts", "webm", "avi", "wmv", "flv", "mpg", "mpeg",
    "vob", "3gp",
];

/// Asks for a folder with Windows' folder picker. `None` when it's cancelled.
#[tauri::command]
pub async fn pick_folder(
    app: AppHandle,
    window: WebviewWindow,
    title: String,
) -> Result<Option<String>, String> {
    let picked = tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_parent(&window)
            .set_title(title)
            .blocking_pick_folder()
    })
    .await
    .map_err(|error| error.to_string())?;
    Ok(picked
        .and_then(|folder| folder.into_path().ok())
        .map(|folder| folder.display().to_string()))
}

/// Asks for one or more folders with Windows' folder picker (Shrink's "Add folders or files").
/// `None` when it's cancelled.
#[tauri::command]
pub async fn pick_folders(
    app: AppHandle,
    window: WebviewWindow,
    title: String,
) -> Result<Option<Vec<String>>, String> {
    let picked = tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_parent(&window)
            .set_title(title)
            .blocking_pick_folders()
    })
    .await
    .map_err(|error| error.to_string())?;
    Ok(picked.map(paths))
}

/// Asks for one or more videos with Windows' file picker (Shrink's "Add folders or files").
/// `None` when it's cancelled.
#[tauri::command]
pub async fn pick_videos(
    app: AppHandle,
    window: WebviewWindow,
    title: String,
) -> Result<Option<Vec<String>>, String> {
    let picked = tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_parent(&window)
            .set_title(title)
            .add_filter("Videos", VIDEOS)
            .blocking_pick_files()
    })
    .await
    .map_err(|error| error.to_string())?;
    Ok(picked.map(paths))
}

/// Asks for a Tatami export (its zip) with Windows' file picker. `None` when it's cancelled.
#[tauri::command]
pub async fn pick_export(
    app: AppHandle,
    window: WebviewWindow,
    title: String,
) -> Result<Option<String>, String> {
    let picked = tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_parent(&window)
            .set_title(title)
            .add_filter("Tatami export", &["zip"])
            .blocking_pick_file()
    })
    .await
    .map_err(|error| error.to_string())?;
    Ok(picked
        .and_then(|file| file.into_path().ok())
        .map(|file| file.display().to_string()))
}

/// The picked folders or files as Windows writes their paths, any that aren't on the disk left out.
fn paths(picked: Vec<FilePath>) -> Vec<String> {
    picked
        .into_iter()
        .filter_map(|path| path.into_path().ok())
        .map(|path| path.display().to_string())
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    #[test]
    fn picked_paths_come_back_as_windows_writes_them() {
        let picked = vec![
            FilePath::Path(PathBuf::from(r"D:\Videos")),
            FilePath::Path(PathBuf::from(r"F:\Phone\Concert 2018.mkv")),
        ];
        assert_eq!(
            paths(picked),
            vec![
                r"D:\Videos".to_string(),
                r"F:\Phone\Concert 2018.mkv".to_string()
            ]
        );
    }

    #[test]
    fn the_file_picker_offers_the_videos_tatami_keeps_its_names_for() {
        for kind in ["mkv", "mp4", "m4v", "mov", "ts", "m2ts", "mts", "webm"] {
            assert!(VIDEOS.contains(&kind), "{kind} is missing");
        }
    }
}
