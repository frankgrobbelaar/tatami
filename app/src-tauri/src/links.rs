//! What Tatami opens for the owner: pages in the browser, and the notices that come with it in the
//! PC's text editor. The window can't open addresses or files itself: it asks for one of these by
//! name, so it can never be steered anywhere else.

use std::path::{Path, PathBuf};

use tauri::{AppHandle, Manager};
use tauri_plugin_opener::OpenerExt;

/// Every released version, newest first, with what changed and its installer.
/// Built by scripts/downloads-page.mjs; see docs/releasing.md.
pub const DOWNLOADS_PAGE: &str = "https://frankgrobbelaar.github.io/tatami/";

/// Everything inside Tatami with its licence, beside it in its own folder (the installer puts it
/// there: tauri.bundle.conf.json). Written by engine/tools/third_party_notices.py.
const NOTICES: &str = "THIRD-PARTY-NOTICES.txt";

/// Opens the downloads page in the default browser.
#[tauri::command]
pub fn open_downloads_page(app: AppHandle) -> Result<(), String> {
    app.opener()
        .open_url(DOWNLOADS_PAGE, None::<&str>)
        .map_err(|error| error.to_string())
}

/// Opens the third-party notices in the PC's text editor (Settings › About).
#[tauri::command]
pub fn open_notices(app: AppHandle) -> Result<(), String> {
    let folder = app
        .path()
        .resource_dir()
        .map_err(|error| error.to_string())?;
    let notices = notices_in(&folder)?;
    app.opener()
        .open_path(notices.to_string_lossy(), None::<&str>)
        .map_err(|error| error.to_string())
}

/// The notices in Tatami's own folder: a development build has none.
fn notices_in(folder: &Path) -> Result<PathBuf, String> {
    let notices = folder.join(NOTICES);
    if notices.is_file() {
        Ok(notices)
    } else {
        Err(format!("{NOTICES} comes with installed copies of Tatami."))
    }
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::{DOWNLOADS_PAGE, NOTICES, notices_in};

    #[test]
    fn the_downloads_page_is_tatamis_own_secure_site() {
        assert!(DOWNLOADS_PAGE.starts_with("https://frankgrobbelaar.github.io/tatami"));
    }

    #[test]
    fn the_notices_are_opened_only_from_tatamis_own_folder() {
        let folder = std::env::temp_dir().join(format!("tatami-notices-{}", std::process::id()));
        fs::create_dir_all(&folder).unwrap();
        assert_eq!(
            notices_in(&folder),
            Err("THIRD-PARTY-NOTICES.txt comes with installed copies of Tatami.".into())
        );
        fs::write(folder.join(NOTICES), "Everything inside Tatami").unwrap();
        assert_eq!(notices_in(&folder), Ok(folder.join(NOTICES)));
        fs::remove_dir_all(&folder).unwrap();
    }
}
