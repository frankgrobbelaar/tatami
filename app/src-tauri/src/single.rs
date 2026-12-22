//! One Tatami at a time: two copies would share one database, and two workers the same videos.
//! The single-instance plugin hands a second start over to the Tatami already running, through a
//! message window the first makes once it holds the plugin's lock. A second start that comes in
//! the moment between the two looks for that window for a second, then gives up and quits, so
//! the first is never told to show itself. Mado found the gap and closed it this way.

#[cfg(windows)]
use std::thread;
use std::time::Duration;
#[cfg(windows)]
use std::time::Instant;

/// The names tauri-plugin-single-instance gives its lock, its message window's class and that
/// window's title, after the app's identifier.
fn names(identifier: &str) -> [String; 3] {
    [
        format!("{identifier}-sim"),
        format!("{identifier}-sic"),
        format!("{identifier}-siw"),
    ]
}

/// A second start must find the first Tatami's message window to hand itself over. So a start
/// that finds the lock taken waits for the window first, two seconds at most, before the plugin
/// looks for it.
pub fn wait_for_first(identifier: &str) {
    wait(identifier, Duration::from_secs(2));
}

/// Waits for the first Tatami's message window, `longest` at most, when the lock is taken.
/// Whether it was taken: whether there's a first Tatami to wait for.
fn wait(identifier: &str, longest: Duration) -> bool {
    #[cfg(windows)]
    {
        use windows_sys::Win32::Foundation::CloseHandle;
        use windows_sys::Win32::System::Threading::{OpenMutexW, SYNCHRONIZATION_SYNCHRONIZE};
        use windows_sys::Win32::UI::WindowsAndMessaging::FindWindowW;

        let [lock, class, title] = names(identifier).map(|name| wide(&name));
        // SAFETY: the names are NUL-terminated wide strings that outlive the calls.
        unsafe {
            let held = OpenMutexW(SYNCHRONIZATION_SYNCHRONIZE, 0, lock.as_ptr());
            if held.is_null() {
                return false; // no Tatami running: this one is it
            }
            CloseHandle(held);
            let until = Instant::now() + longest;
            while FindWindowW(class.as_ptr(), title.as_ptr()).is_null() && Instant::now() < until {
                thread::sleep(Duration::from_millis(10));
            }
        }
        true
    }
    #[cfg(not(windows))]
    {
        let _ = (identifier, longest, names);
        false
    }
}

/// A name as Windows' wide-string calls take it: UTF-16, ending in a NUL.
#[cfg(windows)]
fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain(std::iter::once(0)).collect()
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
    use windows_sys::Win32::System::Threading::CreateMutexW;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        CreateWindowExW, DefWindowProcW, DestroyWindow, RegisterClassW, UnregisterClassW,
        WNDCLASSW, WS_POPUP,
    };

    /// An identifier no other run of these tests, or any Tatami, has.
    fn identifier(what: &str) -> String {
        format!(
            "io.github.frankgrobbelaar.tatami.test-{what}-{}",
            std::process::id()
        )
    }

    /// Takes the lock as a first Tatami does.
    fn take_lock(identifier: &str) -> HANDLE {
        let [lock, _, _] = names(identifier).map(|name| wide(&name));
        // SAFETY: the name is a NUL-terminated wide string that outlives the call.
        let held = unsafe { CreateMutexW(null(), 1, lock.as_ptr()) };
        assert!(!held.is_null(), "the lock couldn't be made");
        held
    }

    #[test]
    fn the_names_are_the_plugins() {
        assert_eq!(
            names("io.example.app"),
            [
                "io.example.app-sim",
                "io.example.app-sic",
                "io.example.app-siw"
            ]
        );
    }

    #[test]
    fn a_first_start_does_not_wait() {
        let started = Instant::now();
        assert!(!wait(&identifier("first"), Duration::from_secs(2)));
        assert!(started.elapsed() < Duration::from_millis(500));
    }

    #[test]
    fn a_second_start_waits_for_the_first_window_no_longer_than_its_longest() {
        let id = identifier("slow");
        let held = take_lock(&id);
        let started = Instant::now();
        let waited = wait(&id, Duration::from_millis(200));
        let took = started.elapsed();
        // SAFETY: the handle is the lock taken above, closed once.
        unsafe { CloseHandle(held) };
        assert!(waited);
        assert!(took >= Duration::from_millis(200), "it waited {took:?}");
        assert!(took < Duration::from_secs(2), "it waited {took:?}");
    }

    #[test]
    fn a_second_start_goes_on_once_the_first_window_is_there() {
        let id = identifier("ready");
        let held = take_lock(&id);
        let [_, class, title] = names(&id).map(|name| wide(&name));
        // SAFETY: the names outlive the window and its class, which are taken away below, on the
        // thread that made them.
        let (instance, window) = unsafe {
            let instance = GetModuleHandleW(null());
            let kind = WNDCLASSW {
                lpfnWndProc: Some(DefWindowProcW),
                hInstance: instance,
                lpszClassName: class.as_ptr(),
                ..Default::default()
            };
            assert_ne!(
                RegisterClassW(&kind),
                0,
                "the window's class couldn't be made"
            );
            let window = CreateWindowExW(
                0,
                class.as_ptr(),
                title.as_ptr(),
                WS_POPUP,
                0,
                0,
                0,
                0,
                null_mut(),
                null_mut(),
                instance,
                null(),
            );
            assert!(!window.is_null(), "the window couldn't be made");
            (instance, window)
        };
        let started = Instant::now();
        let waited = wait(&id, Duration::from_secs(5));
        let took = started.elapsed();
        // SAFETY: the window, its class and the lock are this test's own, each taken away once.
        unsafe {
            DestroyWindow(window);
            UnregisterClassW(class.as_ptr(), instance);
            CloseHandle(held);
        }
        assert!(waited);
        assert!(took < Duration::from_secs(1), "it waited {took:?}");
    }
}
