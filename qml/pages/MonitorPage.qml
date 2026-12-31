import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: root
    property var backend: null

    readonly property var mon: (backend && backend.monitorData) ? backend.monitorData : ({})
    readonly property var cpu: (mon && mon.cpu) ? mon.cpu : ({})
    readonly property var gpu: (mon && mon.gpu) ? mon.gpu : ({})
    readonly property var mem: (mon && mon.memory) ? mon.memory : ({})
    readonly property var mango: (mon && mon.mangohud) ? mon.mangohud : ({})
    readonly property var history: (mon && mon.history) ? mon.history : ({})
    readonly property bool hasData: mon && mon.ts !== undefined

    function fmt(v, digits, suffix) {
        if (v === null || v === undefined || isNaN(v)) return "—"
        var n = Number(v)
        if (digits === 0) return Math.round(n) + (suffix || "")
        return n.toFixed(digits) + (suffix || "")
    }
    function bytesText(b) {
        if (b === null || b === undefined) return "—"
        var n = Number(b)
        if (n <= 0) return "0 B"
        if (n >= 1073741824) return (n / 1073741824).toFixed(1) + " GiB"
        if (n >= 1048576) return (n / 1048576).toFixed(0) + " MiB"
        if (n >= 1024) return (n / 1024).toFixed(0) + " KiB"
        return n + " B"
    }
    function historyFor(key) {
        return (history && history[key]) ? history[key] : []
    }
    function fpsLive() {
        return mango && mango.available === true && mango.stale !== true && mango.fps !== null && mango.fps !== undefined
    }
    function mangoHeadline() {
        if (!mango || mango.available !== true) return "No MangoHud frame log yet"
        if (mango.stale === true) return "MangoHud log is idle"
        return "MangoHud telemetry is live"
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
            spacing: 12

            // ---- MangoHud status banner ----
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: mangoRow.implicitHeight + 20
                radius: 15
                color: root.fpsLive() ? "#1634D399" : "#14FBBF24"
                border.width: 1
                border.color: root.fpsLive() ? "#4034D399" : "#3DFBBF24"
                RowLayout {
                    id: mangoRow
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 11
                    spacing: 11
                    Rectangle {
                        Layout.preferredWidth: 34; Layout.preferredHeight: 34; radius: 11
                        color: root.fpsLive() ? "#2234D399" : "#22FBBF24"
                        border.width: 1; border.color: root.fpsLive() ? "#5534D399" : "#55FBBF24"
                        Image {
                            anchors.centerIn: parent
                            source: root.fpsLive() ? "../../assets/icons/activity.svg" : "../../assets/icons/info.svg"
                            sourceSize: Qt.size(30, 30); width: 16; height: 16
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        RowLayout {
                            spacing: 8
                            Text {
                                text: root.mangoHeadline()
                                color: root.fpsLive() ? "#A7F3D0" : "#FDE68A"
                                font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.DemiBold
                            }
                            Rectangle {
                                visible: root.fpsLive()
                                height: 19; radius: 9.5; width: liveTxt.implicitWidth + 16
                                color: "#2234D399"; border.width: 1; border.color: "#5534D399"
                                Text { id: liveTxt; anchors.centerIn: parent; text: "LIVE"; color: "#A7F3D0"; font.family: "Noto Sans"; font.pixelSize: 8; font.weight: Font.DemiBold; font.letterSpacing: 1.0 }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: {
                                if (root.mango && root.mango.message) return root.mango.message
                                if (root.fpsLive()) return "Reading " + (root.mango.source || "MangoHud CSV log") + (root.mango.age_s !== null && root.mango.age_s !== undefined ? "  ·  updated " + root.mango.age_s + "s ago" : "")
                                return "FPS and frametime come from MangoHud's CSV log. Launch a game after applying an Optimax preset to enable logging."
                            }
                            color: root.fpsLive() ? "#9AB8C9" : "#C9B98C"
                            font.family: "Noto Sans"; font.pixelSize: 11; wrapMode: Text.WordWrap; lineHeight: 1.15
                        }
                        Text {
                            visible: !root.fpsLive() && !!(root.mango && root.mango.search_dirs && root.mango.search_dirs.length > 0)
                            Layout.fillWidth: true
                            text: "Looking in: " + ((root.mango.search_dirs || []).join("   ·   "))
                            color: "#7C87A0"; font.family: "Noto Sans Mono"; font.pixelSize: 9; elide: Text.ElideMiddle
                        }
                    }
                }
            }

            // ---- Headline tiles ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 11

                // FPS
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 122
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#22FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB1A2032" } GradientStop { position: 1.0; color: "#D90E131F" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 15; spacing: 3
                        RowLayout {
                            spacing: 7
                            Image { source: "../../assets/icons/gauge.svg"; sourceSize: Qt.size(24, 24); width: 13; height: 13; opacity: 0.8 }
                            Text { text: "FRAMES PER SECOND"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Rectangle {
                                visible: root.fpsLive()
                                width: 7; height: 7; radius: 4; color: "#34D399"
                            }
                        }
                        RowLayout {
                            spacing: 6
                            Text {
                                text: root.fpsLive() ? root.fmt(root.mango.fps, 1, "") : "—"
                                color: root.fpsLive() ? "#F5F7FF" : "#7A8399"
                                font.family: "Noto Sans"; font.pixelSize: 34; font.weight: Font.Bold
                            }
                            Text { visible: root.fpsLive(); text: "FPS"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 8 }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: root.fpsLive()
                                  ? ("Frametime " + (root.mango.frametime_ms !== null && root.mango.frametime_ms !== undefined ? root.fmt(root.mango.frametime_ms, 2, " ms") : "—"))
                                  : "Needs MangoHud CSV log"
                            color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 11; elide: Text.ElideRight
                        }
                    }
                }

                // CPU
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 122
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#22FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB1A2032" } GradientStop { position: 1.0; color: "#D90E131F" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 15; spacing: 3
                        RowLayout {
                            spacing: 7
                            Image { source: "../../assets/icons/cpu.svg"; sourceSize: Qt.size(24, 24); width: 13; height: 13; opacity: 0.8 }
                            Text { text: "PROCESSOR"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                        }
                        RowLayout {
                            spacing: 6
                            Text {
                                text: root.fmt(root.cpu.usage_pct, 0, "")
                                color: root.cpu.usage_pct === null || root.cpu.usage_pct === undefined ? "#7A8399" : "#F5F7FF"
                                font.family: "Noto Sans"; font.pixelSize: 34; font.weight: Font.Bold
                            }
                            Text { visible: root.cpu.usage_pct !== null && root.cpu.usage_pct !== undefined; text: "%"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 8 }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: "Temp " + root.fmt(root.cpu.temp_c, 1, " °C") + "  ·  " + (root.cpu.freq_mhz ? Math.round(root.cpu.freq_mhz) + " MHz" : "freq n/a")
                            color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 11; elide: Text.ElideRight
                        }
                    }
                }

                // GPU
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 122
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#22FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB1A2032" } GradientStop { position: 1.0; color: "#D90E131F" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 15; spacing: 3
                        RowLayout {
                            spacing: 7
                            Image { source: "../../assets/icons/monitor.svg"; sourceSize: Qt.size(24, 24); width: 13; height: 13; opacity: 0.8 }
                            Text { text: "GRAPHICS"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Text { text: root.gpu.source || ""; color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 9; elide: Text.ElideRight; Layout.maximumWidth: 110 }
                        }
                        RowLayout {
                            spacing: 6
                            Text {
                                text: root.fmt(root.gpu.usage_pct, 0, "")
                                color: root.gpu.usage_pct === null || root.gpu.usage_pct === undefined ? "#7A8399" : "#F5F7FF"
                                font.family: "Noto Sans"; font.pixelSize: 34; font.weight: Font.Bold
                            }
                            Text { visible: root.gpu.usage_pct !== null && root.gpu.usage_pct !== undefined; text: "%"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 8 }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: {
                                var parts = ["Temp " + root.fmt(root.gpu.temp_c, 1, " °C")]
                                if (root.gpu.vram_total) parts.push(root.bytesText(root.gpu.vram_used) + " / " + root.bytesText(root.gpu.vram_total) + " VRAM")
                                return parts.join("  ·  ")
                            }
                            color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 11; elide: Text.ElideRight
                        }
                    }
                }

                // Memory
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 122
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#22FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB1A2032" } GradientStop { position: 1.0; color: "#D90E131F" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 15; spacing: 3
                        RowLayout {
                            spacing: 7
                            Image { source: "../../assets/icons/layers.svg"; sourceSize: Qt.size(24, 24); width: 13; height: 13; opacity: 0.8 }
                            Text { text: "MEMORY"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                        }
                        RowLayout {
                            spacing: 6
                            Text {
                                text: root.fmt(root.mem.used_pct, 0, "")
                                color: root.mem.used_pct === null || root.mem.used_pct === undefined ? "#7A8399" : "#F5F7FF"
                                font.family: "Noto Sans"; font.pixelSize: 34; font.weight: Font.Bold
                            }
                            Text { visible: root.mem.used_pct !== null && root.mem.used_pct !== undefined; text: "%"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 8 }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: root.bytesText(root.mem.used) + " used of " + root.bytesText(root.mem.total)
                            color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 11; elide: Text.ElideRight
                        }
                    }
                }
            }

            // ---- Graphs 2x2 ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                // CPU graph
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 206
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#20FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB161B2B" } GradientStop { position: 1.0; color: "#D90C1019" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 13; anchors.bottomMargin: 12; spacing: 4
                        RowLayout {
                            spacing: 7
                            Rectangle { width: 7; height: 7; radius: 3.5; color: "#8B5CF6" }
                            Text { text: "CPU UTILISATION"; color: "#A6B0C8"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Text { text: root.fmt(root.cpu.usage_pct, 0, "%"); color: "#C4B5FD"; font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.Bold }
                        }
                        LineGraph {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            values: root.historyFor("cpu")
                            lineColor: "#8B5CF6"
                            fillColor: "#558B5CF6"
                            maxValue: 100
                            maxSamples: 90
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "now"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9 }
                            Item { Layout.fillWidth: true }
                            Text { text: "last 90 s"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9 }
                        }
                    }
                }

                // GPU graph
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 206
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#20FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB161B2B" } GradientStop { position: 1.0; color: "#D90C1019" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 13; anchors.bottomMargin: 12; spacing: 4
                        RowLayout {
                            spacing: 7
                            Rectangle { width: 7; height: 7; radius: 3.5; color: "#22D3EE" }
                            Text { text: "GPU UTILISATION"; color: "#A6B0C8"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Text { text: root.fmt(root.gpu.usage_pct, 0, "%"); color: "#A5F3FC"; font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.Bold }
                        }
                        LineGraph {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            values: root.historyFor("gpu")
                            lineColor: "#22D3EE"
                            fillColor: "#5522D3EE"
                            maxValue: 100
                            maxSamples: 90
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: root.gpu.source ? root.gpu.source : "sampling…"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: "last 90 s"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9 }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                // RAM graph
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 190
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#20FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB161B2B" } GradientStop { position: 1.0; color: "#D90C1019" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 13; anchors.bottomMargin: 12; spacing: 4
                        RowLayout {
                            spacing: 7
                            Rectangle { width: 7; height: 7; radius: 3.5; color: "#34D399" }
                            Text { text: "RAM USED"; color: "#A6B0C8"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Text { text: root.fmt(root.mem.used_pct, 0, "%"); color: "#A7F3D0"; font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.Bold }
                        }
                        LineGraph {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            values: root.historyFor("ram")
                            lineColor: "#34D399"
                            fillColor: "#5534D399"
                            maxValue: 100
                            maxSamples: 90
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "last 90 s"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9 }
                            Item { Layout.fillWidth: true }
                            Text { text: root.bytesText(root.mem.total) + " installed"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9 }
                        }
                    }
                }

                // FPS graph
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.preferredHeight: 190
                    radius: 18; color: "transparent"; border.width: 1; border.color: "#20FFFFFF"
                    gradient: Gradient { GradientStop { position: 0.0; color: "#EB161B2B" } GradientStop { position: 1.0; color: "#D90C1019" } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 13; anchors.bottomMargin: 12; spacing: 4
                        RowLayout {
                            spacing: 7
                            Rectangle { width: 7; height: 7; radius: 3.5; color: "#A78BFA" }
                            Text { text: "FPS FROM MANGOHUD"; color: "#A6B0C8"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: root.fpsLive() ? root.fmt(root.mango.fps, 1, " fps") : "—"
                                color: root.fpsLive() ? "#DDD6FE" : "#6E7891"
                                font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.Bold
                            }
                        }
                        Item {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            LineGraph {
                                anchors.fill: parent
                                visible: root.fpsLive()
                                values: root.historyFor("fps")
                                lineColor: "#A78BFA"
                                fillColor: "#55A78BFA"
                                autoScale: true
                                maxSamples: 90
                            }
                            Text {
                                anchors.centerIn: parent
                                visible: !root.fpsLive()
                                text: "Frame-rate graph appears when MangoHud is logging"
                                color: "#67718A"; font.family: "Noto Sans"; font.pixelSize: 11
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: root.fpsLive() && root.mango.frametime_ms !== null && root.mango.frametime_ms !== undefined ? ("frametime " + root.fmt(root.mango.frametime_ms, 2, " ms")) : "MangoHud log not active"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9; Layout.fillWidth: true; elide: Text.ElideRight }
                            Text { text: "last 90 s"; color: "#5F6A82"; font.family: "Noto Sans"; font.pixelSize: 9 }
                        }
                    }
                }
            }

            // ---- Footnote on telemetry sources ----
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Image { source: "../../assets/icons/info.svg"; sourceSize: Qt.size(24, 24); width: 13; height: 13; opacity: 0.55 }
                Text {
                    Layout.fillWidth: true
                    text: "CPU and RAM from /proc and hwmon  ·  GPU "
                          + (root.gpu.vendor === "intel" ? "from i915 DRM engine counters"
                             : (root.gpu.vendor === "amd" ? "from amdgpu gpu_busy_percent"
                                : (root.gpu.vendor === "nvidia" ? "from nvidia-smi"
                                   : "usage is not available for this GPU driver")))
                          + "  ·  FPS and frametime from MangoHud CSV logs  ·  samples once per second while this page is open"
                    color: "#69738C"; font.family: "Noto Sans"; font.pixelSize: 10; wrapMode: Text.WordWrap
                }
            }
        }
    }
}
