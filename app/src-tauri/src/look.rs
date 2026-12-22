//! Tatami's look, as the owner chose in Settings > General: its theme (Sumi, the default, Igusa
//! or Heri) and light or dark (as Windows is, the default, or always one). The window's theme
//! carries light or dark to the page, whose colours follow it (app/src/styles/tokens.css); the
//! theme reaches the page before its first frame, and the window's own colour under the page
//! follows both.

use serde::{Deserialize, Serialize};
use tauri::window::Color;
use tauri::{
    AppHandle, Manager, Theme as WindowTheme, WebviewWindow, WebviewWindowBuilder, Window,
};

use crate::choices;

/// The owner's choice of light or dark. Mirrors `Look` in app/src/lib/look.ts.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Look {
    /// Light or dark as Windows is, changing when it does.
    #[default]
    Windows,
    Light,
    Dark,
}

impl Look {
    /// The window's own theme: none follows Windows.
    fn theme(self) -> Option<WindowTheme> {
        match self {
            Look::Windows => None,
            Look::Light => Some(WindowTheme::Light),
            Look::Dark => Some(WindowTheme::Dark),
        }
    }
}

/// The owner's choice of theme: Tatami's whole look, its colours, type and shapes. Mirrors
/// `Theme` in app/src/lib/theme.ts.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Theme {
    /// Ink and the seal.
    #[default]
    Sumi,
    /// The rush.
    Igusa,
    /// The border.
    Heri,
}

impl Theme {
    /// The word the page knows it by: `data-theme` on its <html>.
    fn word(self) -> &'static str {
        match self {
            Theme::Sumi => "sumi",
            Theme::Igusa => "igusa",
            Theme::Heri => "heri",
        }
    }

    /// Its ground, the page's colour under everything (--theme-ground), in light and in dark.
    fn grounds(self) -> ([u8; 3], [u8; 3]) {
        match self {
            Theme::Sumi => ([0xf5, 0xf5, 0xf2], [0x12, 0x11, 0x10]),
            Theme::Igusa => ([0xec, 0xef, 0xe4], [0x0d, 0x11, 0x0e]),
            Theme::Heri => ([0xf2, 0xf1, 0xf6], [0x0e, 0x0e, 0x12]),
        }
    }
}

const LOOK: &str = "look";
const THEME: &str = "theme";

/// The look chosen; as Windows is when none was.
fn saved(app: &AppHandle) -> Look {
    choices::read(app, LOOK)
        .and_then(|value| serde_json::from_value(value).ok())
        .unwrap_or_default()
}

/// The theme chosen; Sumi when none was.
fn saved_theme(app: &AppHandle) -> Theme {
    choices::read(app, THEME)
        .and_then(|value| serde_json::from_value(value).ok())
        .unwrap_or_default()
}

/// The window's own colour, under the page: the page's ground in the theme, light or dark.
fn window_colour(theme: Theme, shade: WindowTheme) -> Color {
    let (light, dark) = theme.grounds();
    let [red, green, blue] = if shade == WindowTheme::Light {
        light
    } else {
        dark
    };
    Color(red, green, blue, 0xff)
}

/// The page's own script for its theme (app/src/lib/theme-script.js, run by its tests): it puts
/// the theme on <html> before the first frame, waiting for <html> when it runs before there is
/// one, or puts on the newer one a reload finds in the session.
const PAGE_SCRIPT: &str = include_str!("../../src/lib/theme-script.js");

/// What the page runs before anything else: the theme chosen, then the page's script, which
/// wears it before the first frame.
fn theme_script(theme: Theme) -> String {
    format!(
        "window.__TATAMI_THEME__ = \"{}\";\n{PAGE_SCRIPT}",
        theme.word()
    )
}

/// Shows a choice on the window, then keeps it for every start, so the two never disagree: one
/// the window doesn't take isn't kept, and one that can't be kept comes off the window again.
fn show_then_keep<T: Copy>(
    chosen: T,
    kept: T,
    mut show: impl FnMut(T) -> Result<(), String>,
    keep: impl FnOnce(T) -> Result<(), String>,
) -> Result<T, String> {
    show(chosen)?;
    if let Err(error) = keep(chosen) {
        let _ = show(kept);
        return Err(error);
    }
    Ok(chosen)
}

/// Keeps a choice for every start.
fn keep(app: &AppHandle, key: &str, value: impl Serialize) -> Result<(), String> {
    let value = serde_json::to_value(value).map_err(|error| error.to_string())?;
    choices::save(app, key, value)
}

/// Makes Tatami's window, hidden, in the theme and look chosen, so the page wears its theme, light
/// or dark, from its first frame. Everything else about the window is in tauri.conf.json.
pub fn make_window(app: &AppHandle) -> tauri::Result<WebviewWindow> {
    let config = app
        .config()
        .app
        .windows
        .iter()
        .find(|window| window.label == "main")
        .ok_or(tauri::Error::WindowNotFound)?;
    let theme = saved_theme(app);
    let window = WebviewWindowBuilder::from_config(app, config)?
        .theme(saved(app).theme())
        .initialization_script(theme_script(theme))
        .build()?;
    window.set_background_color(Some(window_colour(theme, window.theme()?)))?;
    Ok(window)
}

/// The window's colour follows its light or dark when that changes: Windows' own, or the owner's
/// choice.
pub fn follow(window: &Window, shade: WindowTheme) {
    let app = window.app_handle();
    if let Some(window) = app.get_webview_window(window.label()) {
        let _ = window.set_background_color(Some(window_colour(saved_theme(app), shade)));
    }
}

/// The look chosen.
#[tauri::command]
pub fn look(app: AppHandle) -> Result<Look, String> {
    Ok(saved(&app))
}

/// Chooses the look: from now, and at every start.
#[tauri::command]
pub fn set_look(app: AppHandle, look: Look) -> Result<Look, String> {
    let window = app.get_webview_window("main");
    show_then_keep(
        look,
        saved(&app),
        |look| match &window {
            Some(window) => window
                .set_theme(look.theme())
                .map_err(|error| format!("Windows didn't take that ({error}).")),
            None => Ok(()),
        },
        |look| keep(&app, LOOK, look),
    )
}

/// The theme chosen.
#[tauri::command]
pub fn theme(app: AppHandle) -> Result<Theme, String> {
    Ok(saved_theme(&app))
}

/// Chooses the theme: from now (the page puts it on itself, and the window's colour under the
/// page follows), and at every start.
#[tauri::command]
pub fn set_theme(app: AppHandle, theme: Theme) -> Result<Theme, String> {
    let window = app.get_webview_window("main");
    show_then_keep(
        theme,
        saved_theme(&app),
        |theme| match &window {
            Some(window) => {
                let shade = window.theme().map_err(|error| error.to_string())?;
                window
                    .set_background_color(Some(window_colour(theme, shade)))
                    .map_err(|error| error.to_string())
            }
            None => Ok(()),
        },
        |theme| keep(&app, THEME, theme),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::cell::RefCell;

    #[test]
    fn the_look_reads_as_the_page_writes_it() {
        for (look, word) in [
            (Look::Windows, "windows"),
            (Look::Light, "light"),
            (Look::Dark, "dark"),
        ] {
            assert_eq!(serde_json::to_value(look).unwrap(), json!(word));
            assert_eq!(serde_json::from_value::<Look>(json!(word)).unwrap(), look);
        }
    }

    #[test]
    fn same_as_windows_gives_the_window_no_theme_of_its_own() {
        assert_eq!(Look::Windows.theme(), None);
        assert_eq!(Look::Light.theme(), Some(WindowTheme::Light));
        assert_eq!(Look::Dark.theme(), Some(WindowTheme::Dark));
        assert_eq!(Look::default(), Look::Windows);
    }

    #[test]
    fn the_theme_reads_as_the_page_writes_it() {
        for theme in [Theme::Sumi, Theme::Igusa, Theme::Heri] {
            let word = theme.word();
            assert_eq!(serde_json::to_value(theme).unwrap(), json!(word));
            assert_eq!(serde_json::from_value::<Theme>(json!(word)).unwrap(), theme);
        }
        assert_eq!(Theme::default(), Theme::Sumi);
    }

    #[test]
    fn the_window_is_the_colour_of_the_page() {
        for (theme, shade, colour) in [
            (
                Theme::Sumi,
                WindowTheme::Light,
                Color(0xf5, 0xf5, 0xf2, 0xff),
            ),
            (
                Theme::Sumi,
                WindowTheme::Dark,
                Color(0x12, 0x11, 0x10, 0xff),
            ),
            (
                Theme::Igusa,
                WindowTheme::Light,
                Color(0xec, 0xef, 0xe4, 0xff),
            ),
            (
                Theme::Igusa,
                WindowTheme::Dark,
                Color(0x0d, 0x11, 0x0e, 0xff),
            ),
            (
                Theme::Heri,
                WindowTheme::Light,
                Color(0xf2, 0xf1, 0xf6, 0xff),
            ),
            (
                Theme::Heri,
                WindowTheme::Dark,
                Color(0x0e, 0x0e, 0x12, 0xff),
            ),
        ] {
            assert_eq!(window_colour(theme, shade), colour, "{theme:?} {shade:?}");
        }
    }

    #[test]
    fn the_window_is_made_in_the_default_theme_dark() {
        // tauri.conf.json's backgroundColor: the window's colour before it's told its theme.
        let config: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let made = config["app"]["windows"][0]["backgroundColor"].as_str();
        assert_eq!(made, Some("#121110"));
        assert_eq!(
            window_colour(Theme::default(), WindowTheme::Dark),
            Color(0x12, 0x11, 0x10, 0xff)
        );
    }

    #[test]
    fn the_page_is_told_its_theme_and_wears_it_before_its_first_frame() {
        let script = theme_script(Theme::Igusa);
        assert!(script.starts_with("window.__TATAMI_THEME__ = \"igusa\";\n"));
        // Then the page's own script puts it on <html>, or the newer one a reload finds in the
        // session (app/src/lib/theme-script.js, whose tests run it).
        assert!(script.ends_with(PAGE_SCRIPT));
        assert!(PAGE_SCRIPT.contains("document.documentElement"));
        assert!(PAGE_SCRIPT.contains("sessionStorage"));
    }

    /// What `show_then_keep` did, in order.
    fn steps() -> RefCell<Vec<String>> {
        RefCell::new(Vec::new())
    }

    #[test]
    fn a_choice_is_shown_on_the_window_before_it_is_kept() {
        let done = steps();
        let chosen = show_then_keep(
            Theme::Heri,
            Theme::Sumi,
            |theme| {
                done.borrow_mut().push(format!("show {theme:?}"));
                Ok(())
            },
            |theme| {
                done.borrow_mut().push(format!("keep {theme:?}"));
                Ok(())
            },
        );
        assert_eq!(chosen, Ok(Theme::Heri));
        assert_eq!(*done.borrow(), ["show Heri", "keep Heri"]);
    }

    #[test]
    fn a_choice_the_window_does_not_take_is_not_kept() {
        let done = steps();
        let chosen = show_then_keep(
            Look::Light,
            Look::Windows,
            |_| Err("Windows didn't take that.".to_string()),
            |look| {
                done.borrow_mut().push(format!("keep {look:?}"));
                Ok(())
            },
        );
        assert_eq!(chosen, Err("Windows didn't take that.".to_string()));
        assert!(done.borrow().is_empty()); // the next start is as this one was
    }

    #[test]
    fn a_choice_that_cannot_be_kept_comes_off_the_window_again() {
        let done = steps();
        let chosen = show_then_keep(
            Theme::Igusa,
            Theme::Sumi,
            |theme| {
                done.borrow_mut().push(format!("show {theme:?}"));
                Ok(())
            },
            |_| Err("The disk is full.".to_string()),
        );
        assert_eq!(chosen, Err("The disk is full.".to_string()));
        assert_eq!(*done.borrow(), ["show Igusa", "show Sumi"]);
    }
}
