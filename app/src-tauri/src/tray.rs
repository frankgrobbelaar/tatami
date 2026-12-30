//! Tatami in the notification area (the tray): an icon while it runs, to open the window or quit.
//! With "Start with Windows" on, Tatami starts there when Windows signs in. With "Keep running when
//! the window closes" on, closing the window keeps it there, so the nightly backup
//! carries on; off, closing the window quits Tatami. What the engine tells of (a job done, a
//! backup that failed) comes as a note in the window (the `notice` event) while it's shown, and
//! as a Windows notification unless the window is the one the owner is working in. While a job
//! runs, the icon's tooltip says how far it has got, as the window tells it.

use std::sync::atomic::{AtomicBool, Ordering};

use serde::Serialize;
use serde_json::Value;
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_autostart::ManagerExt;
use tauri_plugin_notification::NotificationExt;

use crate::choices;

/// What Windows starts Tatami with at sign-in: wait in the tray, the window hidden.
pub const IN_TRAY: &str = "--in-tray";

/// The tray icon's name, to find it again for its tooltip.
const ID: &str = "tatami";

/// Whether closing the window keeps Tatami in the tray: the owner's choice in Settings > General.
#[derive(Default)]
pub struct Tray {
    keep: AtomicBool,
}

impl Tray {
    pub fn keeps(&self) -> bool {
        self.keep.load(Ordering::Relaxed)
    }
}

/// The icon and its menu, and a click on a notification opening the window. Run once, at start.
pub fn set_up(app: &AppHandle) -> tauri::Result<()> {
    let keep = saved_choice(app).unwrap_or_else(|| {
        // Before closing was a choice of its own, it kept Tatami in the tray with "Start with
        // Windows" on: so it still does, until the owner chooses.
        let keep = app.autolaunch().is_enabled().unwrap_or(false);
        let _ = save_choice(app, keep);
        keep
    });
    app.state::<Tray>().keep.store(keep, Ordering::Relaxed);
    let open = MenuItem::with_id(app, "open", "Open Tatami", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Tatami", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&open, &quit])?;
    let mut tray = TrayIconBuilder::with_id(ID)
        .tooltip(tooltip(None))
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id().as_ref() {
            "open" => show(app),
            "quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    let handle = app.clone();
    let _ = app.notification().on_action(move |_| show(&handle));
    Ok(())
}

/// Brings the window back: from the tray, from the taskbar, or from behind other windows.
pub fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

/// What the window shows of a notification while it's open. Mirrors `Notice` in
/// app/src/components/shell/notices.tsx.
#[derive(Clone, Serialize)]
struct Notice<'a> {
    title: &'a str,
    body: &'a str,
    /// Where in Tatami it leads: "/settings/data".
    link: Option<&'a str>,
}

/// Tells the owner: a note in the window while it's shown, and a Windows notification too
/// (a click on it opens the window) unless the window is what they're working in. A window
/// left open behind others, or on a locked PC, mustn't keep a night's news to a note that's
/// gone in seconds.
pub fn tell(app: &AppHandle, title: &str, body: &str, link: Option<&str>) {
    if window_open(app) {
        let _ = app.emit("notice", Notice { title, body, link });
    }
    if !window_in_front(app) {
        let _ = app.notification().builder().title(title).body(body).show();
    }
}

/// A Windows notification, unless the window is shown: it shows the same itself.
pub fn tell_away(app: &AppHandle, title: &str, body: &str) {
    if !window_open(app) {
        let _ = app.notification().builder().title(title).body(body).show();
    }
}

/// Whether the window is what the owner is working in: shown, and the one with the keyboard.
fn window_in_front(app: &AppHandle) -> bool {
    window_open(app)
        && app
            .get_webview_window("main")
            .is_some_and(|window| window.is_focused().unwrap_or(false))
}

/// Whether the window is shown: visible, and not minimized.
pub fn window_open(app: &AppHandle) -> bool {
    app.get_webview_window("main").is_some_and(|window| {
        window.is_visible().unwrap_or(false) && !window.is_minimized().unwrap_or(false)
    })
}

/// Whether Windows started Tatami at sign-in, to wait in the tray.
pub fn started_in_tray(args: impl IntoIterator<Item = String>) -> bool {
    args.into_iter().any(|arg| arg == IN_TRAY)
}

/// The tray's tooltip says how the running job is getting on (the window tells it, as the job's
/// figures change): "Tatami · 36% · done Fri about 04:10", or "Tatami" with nothing running.
#[tauri::command]
pub fn set_tray_tooltip(app: AppHandle, words: Option<String>) -> Result<(), String> {
    if let Some(tray) = app.tray_by_id(ID) {
        tray.set_tooltip(Some(tooltip(words.as_deref())))
            .map_err(|error| format!("Windows didn't take the tray's words ({error})."))?;
    }
    Ok(())
}

/// The most a tray icon's tooltip holds on Windows: 128 UTF-16 units with the closing nought.
const TOOLTIP_UNITS: usize = 127;

/// "Tatami", then the job's words after a dot, cut to fit the tray with an ellipsis if need be.
fn tooltip(words: Option<&str>) -> String {
    let words = words.map(str::trim).filter(|words| !words.is_empty());
    let Some(words) = words else {
        return "Tatami".to_string();
    };
    let full = format!("Tatami · {words}");
    if full.encode_utf16().count() <= TOOLTIP_UNITS {
        return full;
    }
    let mut cut = String::new();
    let mut units = 0;
    for character in full.chars() {
        // Room is kept for the ellipsis, one unit.
        if units + character.len_utf16() > TOOLTIP_UNITS - 1 {
            break;
        }
        units += character.len_utf16();
        cut.push(character);
    }
    format!("{}…", cut.trim_end())
}

/// Whether Tatami starts with Windows, in the tray.
#[tauri::command]
pub fn start_with_windows(app: AppHandle) -> Result<bool, String> {
    app.autolaunch()
        .is_enabled()
        .map_err(|error| format!("Windows didn't say ({error})."))
}

/// Starts Tatami with Windows, in the tray, or stops that.
#[tauri::command]
pub fn set_start_with_windows(app: AppHandle, on: bool) -> Result<bool, String> {
    let autolaunch = app.autolaunch();
    let done = if on {
        autolaunch.enable()
    } else {
        autolaunch.disable()
    };
    done.map_err(|error| format!("Windows didn't take that ({error})."))?;
    Ok(on)
}

/// Whether closing the window keeps Tatami running in the tray.
#[tauri::command]
pub fn keep_in_tray(app: AppHandle) -> Result<bool, String> {
    Ok(app.state::<Tray>().keeps())
}

/// Closing the window keeps Tatami running in the tray, or quits it: from now, and at every start.
#[tauri::command]
pub fn set_keep_in_tray(app: AppHandle, on: bool) -> Result<bool, String> {
    save_choice(&app, on)?;
    app.state::<Tray>().keep.store(on, Ordering::Relaxed);
    Ok(on)
}

/// Where the shell keeps that choice, beside its others (choices.rs).
const KEEP: &str = "keepInTray";

fn saved_choice(app: &AppHandle) -> Option<bool> {
    kept(choices::read(app, KEEP))
}

fn save_choice(app: &AppHandle, on: bool) -> Result<(), String> {
    choices::save(app, KEEP, Value::Bool(on))
}

/// The choice kept, if one was: a true or false.
fn kept(choice: Option<Value>) -> Option<bool> {
    choice?.as_bool()
}

/// The mark an update leaves beside the shell's choices, so the Tatami it opens shows its
/// window: the installer starts Tatami again with the arguments the old one had, `--in-tray`
/// too when Windows had started that one at sign-in.
const AFTER_UPDATE: &str = "showAfterUpdate";

/// Leaves the mark as an update is about to install (`on`), or takes it off when it couldn't.
pub fn show_after_update(app: &AppHandle, on: bool) {
    let _ = choices::save(app, AFTER_UPDATE, Value::Bool(on));
}

/// Whether Tatami waits in the tray as it starts, its window hidden: when Windows started it
/// at sign-in, but not when an update did (its mark is taken off as it's read).
pub fn starts_in_tray(app: &AppHandle, args: impl IntoIterator<Item = String>) -> bool {
    let updated = kept(choices::read(app, AFTER_UPDATE)).unwrap_or(false);
    if updated {
        show_after_update(app, false);
    }
    waits_in_tray(started_in_tray(args), updated)
}

/// Windows started it, and no update did.
fn waits_in_tray(by_windows: bool, after_update: bool) -> bool {
    by_windows && !after_update
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn tatami_waits_in_the_tray_only_when_windows_started_it() {
        assert!(started_in_tray(["tatami.exe".into(), IN_TRAY.into()]));
        assert!(!started_in_tray(["tatami.exe".into()]));
    }

    #[test]
    fn tatami_opens_again_after_an_update_though_windows_had_started_the_one_before() {
        // "Restart and update" says Tatami opens again: the installer passes on `--in-tray`.
        assert!(waits_in_tray(true, false));
        assert!(!waits_in_tray(true, true));
        assert!(!waits_in_tray(false, true));
        assert!(!waits_in_tray(false, false));
    }

    #[test]
    fn the_tooltip_says_how_the_running_job_is_getting_on() {
        assert_eq!(tooltip(None), "Tatami");
        assert_eq!(tooltip(Some("  ")), "Tatami");
        assert_eq!(
            tooltip(Some("36% · done Fri about 04:10")),
            "Tatami · 36% · done Fri about 04:10"
        );
        assert_eq!(tooltip(Some("paused at 36%")), "Tatami · paused at 36%");
    }

    #[test]
    fn a_long_tooltip_is_cut_to_what_the_tray_holds() {
        let long = format!(
            "36% · waiting for {}",
            "F:\\Recordings\\Holidays ".repeat(10)
        );
        let tip = tooltip(Some(&long));
        assert!(tip.encode_utf16().count() <= TOOLTIP_UNITS);
        assert!(tip.starts_with("Tatami · 36% · waiting for F:\\Recordings"));
        assert!(tip.ends_with('…'));
    }

    #[test]
    fn closing_keeps_tatami_in_the_tray_as_the_owner_chose() {
        assert_eq!(kept(Some(json!(true))), Some(true));
        assert_eq!(kept(Some(json!(false))), Some(false));
        // Never chosen, or a choice that isn't Tatami's: start with Windows decides.
        assert_eq!(kept(None), None);
        assert_eq!(kept(Some(json!("yes"))), None);
    }
}
