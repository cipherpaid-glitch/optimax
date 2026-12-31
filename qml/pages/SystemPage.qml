import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: root
    property var backend: null
    signal confirmRequested(var spec)

    readonly property var info: (backend && backend.systemInfo) ? backend.systemInfo : ({})
    readonly property var cpu: (info && info.cpu) ? info.cpu : ({})
    readonly property var gpu: (info && info.gpu) ? info.gpu : ({})
    readonly property var mem: (info && info.memory) ? info.memory : ({})
    readonly property var display: (info && info.display) ? info.display : ({})
    readonly property var session: (info && info.session) ? info.session : ({})
    readonly property var tools: (info && info.tools) ? info.tools : ({})
    readonly property var warnings: (info && info.warnings) ? info.warnings : []
    readonly property var tweakStates: (backend && backend.tweakStates) ? backend.tweakStates : ({})
    property string pendingTweak: ""

    readonly property var tweakDefs: [
        {
            "name": "cpu_governor", "icon": "../../assets/icons/cpu.svg",
            "title": "Performance CPU governor",
            "desc": "Pins every CPU core to the performance governor while gaming. Uses pkexec, so polkit asks for administrator approval. Original governors are saved and restored on toggle-off, when a preset game exits, or when Optimax closes."
        },
        {
            "name": "kde_effects", "icon": "../../assets/icons/sparkles.svg",
            "title": "Disable KDE visual effects while gaming",
            "desc": "Unloads KWin visual effect plugins (blur, glass, …) so the GPU spends its time on the game. KWin 6 on Wayland cannot turn compositing off, so effect plugins are unloaded and reloaded on restore."
        },
        {
            "name": "inhibit", "icon": "../../assets/icons/lock.svg",
            "title": "Prevent screen lock, idle suspend & lid sleep",
            "desc": "Inhibits the KDE screen locker via org.kde.KWin ScreenSaver D-Bus and blocks idle/sleep/lid-switch with systemd-inhibit. Released on toggle-off, game exit and app close."
        }
    ]

    function isActive(name) {
        return !!(tweakStates && tweakStates[name] && tweakStates[name].active)
    }
    function isAvailable(name) {
        return !!(tweakStates && tweakStates[name] && tweakStates[name].available)
    }
    function requestTweak(name) {
        if (!backend || root.pendingTweak !== "") return
        var enable = !isActive(name)
        var pv = backend.previewTweak(name, enable)
        root.confirmRequested({
            "action": "tweak", "name": name, "enable": enable,
            "title": pv.title || name,
            "subtitle": (enable ? "Turn on: " : "Restore: ") + (pv.title || name) + (pv.needs_auth ? "  ·  administrator approval via pkexec" : ""),
            "steps": pv.steps || [],
            "commandText": pv.command_text || "",
            "warning": pv.warning || "",
            "blocked": pv.available === false,
            "confirmLabel": enable ? "Apply tweak" : "Restore original",
            "confirmVariant": enable ? "primary" : "danger"
        })
    }
    function refresh() {
        if (backend) backend.refreshSystem()
    }
    function governorTone(g) {
        return g === "performance" ? "violet" : "muted"
    }

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.leftMargin: 26
        anchors.rightMargin: 22
        anchors.topMargin: 6
        anchors.bottomMargin: 10
        clip: true
        contentWidth: width
        contentHeight: col.implicitHeight + 8
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: col
            width: flick.width - 8
            spacing: 13

            // ---- System summary tiles ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 11

                InfoTile {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    Layout.preferredHeight: 128
                    label: "Processor"
                    iconSource: "../../assets/icons/cpu.svg"
                    accent: "#8B5CF6"
                    headline: root.cpu.model || "Unknown CPU"
                    subline: (root.cpu.physical || 0) + " cores · " + (root.cpu.logical || 0) + " threads · " + (root.cpu.driver || "driver unknown")
                    chips: [
                        { "text": (root.cpu.governor || "unknown") + " gov", "tone": root.governorTone(root.cpu.governor) },
                        { "text": root.cpu.can_performance ? "performance ready" : "no perf governor", "tone": root.cpu.can_performance ? "ok" : "warn" }
                    ]
                }
                InfoTile {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    Layout.preferredHeight: 128
                    label: "Graphics"
                    iconSource: "../../assets/icons/gauge.svg"
                    accent: "#22D3EE"
                    headline: (root.gpu.vendor_label || "GPU") + " " + (root.gpu.short_model || root.gpu.model || "Unknown")
                    subline: (root.gpu.driver || "driver") + (root.gpu.mesa ? " · Mesa " + root.gpu.mesa : "") + (root.gpu.memory ? " · " + root.gpu.memory : "")
                    chips: [
                        { "text": (root.gpu.driver || "driver"), "tone": "cyan" },
                        { "text": root.gpu.memory && root.gpu.memory.indexOf("Shared") === 0 ? "shared memory" : (root.gpu.memory || "VRAM n/a"), "tone": "muted" }
                    ]
                }
                InfoTile {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    Layout.preferredHeight: 128
                    label: "Memory"
                    iconSource: "../../assets/icons/layers.svg"
                    accent: "#A78BFA"
                    headline: (root.mem.total_text || "0 B") + " RAM"
                    subline: "Swap " + (root.mem.swap_text || "0 B") + " · " + (root.mem.ram_gib || 0) + " GiB usable"
                    chips: [
                        { "text": (root.mem.ram_gib || 0) < 8 ? "tight for gaming" : "ample", "tone": (root.mem.ram_gib || 0) < 8 ? "warn" : "ok" },
                        { "text": "DDR system memory", "tone": "muted" }
                    ]
                }
                InfoTile {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    Layout.preferredHeight: 128
                    label: "Display & session"
                    iconSource: "../../assets/icons/monitor.svg"
                    accent: "#34D399"
                    headline: root.display.available
                              ? ((root.display.name || "Display") + " · " + root.display.width + "×" + root.display.height + " @ " + Math.round(root.display.refresh_hz || 0) + " Hz")
                              : "Display info unavailable"
                    subline: (root.session.desktop || "Session") + (root.session.kde_version ? " " + root.session.kde_version : "") + " · " + (root.session.type === "wayland" ? "Wayland" : (root.session.type || "session")) + (root.display.max_refresh_hz ? " · max " + Math.round(root.display.max_refresh_hz) + " Hz" : "")
                    chips: [
                        { "text": "VRR " + (root.display.vrr || "unknown"), "tone": root.display.vrr_capable ? (root.display.vrr_enabled ? "ok" : "warn") : "muted" },
                        { "text": "HDR " + (root.display.hdr || "unknown"), "tone": root.display.hdr_capable ? (root.display.hdr_enabled ? "ok" : "warn") : "muted" },
                        { "text": root.session.kernel ? "kernel " + root.session.kernel.split("-")[0] : "kernel", "tone": "muted" }
                    ]
                }
            }

            // ---- Tweaks header ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    text: "REVERSIBLE SESSION TWEAKS"
                    color: "#8B96AF"
                    font.family: "Noto Sans"
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.3
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: "Every change is shown first and restored afterwards."
                    color: "#6E7891"
                    font.family: "Noto Sans"
                    font.pixelSize: 10
                }
                PillButton {
                    text: "Refresh"
                    iconSource: "../../assets/icons/refresh.svg"
                    variant: "secondary"
                    Layout.preferredHeight: 32
                    font.pixelSize: 11
                    onClicked: root.refresh()
                }
            }

            // ---- Tweak rows ----
            Repeater {
                model: root.tweakDefs
                delegate: Rectangle {
                    id: tweakRow
                    required property var modelData
                    readonly property bool active: root.isActive(modelData.name)
                    readonly property bool avail: root.isAvailable(modelData.name)
                    readonly property bool busy: root.pendingTweak === modelData.name
                    Layout.fillWidth: true
                    Layout.preferredHeight: 86
                    radius: 17
                    color: active
                           ? "#F21B1A38"
                           : (hoverMouse.containsMouse && avail ? "#F2181E30" : "#EB131826")
                    border.width: 1
                    border.color: active ? "#778B5CF6" : (hoverMouse.containsMouse && avail ? "#448B5CF6" : "#20FFFFFF")
                    Behavior on color { ColorAnimation { duration: 140 } }
                    Behavior on border.color { ColorAnimation { duration: 140 } }

                    HoverHandler { id: hoverMouse }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 15
                        anchors.rightMargin: 15
                        spacing: 13

                        Rectangle {
                            Layout.preferredWidth: 42
                            Layout.preferredHeight: 42
                            radius: 13
                            color: tweakRow.active ? "#338B5CF6" : "#1AFFFFFF"
                            border.width: 1
                            border.color: tweakRow.active ? "#668B5CF6" : "#24FFFFFF"
                            Image {
                                anchors.centerIn: parent
                                source: tweakRow.modelData.icon
                                sourceSize: Qt.size(40, 40)
                                width: 20; height: 20
                                opacity: tweakRow.avail ? 0.95 : 0.4
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            RowLayout {
                                spacing: 8
                                Layout.fillWidth: true
                                Text {
                                    text: tweakRow.modelData.title
                                    color: tweakRow.avail ? "#F3F6FF" : "#8E98B0"
                                    font.family: "Noto Sans"
                                    font.pixelSize: 13
                                    font.weight: Font.Bold
                                }
                                Rectangle {
                                    visible: tweakRow.active
                                    height: 19; radius: 9.5
                                    width: activeTxt.implicitWidth + 16
                                    color: "#2234D399"; border.width: 1; border.color: "#5534D399"
                                    Text { id: activeTxt; anchors.centerIn: parent; text: "ACTIVE"; color: "#A7F3D0"; font.family: "Noto Sans"; font.pixelSize: 8; font.weight: Font.DemiBold; font.letterSpacing: 0.9 }
                                }
                                Rectangle {
                                    visible: !tweakRow.avail
                                    height: 19; radius: 9.5
                                    width: unavailTxt.implicitWidth + 16
                                    color: "#22FBBF24"; border.width: 1; border.color: "#55FBBF24"
                                    Text { id: unavailTxt; anchors.centerIn: parent; text: "UNAVAILABLE"; color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 8; font.weight: Font.DemiBold; font.letterSpacing: 0.9 }
                                }
                            }
                            Text {
                                Layout.fillWidth: true
                                text: tweakRow.avail ? tweakRow.modelData.desc : (tweakRow.modelData.name === "kde_effects"
                                      ? "Requires a KDE Plasma session with qdbus6 installed (KWin /Effects D-Bus service)."
                                      : (tweakRow.modelData.name === "cpu_governor"
                                         ? "This CPU driver does not expose a 'performance' scaling governor."
                                         : "Requires KDE Plasma with qdbus6 or systemd-inhibit installed."))
                                color: tweakRow.avail ? "#8E98B0" : "#7A8399"
                                font.family: "Noto Sans"
                                font.pixelSize: 11
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                lineHeight: 1.12
                            }
                        }

                        ToggleSwitch {
                            checked: tweakRow.active
                            enabled: tweakRow.avail && !tweakRow.busy && root.pendingTweak === ""
                            busy: tweakRow.busy
                            Layout.alignment: Qt.AlignVCenter
                            onToggleRequested: root.requestTweak(tweakRow.modelData.name)
                        }
                    }
                }
            }

            // ---- Warnings & advice ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    text: "CONDITIONS & ADVICE"
                    color: "#8B96AF"
                    font.family: "Noto Sans"
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.3
                }
                Rectangle {
                    visible: root.warnings.length > 0
                    height: 19; radius: 9.5
                    width: warnCount.implicitWidth + 14
                    color: "#22FBBF24"; border.width: 1; border.color: "#44FBBF24"
                    Text { id: warnCount; anchors.centerIn: parent; text: root.warnings.length + ""; color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.Bold }
                }
                Item { Layout.fillWidth: true }
            }

            Repeater {
                model: root.warnings
                delegate: Rectangle {
                    id: warnCard
                    required property var modelData
                    readonly property bool isWarn: modelData.level === "warn"
                    Layout.fillWidth: true
                    implicitHeight: warnCol.implicitHeight + 24
                    radius: 15
                    color: isWarn ? "#14FBBF24" : "#10FFFFFF"
                    border.width: 1
                    border.color: isWarn ? "#3DFBBF24" : "#1FFFFFFF"
                    ColumnLayout {
                        id: warnCol
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: 13
                        spacing: 4
                        RowLayout {
                            spacing: 8
                            Layout.fillWidth: true
                            Image {
                                source: warnCard.isWarn ? "../../assets/icons/alert.svg" : "../../assets/icons/info.svg"
                                sourceSize: Qt.size(26, 26); width: 14; height: 14
                                opacity: warnCard.isWarn ? 1.0 : 0.7
                                Layout.alignment: Qt.AlignTop
                            }
                            Text {
                                Layout.fillWidth: true
                                text: warnCard.modelData.title || ""
                                color: warnCard.isWarn ? "#FDE68A" : "#DDE3F5"
                                font.family: "Noto Sans"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                wrapMode: Text.WordWrap
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.leftMargin: 22
                            text: warnCard.modelData.detail || ""
                            color: "#9AA4BC"
                            font.family: "Noto Sans"
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            lineHeight: 1.14
                        }
                        TextEdit {
                            visible: (warnCard.modelData.advice || "") !== ""
                            Layout.fillWidth: true
                            Layout.leftMargin: 22
                            text: warnCard.modelData.advice || ""
                            readOnly: true
                            selectByMouse: true
                            color: (warnCard.modelData.advice || "").indexOf("sudo ") === 0 || (warnCard.modelData.advice || "").indexOf("kscreen-doctor") >= 0 ? "#C7D2FE" : "#A7B4D6"
                            selectionColor: "#558B5CF6"
                            font.family: (warnCard.modelData.advice || "").indexOf("sudo ") === 0 || (warnCard.modelData.advice || "").indexOf("kscreen-doctor") >= 0 ? "Noto Sans Mono" : "Noto Sans"
                            font.pixelSize: (warnCard.modelData.advice || "").indexOf("sudo ") === 0 || (warnCard.modelData.advice || "").indexOf("kscreen-doctor") >= 0 ? 10 : 11
                            wrapMode: TextEdit.WrapAnywhere
                        }
                    }
                }
            }

            // ---- GPU advice + tool status ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Layout.alignment: Qt.AlignTop

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    implicitHeight: gpuAdviceCol.implicitHeight + 26
                    radius: 17
                    color: "#EB131826"; border.width: 1; border.color: "#20FFFFFF"
                    ColumnLayout {
                        id: gpuAdviceCol
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: 15
                        spacing: 6
                        Text {
                            text: (root.gpu.vendor_label || "GPU").toUpperCase() + " ADVICE"
                            color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.2
                        }
                        Repeater {
                            model: (root.gpu && root.gpu.advice) ? root.gpu.advice : []
                            delegate: RowLayout {
                                required property string modelData
                                Layout.fillWidth: true
                                spacing: 7
                                Rectangle { width: 5; height: 5; radius: 2.5; color: "#67E8F9"; Layout.alignment: Qt.AlignTop; Layout.topMargin: 5 }
                                Text { Layout.fillWidth: true; text: modelData; color: "#B6C0D8"; font.family: "Noto Sans"; font.pixelSize: 11; wrapMode: Text.WordWrap; lineHeight: 1.15 }
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    implicitHeight: toolCol.implicitHeight + 26
                    radius: 17
                    color: "#EB131826"; border.width: 1; border.color: "#20FFFFFF"
                    ColumnLayout {
                        id: toolCol
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: 15
                        spacing: 7
                        Text {
                            text: "GAMING TOOL STACK"
                            color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.2
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 6
                            Repeater {
                                model: ["gamemoderun", "mangohud", "gamescope", "steam", "kscreen-doctor", "qdbus6", "pkexec", "systemd-inhibit", "nvidia-smi"]
                                delegate: Rectangle {
                                    id: toolChip
                                    required property string modelData
                                    readonly property var t: root.tools[modelData] ? root.tools[modelData] : ({ "available": false, "label": modelData, "hint": "" })
                                    height: 24; radius: 12
                                    width: chipRow.implicitWidth + 20
                                    color: t.available ? "#1A34D399" : "#14FBBF24"
                                    border.width: 1
                                    border.color: t.available ? "#4434D399" : "#3DFBBF24"
                                    Row {
                                        id: chipRow
                                        anchors.centerIn: parent
                                        spacing: 6
                                        Rectangle { width: 6; height: 6; radius: 3; color: toolChip.t.available ? "#34D399" : "#FBBF24"; anchors.verticalCenter: parent.verticalCenter }
                                        Text {
                                            text: toolChip.t.label + (toolChip.t.available ? "" : "  missing")
                                            color: toolChip.t.available ? "#A7F3D0" : "#FDE68A"
                                            font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.Medium
                                        }
                                    }
                                }
                            }
                        }
                        Rectangle {
                            visible: (root.info.install_hint || "") !== ""
                            Layout.fillWidth: true
                            implicitHeight: hintCol.implicitHeight + 14
                            radius: 10
                            color: "#CC070A12"; border.width: 1; border.color: "#1FFFFFFF"
                            ColumnLayout {
                                id: hintCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 9
                                spacing: 3
                                Text { text: "INSTALL GAMING TOOLS (you run this; Optimax never runs sudo)"; color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.8 }
                                TextEdit {
                                    Layout.fillWidth: true
                                    text: root.info.install_hint || ""
                                    readOnly: true; selectByMouse: true
                                    color: "#C7D2FE"; selectionColor: "#558B5CF6"
                                    font.family: "Noto Sans Mono"; font.pixelSize: 10
                                    wrapMode: TextEdit.WrapAnywhere
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
