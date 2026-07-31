use std::{
    net::{IpAddr, Ipv4Addr, SocketAddr, TcpStream},
    sync::Mutex,
    thread,
    time::Duration,
};

use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_shell::{process::CommandChild, ShellExt};

struct SidecarState(Mutex<Option<CommandChild>>);

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            let (_events, child) = app
                .shell()
                .sidecar("markitdown-sidecar")?
                .env(
                    "MARKITDOWN_DESKTOP_PARENT_PID",
                    std::process::id().to_string(),
                )
                .spawn()?;
            app.manage(SidecarState(Mutex::new(Some(child))));

            let address = SocketAddr::new(IpAddr::V4(Ipv4Addr::LOCALHOST), 51245);
            let mut ready = false;
            // A one-file PyInstaller sidecar may need 20-40 seconds for its
            // first extraction on slower disks.
            for _ in 0..900 {
                if TcpStream::connect_timeout(&address, Duration::from_millis(100)).is_ok() {
                    ready = true;
                    break;
                }
                thread::sleep(Duration::from_millis(100));
            }
            let target = if ready {
                WebviewUrl::External("http://127.0.0.1:51245/".parse()?)
            } else {
                WebviewUrl::App("loading.html".into())
            };
            WebviewWindowBuilder::new(app, "main", target)
                .title("MarkItDown WebUI 2")
                .inner_size(1240.0, 840.0)
                .min_inner_size(760.0, 640.0)
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("could not build MarkItDown WebUI 2")
        .run(|app_handle, event| {
            if let tauri::RunEvent::Exit = event {
                if let Some(child) = app_handle
                    .state::<SidecarState>()
                    .0
                    .lock()
                    .expect("sidecar state poisoned")
                    .take()
                {
                    let _ = child.kill();
                }
            }
        });
}
