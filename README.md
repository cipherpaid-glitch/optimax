# Optimax

**Version 0.1.0**

> Optimax currently supports KDE Plasma on Arch-based Linux only. GNOME and other desktops are not supported yet.

A native desktop game performance optimizer for **KDE Plasma on Arch-based Linux (CachyOS tested) / Wayland**, built with **Python + PySide6 + QtQuick/QML** (no Electron, no webview).

Optimax detects the games you actually own, shows them in one library, and lets you apply reversible launch-option and session optimizations with an exact before/after preview before anything is written.

![Optimax](assets/icon.svg)

## Screenshots

| Library | Performance Presets |
| :---: | :---: |
| ![Library page](docs/screenshots/library.png) | ![Performance Presets page](docs/screenshots/presets.png) |
| **Library** — detected games with cover art, launcher badges and one-click Optimize | **Performance Presets** — Competitive, Balanced and Cinematic presets per game |

| Proton & Shaders | Live Monitor |
| :---: | :---: |
| ![Proton & Shaders page](docs/screenshots/proton.png) | ![Live Monitor page](docs/screenshots/monitor.png) |
| **Proton & Shaders** — Proton runtimes, GE-Proton update check and reversible shader caches | **Live Monitor** — live CPU, GPU, RAM and MangoHud FPS/frametime graphs |

| System |
| :---: |
| ![System page](docs/screenshots/system.png) |
| **System** — detected hardware, display/session info, warnings and reversible tweaks |

## Features

### Library
- Real game detection only — no mock or sample entries:
  - **Steam**: `libraryfolders.vdf`, `appmanifest_*.acf`, cover art from Steam's library cache / user grid, launch options from `userdata/<id>/config/localconfig.vdf`.
  - **Lutris**: `pga.db`.
  - **Heroic**: `~/.config/heroic` store cache and per-game `GamesConfig`.
  - **Bottles**: detected read-only (launch-option editing inside Bottles is not supported; presets and session tweaks still work).
  - Plain `.desktop` games in `~/.local/share/applications` (and XDG data dirs).
- Launchers that are not installed are hidden gracefully; missing folders never crash detection.
- Cover art grid with launcher badges, **Optimize** and **Launch** buttons.
- Running games are detected and shown in a **Now Playing** banner and sidebar indicator.

### Presets (one per game)
| Preset | Launch wrapper | Session tweaks |
| --- | --- | --- |
| **Competitive** | GameMode + MangoHud + gamescope fullscreen, Adaptive Sync only if the display supports VRR | Performance CPU governor, KDE visual effects unloaded, screen lock/sleep inhibited |
| **Balanced** | GameMode + MangoHud + gamescope fullscreen (no forced VRR/HDR) | Screen lock/sleep inhibited |
| **Cinematic** | GameMode + MangoHud + gamescope fullscreen, Adaptive Sync and HDR only when the display and KDE session support them | Screen lock/sleep inhibited |

- Wrapper components that are **not installed are skipped** (never written as broken commands), with the exact `sudo pacman` install hint shown for you to run manually — Optimax never runs `sudo` and never auto-installs packages.
- Extra per-game gamescope options (for example `-F fsr --fsr-sharpness 5`).
- Every preset is **reversible**: the original launch options/settings are captured the first time and restored by **Revert to original**.
- Steam wrapper order when all tools exist:
  ```
  MANGOHUD_CONFIG=read_cfg,output_folder=~/.local/share/optimax/mangohud,autostart_log=1,log_interval=1000 gamemoderun gamescope -W <w> -H <h> -r <hz> -f [--adaptive-sync] [--hdr-enabled] -- mangohud %command%
  ```
- Launcher support:
  - **Steam**: edits `LaunchOptions` in `localconfig.vdf` using a token-preserving VDF parser that round-trips the real file.
  - **Heroic**: merges built-in toggles (`useGameMode`, `showMangohud`, `showFps`, `gamescope`, `enableAdaptiveSync`, `enableHDR`, `additionalOptions`) into `GamesConfig/<app>.json`.
  - **Lutris**: updates `system.gamemode`, `system.mangohud`, `system.gamescope`, `system.gamescope_options` in the game's YAML config. YAML comments are not preserved (the file is rewritten through PyYAML).
  - **Desktop entries**: rewrites `Exec=` with the wrapper and stores the original in `X-Optimax-OriginalExec=`.

### Preview & confirmation
- Clicking **Optimize**, a preset card, or a tweak never changes anything immediately.
- A preview dialog shows the exact **CURRENT** vs **AFTER** text, skipped tools, notes, warnings, and every session tweak that will run (including its exact commands).
- Writes use a single-use token; the target file's hash is verified again at confirm time so a concurrent change aborts safely.
- Every edited file is backed up first.

### System page
- Detected hardware/session summary: CPU model, cores, driver and governor; GPU model, driver, Mesa version and memory; RAM and swap; active display mode, max refresh, VRR/HDR capability; desktop, KDE version, kernel and distro.
- Real warning/advice cards built from the detected hardware and conditions, including:
  - missing GameMode / MangoHud / gamescope with install hint,
  - VRR capable but not enabled,
  - refresh rate below the display's maximum,
  - HDR capable but not enabled,
  - low RAM for gaming,
  - NVIDIA / AMD / Intel specific advice based on the detected GPU.
- **Reversible session tweaks** (each shows a preview with exact commands and requires confirmation):
  - **Performance CPU governor** — `pkexec` (polkit prompts for administrator approval) writes `performance` to every `cpufreq/scaling_governor`; the previous per-CPU governors are saved and restored on toggle-off, when a preset game exits, or when Optimax closes.
  - **Disable KDE visual effects while gaming** — KWin 6 on Wayland cannot disable compositing, so Optimax unloads KWin visual effect plugins over D-Bus (`org.kde.KWin /Effects`) and reloads exactly the ones it unloaded on restore.
  - **Prevent screen lock, idle suspend & lid sleep** — acquires a KDE ScreenSaver D-Bus inhibitor plus a `systemd-inhibit --what=idle:sleep:handle-lid-switch --who=Optimax …` process; both are released on toggle-off, game exit, and app exit.
- Clicking **Refresh** re-reads the hardware state at any time.

### Proton & Shaders page
- Lists installed Proton runtimes, including GE-Proton builds in `~/.steam/root/compatibilitytools.d` and Steam's `Proton - Experimental` / Proton folders.
- Checks GitHub for the newest **GE-Proton** release (in a background thread) and tells you whether it is already installed; manual install commands are shown for you to copy — Optimax never downloads or installs it.
- Lists Steam shader caches with per-game names and sizes, and clears a cache by **moving it into a reversible backup** (`~/.local/share/optimax/shader-cache-backups/<timestamp>-<appid>`), never deleting it outright.
- Backups can be restored from the same page; clearing/restoring is blocked while Steam is running. An index is kept in `shader_cache_backups.json`.

### Live Monitor
- Once-per-second samples only while the page is open.
- **CPU**: usage from `/proc/stat`, per-package temperature from `hwmon`/thermal zones, average frequency.
- **GPU**: Intel iGPU via i915 DRM fdinfo engine counters, AMD via `amdgpu/gpu_busy_percent`, NVIDIA via `nvidia-smi` (when installed).
- **Memory**: used/total RAM from `/proc/meminfo`.
- **FPS / frametime**: read live from MangoHud CSV logs written when a game is launched through an Optimax preset. If no log exists or the log is stale, the page says so explicitly instead of showing fake numbers.
- Smooth Canvas line graphs for CPU, GPU, RAM and FPS over the last 90 samples.

## Safety model
- Nothing is changed without showing exactly what will change first.
- **No `sudo` is ever executed.** The only privileged operation is the optional CPU governor tweak through `pkexec`, which asks polkit for approval and is previewed beforehand with its exact command.
- Every edited configuration file is backed up under `~/.local/share/optimax/backups/<timestamp>/<label>/<path>`.
- All app data (settings, backups, tweaks state, MangoHud logs, shader-cache backups) lives in `~/.local/share/optimax` (override with `OPTIMAX_DATA_DIR`).
- Session tweaks are restored automatically on app exit.

## Requirements
- **KDE Plasma** — Plasma 6 on an Arch-based Linux distribution (CachyOS tested). GNOME and other desktops are not supported yet.
- **Wayland** — a KDE Plasma Wayland session.
- **Python** — 3.10 or newer.
- **Qt/QML** — PySide6 (Qt 6) with QtQuick and QtQuick Controls.
- **Steam** — required for the Steam library integration (Steam library folders, manifests, cover art and launch options). Lutris, Heroic, Bottles and plain `.desktop` games are detected when present.
- Python packages: `PySide6`, `PyYAML`, `psutil`
- `kscreen-doctor`, `qdbus6`, `pkexec`, `systemd-inhibit` and `nvidia-smi` are used when available; missing ones are reported gracefully.

## Optional tools

```bash
sudo pacman -S --needed gamemode lib32-gamemode mangohud lib32-mangohud gamescope
```

- **GameMode** and **MangoHud** enable the wrapper flags and the in-game overlay/logging (the live monitor reads MangoHud CSV logs).
- **gamescope** is optional (fullscreen micro-compositor, scaling and VRR/HDR flags).
- Without these tools, Optimax skips missing tools and shows a hint instead of writing broken launch commands. Optimax never runs `sudo` or installs packages for you.
- The `lib32-*` packages need the **multilib** repository enabled in `/etc/pacman.conf`.

## Run

```bash
git clone https://github.com/cipherpaid-glitch/optimax.git
cd optimax
./launch.sh
```

To add **Optimax** to the KDE application launcher (installs `~/.local/share/applications/optimax.desktop` and refreshes the KDE menu cache):

```bash
./install-desktop.sh
```

## Tests

```bash
cd optimax
python3 -m unittest discover -s tests -v
```

The test suite covers the optimizer preview/redeem flow across Steam, Heroic, Lutris and desktop entries; reversible session tweaks with a fake `qdbus6` shim; Proton listing; shader-cache clear/restore; MangoHud CSV parsing; and backend integration against a fake `HOME` so no real configuration is touched.

## Project layout

```
optimax/
  main.py            entry point (QGuiApplication + QQmlApplicationEngine)
  launch.sh          launcher script
  install-desktop.sh installs the KDE desktop entry for this checkout
  optimax.desktop    KDE desktop entry template
  LICENSE            MIT license
  optimax/
    backend.py       Qt-facing backend (properties, slots, signals)
    detect.py        real game detection (Steam, Lutris, Heroic, Bottles, desktop)
    models.py        Game data model
    optimizer.py     presets, wrapper plans, preview/redeem, apply recording
    tweaks.py        CPU governor / KWin effects / screen-lock inhibit manager
    system_info.py   hardware, display, session, tools, warnings
    proton.py        Proton runtimes, GE-Proton check, shader caches
    monitor.py       live telemetry and MangoHud log watcher
    tools.py         tool metadata and install hints
    util.py          VDF parser/serializer, atomic writes, backups, helpers
    paths.py         data/config paths
  qml/
    Main.qml         window shell, dialogs, flow wiring
    components/      reusable UI components (cards, dialogs, graphs, toggles)
    pages/           Library, System, Proton, Monitor, Presets
  assets/            app icon and line icons
  tests/             unit and integration tests
```

## Known limitations
- Bottles games cannot have launch options edited automatically (reported in the UI).
- Lutris configs are rewritten via YAML, so comments in those game config files are not preserved.
- KWin 6 Wayland has no supported way to switch compositing off on demand, so the effects tweak unloads visual effect plugins instead.
- HDR/VRR flags are only added for the Cinematic/Competitive presets when `kscreen-doctor` reports the display as capable (and HDR enabled in KDE for HDR).
- MangoHud FPS/frametime requires launching a game with a preset (or your own MangoHud log that writes a CSV into one of the searched folders: `~/.local/share/optimax/mangohud`, `~/MangoHud`, `~/.local/share/MangoHud`, `~/mangohud-logs`, or the `output_folder` in `~/.config/MangoHud/MangoHud.conf`).

## License

MIT — see [LICENSE](LICENSE).
