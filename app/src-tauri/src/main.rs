// Tatami's desktop shell: one window for the UI, with the engine running beside it.
// See docs/stack/tauri.md.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod choices;
mod dialogs;
mod engine;
mod explorer;
mod links;
mod look;
mod process;
mod single;
mod tray;
mod updater;

use tauri::{Manager, RunEvent, WindowEvent};

fn main() {
    let context = tauri::generate_context!();
    // A second start hands itself over to the Tatami running: it waits for that Tatami's window
    // if it's only just starting, rather than give up on it (single.rs).
    single::wait_for_first(&context.config().identifier);
    let app = tauri::Builder::default()
        // Opening Tatami again shows the window that's already open (or waiting in the tray):
        // two copies would share one database.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            tray::show(app);
        }))
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(
            tauri_plugin_autostart::Builder::new()
                .arg(tray::IN_TRAY)
                .build(),
        )
        .manage(engine::Engine::default())
        .manage(updater::PendingUpdate::default())
        .manage(tray::Tray::default())
        .invoke_handler(tauri::generate_handler![
            engine::engine_status,
            engine::restart_engine,
            updater::prepare_update,
            updater::install_update,
            links::open_downloads_page,
            links::open_notices,
            dialogs::pick_folder,
            dialogs::pick_folders,
            dialogs::pick_videos,
            dialogs::pick_export,
            explorer::open_folder,
            explorer::show_in_folder,
            tray::start_with_windows,
            tray::set_start_with_windows,
            tray::keep_in_tray,
            tray::set_keep_in_tray,
            tray::set_tray_tooltip,
            look::look,
            look::set_look,
            look::theme,
            look::set_theme,
        ])
        .on_window_event(|window, event| match event {
            // As the owner chose in Settings > General, closing the window keeps Tatami working in
            // the tray, or quits it.
            WindowEvent::CloseRequested { api, .. }
                if window.app_handle().state::<tray::Tray>().keeps() =>
            {
                api.prevent_close();
                let _ = window.hide();
            }
            // Light or dark changed: Windows' own setting, or the owner's choice.
            WindowEvent::ThemeChanged(theme) => look::follow(window, *theme),
            _ => {}
        })
        .setup(|app| {
            tray::set_up(app.handle())?;
            look::make_window(app.handle())?;
            if !tray::starts_in_tray(app.handle(), std::env::args()) {
                tray::show(app.handle());
            }
            engine::start(app.handle().clone());
            Ok(())
        })
        .build(context)
        .expect("Tatami's window couldn't be created");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            app.state::<engine::Engine>().stop();
        }
    });
}
