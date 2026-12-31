import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "components"
import "pages"
import "theme.js" as Theme

ApplicationWindow {
    id: app
    width: 1366
    height: 820
    minimumWidth: 1100
    minimumHeight: 680
    visible: true
    visibility: Window.Maximized
    title: "Optimax"
    color: Theme.bg0

    property string currentPage: "library"
    property var api: backend
    property var info: (api && api.systemInfo) ? api.systemInfo : ({})
    property var pageOrder: ["library", "system", "proton", "monitor", "presets"]
    property var pageTitles: ({
        "library": "Library",
        "system": "System",
        "proton": "Proton & Shaders",
        "monitor": "Live Monitor",
        "presets": "Performance Presets"
    })
    property int installedCount: 0
    property int totalCount: 0
    property int runningCount: (api && api.runningGames) ? api.runningGames.length : 0

    // Preview / confirmation context
    property string previewGameId: ""
    property bool previewIsRevert: false
    property var confirmSpec: ({})

    readonly property string subtitle: {
        if (currentPage === "library") {
            if (totalCount === 0) return "No games detected yet"
            var installed = installedCount
            return installed + " installed  ·  " + totalCount + " detected across your launchers"
        }
        if (currentPage === "system") return "Hardware, display, session health and reversible tweaks"
        if (currentPage === "proton") return "Proton runtimes, GE-Proton updates and per-game shader caches"
        if (currentPage === "monitor") return "Live CPU, GPU, memory and MangoHud frame-time telemetry"
        if (currentPage === "presets") return "One preset per game — launch flags and session tweaks in one place"
        return ""
    }

    readonly property string gpuChip: {
        if (!info || !info.gpu) return ""
        var g = info.gpu
        return (g.vendor_label || g.vendor || "GPU") + " · " + (g.short_model || g.model || "Unknown")
    }
    readonly property string displayChip: {
        if (!info || !info.display) return ""
        var d = info.display
        if (!d.width) return ""
        return Math.round(d.refresh_hz || 0) + " Hz · " + d.width + "×" + d.height
    }
    readonly property string sessionChip: {
        if (!info || !info.session) return ""
        var s = info.session
        var label = s.type === "wayland" ? "Wayland" : (s.type || "Session")
        if (s.kde_version) label += " · Plasma " + s.kde_version
        return label
    }

    function recalcCounts() {
        if (!api || !api.games) { installedCount = 0; totalCount = 0; return }
        var inst = 0
        for (var i = 0; i < api.games.length; ++i) if (api.games[i].installed) inst++
        installedCount = inst
        totalCount = api.games.length
    }

    function navigate(page) {
        if (pageOrder.indexOf(page) === -1) return
        currentPage = page
    }

    function onPageChanged(page) {
        if (!api) return
        api.setMonitorActive(page === "monitor")
        if (page === "proton") api.refreshProtons()
        if (page === "system") api.refreshSystem()
    }

    // ------------------------------------------------------------------
    // Preset preview flow
    // ------------------------------------------------------------------
    function findGame(gameId) {
        if (!api || !api.games) return null
        for (var i = 0; i < api.games.length; ++i) if (api.games[i].id === gameId) return api.games[i]
        return null
    }

    function openOptimize(gameId) {
        if (!api) return
        var g = findGame(gameId)
        if (g && g.installed === false) {
            toastStack.show(g.name + " is not installed yet. Presets can be applied once it is installed.", "warning")
            return
        }
        var preset = (g && g.preset) ? g.preset : "balanced"
        openPreview(gameId, preset, true)
    }

    function openPreview(gameId, presetId, allowSwitch) {
        if (!api) return
        previewGameId = gameId
        previewIsRevert = (presetId === "original")
        var pv = api.previewPreset(gameId, presetId)
        previewDialog.allowPresetSwitch = allowSwitch && !previewIsRevert
        previewDialog.show(pv)
    }

    function refreshPreview(presetId) {
        if (!api || previewGameId === "") return
        var pv = api.previewPreset(previewGameId, presetId)
        previewDialog.allowPresetSwitch = true
        previewDialog.show(pv)
    }

    function openRevert(gameId) {
        openPreview(gameId, "original", false)
    }

    function performPreviewConfirm() {
        var pv = previewDialog.pv || ({})
        var token = pv.token || ""
        var isRevert = previewDialog.isRevert
        previewDialog.close()
        if (!token || !api) return
        var result = api.applyPreset(token)
        if (!result || !result.ok) {
            toastStack.show((result && result.message) ? result.message : "Could not apply the change.", "error")
            return
        }
        var failedTweaks = []
        var appliedTweaks = []
        var tr = result.tweaks_applied || []
        for (var i = 0; i < tr.length; ++i) {
            if (tr[i].ok && !tr[i].noop) appliedTweaks.push(tr[i])
            else if (!tr[i].ok) failedTweaks.push(tr[i])
        }
        if (isRevert) {
            if (result.changed) toastStack.show("Launch options restored to the original state for " + (result.game_name || "game") + ".", "success")
            else toastStack.show("Nothing to revert for " + (result.game_name || "game") + ".", "info")
        } else {
            var changed = result.changed === true
            var tname = result.preset_name || "preset"
            if (changed) {
                toastStack.show(tname + " applied to " + (result.game_name || "game") + "." + (appliedTweaks.length > 0 ? " " + appliedTweaks.length + " session tweak" + (appliedTweaks.length === 1 ? "" : "s") + " active." : ""), "success")
            } else if (appliedTweaks.length > 0) {
                toastStack.show("Launch options unchanged; " + appliedTweaks.length + " session tweak" + (appliedTweaks.length === 1 ? "" : "s") + " active for " + (result.game_name || "game") + ".", "success")
            } else if (result.skipped && result.skipped.length > 0) {
                toastStack.show("No launch-option change: required tools are not installed. See System for the install hint.", "warning")
            } else if (failedTweaks.length > 0) {
                toastStack.show("Preset saved, but a session tweak failed: " + (failedTweaks[0].message || "unknown error"), "warning")
            } else {
                toastStack.show("Nothing needed to change for " + (result.game_name || "game") + ".", "info")
            }
        }
        if (result.backup) {
            // Backup path is included in the data dir; keep the toast short.
        }
        for (var f = 0; f < failedTweaks.length; ++f) {
            toastStack.show("Session tweak failed: " + (failedTweaks[f].message || "unknown error"), "error")
        }
    }

    // ------------------------------------------------------------------
    // Generic confirmation flow (tweaks + shader caches)
    // ------------------------------------------------------------------
    function openConfirm(spec) {
        confirmSpec = spec || ({})
        confirmDialog.show(spec)
    }

    function performConfirm() {
        var spec = confirmSpec || ({})
        if (!api) return
        if (spec.action === "tweak") {
            var enable = spec.enable === true
            var res = api.applyTweak(spec.name, enable)
            if (res && res.ok) toastStack.show(res.message || (enable ? "Tweak applied." : "Original state restored."), res.noop ? "info" : "success")
            else toastStack.show((res && res.message) ? res.message : "The tweak could not be applied.", "error")
            return
        }
        if (spec.action === "shader_clear") {
            var r1 = api.applyShaderClear(spec.token || "")
            if (r1 && r1.ok) toastStack.show(r1.message || "Shader cache cleared.", "success")
            else toastStack.show((r1 && r1.message) ? r1.message : "Could not clear the shader cache.", "error")
            return
        }
        if (spec.action === "shader_restore") {
            var r2 = api.applyShaderRestore(spec.token || "")
            if (r2 && r2.ok) toastStack.show(r2.message || "Shader cache restored.", "success")
            else toastStack.show((r2 && r2.message) ? r2.message : "Could not restore the shader cache.", "error")
        }
    }

    Connections {
        target: backend
        function onGamesChanged() { app.recalcCounts() }
        function onToast(message, kind) { toastStack.show(message, kind) }
        function onPageRequested(page) { app.navigate(page) }
    }

    Component.onCompleted: {
        recalcCounts()
        onPageChanged(currentPage)
    }

    onCurrentPageChanged: onPageChanged(currentPage)

    // Ambient background
    Rectangle {
        anchors.fill: parent
        color: Theme.bg0
    }
    Canvas {
        id: ambient
        anchors.fill: parent
        opacity: 0.95
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            var w = width, h = height
            ctx.clearRect(0, 0, w, h)
            var base = ctx.createLinearGradient(0, 0, w, h)
            base.addColorStop(0.0, "#070910")
            base.addColorStop(0.55, "#0A0D18")
            base.addColorStop(1.0, "#080B14")
            ctx.fillStyle = base
            ctx.fillRect(0, 0, w, h)

            var glow1 = ctx.createRadialGradient(w * 0.78, h * 0.05, 0, w * 0.78, h * 0.05, w * 0.52)
            glow1.addColorStop(0.0, "rgba(109, 74, 232, 0.30)")
            glow1.addColorStop(0.45, "rgba(70, 52, 170, 0.10)")
            glow1.addColorStop(1.0, "rgba(70, 52, 170, 0.0)")
            ctx.fillStyle = glow1
            ctx.fillRect(0, 0, w, h)

            var glow2 = ctx.createRadialGradient(w * 0.10, h * 0.95, 0, w * 0.10, h * 0.95, w * 0.48)
            glow2.addColorStop(0.0, "rgba(14, 165, 196, 0.18)")
            glow2.addColorStop(0.5, "rgba(14, 140, 180, 0.05)")
            glow2.addColorStop(1.0, "rgba(14, 140, 180, 0.0)")
            ctx.fillStyle = glow2
            ctx.fillRect(0, 0, w, h)

            var glow3 = ctx.createRadialGradient(w * 0.45, h * 0.42, 0, w * 0.45, h * 0.42, w * 0.35)
            glow3.addColorStop(0.0, "rgba(139, 92, 246, 0.06)")
            glow3.addColorStop(1.0, "rgba(139, 92, 246, 0.0)")
            ctx.fillStyle = glow3
            ctx.fillRect(0, 0, w, h)
        }
    }

    Sidebar {
        id: sidebar
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        currentPage: app.currentPage
        gamesCount: app.totalCount
        gameRunning: app.runningCount > 0
        sessionLabel: (info && info.session && info.session.kde_version) ? ("KDE Plasma " + info.session.kde_version + " · " + (info.session.type === "wayland" ? "Wayland" : (info.session.type || "Session"))) : "KDE Plasma"
        versionLabel: "v" + ((api && api.version) ? api.version : "0.1.0") + ((info && info.session && info.session.distro) ? " · " + info.session.distro : "")
        onNavigate: function(page) { app.navigate(page) }
    }

    Item {
        id: contentArea
        anchors.left: sidebar.right
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom

        TopBar {
            id: topBar
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            title: app.pageTitles[app.currentPage] || "Optimax"
            subtitle: app.subtitle
            gpuChip: app.gpuChip
            displayChip: app.displayChip
            sessionChip: app.sessionChip
            runningCount: app.runningCount
        }

        StackLayout {
            id: pageStack
            anchors.top: topBar.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            currentIndex: app.pageOrder.indexOf(app.currentPage)

            LibraryPage {
                id: libraryPage
                backend: app.api
                onOptimizeRequested: function(gameId) { app.openOptimize(gameId) }
                onNavigate: function(page) { app.navigate(page) }
            }

            SystemPage {
                id: systemPage
                backend: app.api
                onConfirmRequested: function(spec) { app.openConfirm(spec) }
            }

            ProtonPage {
                id: protonPage
                backend: app.api
                onConfirmRequested: function(spec) { app.openConfirm(spec) }
            }

            MonitorPage {
                id: monitorPage
                backend: app.api
            }

            PresetsPage {
                id: presetsPage
                backend: app.api
                onPreviewRequested: function(gameId, presetId) { app.openPreview(gameId, presetId, true) }
                onRevertRequested: function(gameId) { app.openRevert(gameId) }
            }
        }
    }

    PreviewDialog {
        id: previewDialog
        onConfirmed: app.performPreviewConfirm()
        onPresetChanged: function(presetId) { app.refreshPreview(presetId) }
    }

    ConfirmDialog {
        id: confirmDialog
        onConfirmed: app.performConfirm()
    }

    ToastStack {
        id: toastStack
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.rightMargin: 22
        anchors.topMargin: 72
    }
}
