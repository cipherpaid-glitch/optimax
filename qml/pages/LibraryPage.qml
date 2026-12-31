import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../theme.js" as Theme

Item {
    id: root
    property var backend: null
    property string activeLauncher: "all"
    property string searchText: ""
    property var filtered: []
    property var launcherChips: []
    property var gamePresets: ({})
    signal optimizeRequested(string gameId)
    signal navigate(string page)

    readonly property var nowPlaying: (backend && backend.runningGames && backend.runningGames.length > 0) ? backend.runningGames[0] : null
    readonly property var errors: (backend && backend.detectionErrors) ? backend.detectionErrors : []

    function runningMap() {
        var m = {}
        if (backend && backend.runningGames) {
            for (var i = 0; i < backend.runningGames.length; ++i) {
                m[backend.runningGames[i].game_id] = true
            }
        }
        return m
    }

    function rebuildChips() {
        var chips = [{ "id": "all", "label": "All", "count": backend && backend.games ? backend.games.length : 0 }]
        var order = ["steam", "heroic", "lutris", "bottles", "desktop"]
        var names = { "steam": "Steam", "heroic": "Heroic", "lutris": "Lutris", "bottles": "Bottles", "desktop": "Desktop" }
        var launchers = (backend && backend.launchers) ? backend.launchers : ({})
        for (var i = 0; i < order.length; ++i) {
            var id = order[i]
            var info = launchers[id]
            if (info && info.count > 0) {
                chips.push({ "id": id, "label": names[id], "count": info.count })
            }
        }
        root.launcherChips = chips
        if (root.activeLauncher !== "all") {
            var stillThere = false
            for (var j = 0; j < chips.length; ++j) if (chips[j].id === root.activeLauncher) stillThere = true
            if (!stillThere) root.activeLauncher = "all"
        }
    }

    function updateFilter() {
        if (!backend || !backend.games) {
            root.filtered = []
            return
        }
        var q = root.searchText.trim().toLowerCase()
        var running = runningMap()
        var out = []
        for (var i = 0; i < backend.games.length; ++i) {
            var g = backend.games[i]
            if (root.activeLauncher !== "all" && g.launcher !== root.activeLauncher) continue
            if (q !== "" && (g.name || "").toLowerCase().indexOf(q) === -1 && (g.launcher_label || "").toLowerCase().indexOf(q) === -1) continue
            var copy = {}
            for (var k in g) copy[k] = g[k]
            copy.running = running[g.id] === true
            out.push(copy)
        }
        root.filtered = out
    }

    Connections {
        target: root.backend
        function onGamesChanged() { root.rebuildChips(); root.updateFilter() }
        function onRunningGamesChanged() { root.updateFilter() }
        function onLaunchersChanged() { root.rebuildChips(); root.updateFilter() }
    }

    Component.onCompleted: {
        rebuildChips()
        updateFilter()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 26
        anchors.rightMargin: 22
        anchors.topMargin: 14
        anchors.bottomMargin: 12
        spacing: 14

        // Search + filters
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                Layout.preferredWidth: 292
                Layout.preferredHeight: 42
                radius: 13
                color: searchInput.activeFocus ? "#182036" : "#121828"
                border.width: 1
                border.color: searchInput.activeFocus ? "#808B5CF6" : "#1FFFFFFF"
                Behavior on border.color { ColorAnimation { duration: 140 } }

                Image {
                    anchors.left: parent.left
                    anchors.leftMargin: 13
                    anchors.verticalCenter: parent.verticalCenter
                    source: "../../assets/icons/search.svg"
                    sourceSize: Qt.size(32, 32)
                    width: 16; height: 16
                    opacity: 0.5
                }
                Text {
                    anchors.left: searchIconRight.left
                    anchors.leftMargin: 9
                    anchors.verticalCenter: parent.verticalCenter
                    visible: searchInput.text === ""
                    text: "Search games…"
                    color: "#66708A"
                    font.family: "Noto Sans"
                    font.pixelSize: 12
                }
                TextInput {
                    id: searchInput
                    anchors.left: searchIconRight.left
                    anchors.leftMargin: 9
                    anchors.right: clearHit.left
                    anchors.rightMargin: 4
                    anchors.verticalCenter: parent.verticalCenter
                    color: "#EDF1FF"
                    selectionColor: "#558B5CF6"
                    selectedTextColor: "#FFFFFF"
                    font.family: "Noto Sans"
                    font.pixelSize: 12
                    clip: true
                    onTextChanged: { root.searchText = text; root.updateFilter() }
                }
                Item {
                    id: searchIconRight
                    anchors.left: parent.left
                    anchors.leftMargin: 39
                    width: 1; height: 1
                }
                Item {
                    id: clearHit
                    visible: searchInput.text !== ""
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    width: 22; height: 22
                    Rectangle {
                        anchors.fill: parent; radius: 11; color: clearMouse.containsMouse ? "#22FFFFFF" : "transparent"
                        Image { anchors.centerIn: parent; source: "../../assets/icons/close.svg"; sourceSize: Qt.size(24, 24); width: 11; height: 11; opacity: 0.7 }
                    }
                    MouseArea { id: clearMouse; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { searchInput.text = ""; searchInput.forceActiveFocus() } }
                }
            }

            Row {
                spacing: 7
                Repeater {
                    model: root.launcherChips
                    delegate: Rectangle {
                        required property var modelData
                        height: 36
                        width: chipLabel.implicitWidth + 24
                        radius: 18
                        color: root.activeLauncher === modelData.id ? "#2B8B5CF6" : (chipMouse.containsMouse ? "#18FFFFFF" : "#0EFFFFFF")
                        border.width: 1
                        border.color: root.activeLauncher === modelData.id ? "#778B5CF6" : "#1FFFFFFF"
                        Behavior on color { ColorAnimation { duration: 140 } }
                        Text {
                            id: chipLabel
                            anchors.centerIn: parent
                            text: modelData.label + "  " + modelData.count
                            color: root.activeLauncher === modelData.id ? "#EDE9FE" : "#9AA3BA"
                            font.family: "Noto Sans"
                            font.pixelSize: 12
                            font.weight: root.activeLauncher === modelData.id ? Font.DemiBold : Font.Medium
                        }
                        MouseArea {
                            id: chipMouse
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { root.activeLauncher = modelData.id; root.updateFilter() }
                        }
                    }
                }
            }

            Item { Layout.fillWidth: true }

            PillButton {
                Layout.preferredWidth: 42
                Layout.preferredHeight: 42
                text: ""
                iconSource: "../../assets/icons/refresh.svg"
                variant: "secondary"
                onClicked: if (root.backend) root.backend.refreshGames()
            }
        }

        // Now Playing banner
        Rectangle {
            visible: root.nowPlaying !== null
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? 74 : 0
            radius: 18
            color: "transparent"
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#2634D399" }
                GradientStop { position: 0.35; color: "#141A2032" }
                GradientStop { position: 1.0; color: "#D9141A28" }
            }
            border.width: 1
            border.color: "#4434D399"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 14
                spacing: 13

                Rectangle {
                    Layout.preferredWidth: 40
                    Layout.preferredHeight: 40
                    radius: 20
                    color: "#1F34D399"
                    border.width: 1
                    border.color: "#5534D399"
                    Rectangle {
                        anchors.centerIn: parent
                        width: 10; height: 10; radius: 5; color: "#34D399"
                        SequentialAnimation on opacity {
                            loops: Animation.Infinite
                            NumberAnimation { from: 1.0; to: 0.35; duration: 950; easing.type: Easing.InOutSine }
                            NumberAnimation { from: 0.35; to: 1.0; duration: 950; easing.type: Easing.InOutSine }
                        }
                    }
                }

                ColumnLayout {
                    spacing: 1
                    Layout.fillWidth: true
                    Text {
                        text: "NOW PLAYING"
                        color: "#6EE7B7"
                        font.family: "Noto Sans"
                        font.pixelSize: 9
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.5
                    }
                    RowLayout {
                        spacing: 9
                        Layout.fillWidth: true
                        Text {
                            text: root.nowPlaying ? root.nowPlaying.name : ""
                            color: "#F5F7FF"
                            font.family: "Noto Sans"
                            font.pixelSize: 17
                            font.weight: Font.Bold
                            elide: Text.ElideRight
                            Layout.maximumWidth: 560
                        }
                        Text {
                            visible: root.backend && root.backend.runningGames ? root.backend.runningGames.length > 1 : false
                            text: root.backend && root.backend.runningGames ? "+" + (root.backend.runningGames.length - 1) + " more" : ""
                            color: "#86EFAC"
                            font.family: "Noto Sans"
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                        }
                        Text {
                            text: root.nowPlaying ? ("PID " + (root.nowPlaying.pids || []).join(", ")) : ""
                            color: "#76819A"
                            font.family: "Noto Sans Mono"
                            font.pixelSize: 10
                        }
                    }
                }

                PillButton {
                    Layout.preferredHeight: 36
                    text: "Live monitor"
                    iconSource: "../../assets/icons/activity.svg"
                    variant: "secondary"
                    onClicked: root.navigate("monitor")
                }
            }
        }

        // Flickable grid
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            Flickable {
                id: flick
                anchors.fill: parent
                clip: true
                contentWidth: width
                contentHeight: grid.height + 16
                boundsBehavior: Flickable.StopAtBounds
                flickableDirection: Flickable.VerticalFlick

                ScrollBar.vertical: ScrollBar {
                    id: vbar
                    policy: ScrollBar.AsNeeded
                    contentItem: Rectangle {
                        implicitWidth: 6
                        radius: 3
                        color: vbar.pressed ? "#99FFFFFF" : "#44FFFFFF"
                    }
                }

                GridLayout {
                    id: grid
                    width: flick.width - 10
                    columns: Math.max(2, Math.floor((width + 18) / 250))
                    columnSpacing: 18
                    rowSpacing: 18

                    Repeater {
                        model: root.filtered
                        delegate: GameCard {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 220
                            Layout.preferredHeight: 404
                            Layout.minimumHeight: 404
                            Layout.maximumHeight: 404
                            game: modelData
                            presetId: modelData.preset || ""
                            presetName: modelData.preset_name || ""
                            running: modelData.running === true
                            onOptimizeClicked: root.optimizeRequested(modelData.id)
                            onLaunchClicked: if (root.backend) root.backend.launchGame(modelData.id)
                        }
                    }
                }
            }

            // Empty state
            Item {
                anchors.fill: parent
                visible: root.filtered.length === 0
                GlassCard {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 40, 520)
                    height: 250
                    radius: 24
                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 10
                        Rectangle {
                            Layout.alignment: Qt.AlignHCenter
                            width: 58; height: 58; radius: 18
                            color: "#1F8B5CF6"
                            border.width: 1; border.color: "#448B5CF6"
                            Image { anchors.centerIn: parent; source: "../../assets/icons/gamepad.svg"; sourceSize: Qt.size(56, 56); width: 27; height: 27; opacity: 0.9 }
                        }
                        Text {
                            Layout.alignment: Qt.AlignHCenter
                            text: (backend && backend.games && backend.games.length > 0) ? "No games match your filters" : "No games detected yet"
                            color: "#EDF1FF"
                            font.family: "Noto Sans"
                            font.pixelSize: 17
                            font.weight: Font.Bold
                        }
                        Text {
                            Layout.alignment: Qt.AlignHCenter
                            Layout.maximumWidth: 400
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.WordWrap
                            text: (backend && backend.games && backend.games.length > 0)
                                  ? "Try a different search term or launcher filter."
                                  : "Optimax looks in Steam, Lutris, Heroic, Bottles and game entries under ~/.local/share/applications."
                            color: "#8E98B0"
                            font.family: "Noto Sans"
                            font.pixelSize: 12
                            lineHeight: 1.2
                        }
                        PillButton {
                            Layout.alignment: Qt.AlignHCenter
                            visible: root.searchText !== "" || root.activeLauncher !== "all"
                            text: "Clear filters"
                            variant: "secondary"
                            onClicked: { searchInput.text = ""; root.activeLauncher = "all"; root.updateFilter() }
                        }
                    }
                }
            }
        }

        // Detection diagnostics (only when something actually failed)
        Rectangle {
            visible: root.errors.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? 34 : 0
            radius: 10
            color: "#1AFBBF24"
            border.width: 1
            border.color: "#40FBBF24"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: 8
                Image { source: "../../assets/icons/alert.svg"; sourceSize: Qt.size(28, 28); width: 14; height: 14 }
                Text {
                    Layout.fillWidth: true
                    text: root.errors.length + " detection warning" + (root.errors.length === 1 ? "" : "s") + ": " + root.errors[0]
                    color: "#FDE68A"
                    font.family: "Noto Sans"
                    font.pixelSize: 11
                    elide: Text.ElideRight
                }
            }
        }
    }
}
