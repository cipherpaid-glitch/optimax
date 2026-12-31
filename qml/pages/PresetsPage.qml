import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: root
    property var backend: null
    property string selectedGameId: ""
    property string selectedPreset: "balanced"
    signal previewRequested(string gameId, string presetId)
    signal revertRequested(string gameId)

    readonly property var games: (backend && backend.games) ? backend.games : []
    readonly property var presetDefs: (backend && backend.presetDefs) ? backend.presetDefs() : []
    readonly property var selectedGame: {
        for (var i = 0; i < games.length; ++i) if (games[i].id === selectedGameId) return games[i]
        return null
    }
    readonly property var currentDef: {
        for (var i = 0; i < presetDefs.length; ++i) if (presetDefs[i].id === selectedPreset) return presetDefs[i]
        return null
    }

    function selectGame(id) {
        selectedGameId = id
        var g = null
        for (var i = 0; i < games.length; ++i) if (games[i].id === id) g = games[i]
        selectedPreset = (g && g.preset) ? g.preset : "balanced"
    }
    function ensureSelection() {
        if (games.length === 0) { selectedGameId = ""; return }
        var still = false
        for (var i = 0; i < games.length; ++i) if (games[i].id === selectedGameId) still = true
        if (!still) {
            var pick = games[0].id
            for (var j = 0; j < games.length; ++j) {
                if (games[j].installed) { pick = games[j].id; break }
            }
            selectGame(pick)
        }
    }
    function launcherColor(launcher) {
        if (launcher === "heroic") return "#A78BFA"
        if (launcher === "steam") return "#22D3EE"
        if (launcher === "lutris") return "#C4B5FD"
        return "#93C5FD"
    }
    function applyCurrent() {
        if (!selectedGame) return
        if (!selectedGame.installed) {
            if (backend) backend.pushToast("Install " + selectedGame.name + " before applying a preset.", "warning")
            return
        }
        root.previewRequested(selectedGame.id, root.selectedPreset)
    }

    Connections {
        target: root.backend
        function onGamesChanged() { root.ensureSelection() }
        function onPresetsChanged() { root.ensureSelection() }
    }
    Component.onCompleted: ensureSelection()

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 26
        anchors.rightMargin: 22
        anchors.topMargin: 6
        anchors.bottomMargin: 12
        spacing: 14

        // ---- Game list ----
        Rectangle {
            Layout.preferredWidth: 286
            Layout.fillHeight: true
            radius: 18
            color: "transparent"
            border.width: 1
            border.color: "#22FFFFFF"
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#EB1A2032" }
                GradientStop { position: 1.0; color: "#D90E131F" }
            }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 7
                    Image { source: "../../assets/icons/library.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.8 }
                    Text { text: "GAMES"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.3 }
                    Item { Layout.fillWidth: true }
                    Rectangle {
                        height: 19; radius: 9.5; width: gCount.implicitWidth + 14
                        color: "#1F8B5CF6"; border.width: 1; border.color: "#448B5CF6"
                        Text { id: gCount; anchors.centerIn: parent; text: root.games.length + ""; color: "#DDD6FE"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.Bold }
                    }
                }

                Flickable {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    contentWidth: width
                    contentHeight: gameCol.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                    Column {
                        id: gameCol
                        width: parent.width - 6
                        spacing: 6
                        Repeater {
                            model: root.games
                            delegate: Rectangle {
                                id: gameRow
                                required property var modelData
                                readonly property bool selected: modelData.id === root.selectedGameId
                                width: gameCol.width
                                height: 54
                                radius: 12
                                color: selected ? "#2B8B5CF6" : (rowMouse.containsMouse ? "#14FFFFFF" : (modelData.installed ? "#0AFFFFFF" : "transparent"))
                                border.width: 1
                                border.color: selected ? "#668B5CF6" : (rowMouse.containsMouse ? "#22FFFFFF" : (modelData.installed ? "#12FFFFFF" : "transparent"))
                                Behavior on color { ColorAnimation { duration: 120 } }
                                opacity: modelData.installed ? 1.0 : 0.58

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 11
                                    anchors.rightMargin: 10
                                    spacing: 9
                                    Rectangle {
                                        Layout.preferredWidth: 26; Layout.preferredHeight: 26; radius: 8
                                        color: "#14FFFFFF"; border.width: 1; border.color: "#22FFFFFF"
                                        Rectangle { anchors.centerIn: parent; width: 8; height: 8; radius: 4; color: root.launcherColor(gameRow.modelData.launcher) }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        Text {
                                            Layout.fillWidth: true
                                            text: gameRow.modelData.name || ""
                                            color: gameRow.selected ? "#FFFFFF" : "#E6EBFF"
                                            font.family: "Noto Sans"; font.pixelSize: 12; font.weight: gameRow.selected ? Font.Bold : Font.DemiBold
                                            elide: Text.ElideRight
                                        }
                                        RowLayout {
                                            spacing: 5
                                            Text {
                                                text: (gameRow.modelData.launcher_label || "") + (gameRow.modelData.installed ? "" : " · not installed")
                                                color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 10
                                            }
                                            Rectangle {
                                                visible: (gameRow.modelData.preset_name || "") !== ""
                                                height: 17; radius: 8.5; width: pBadge.implicitWidth + 12
                                                color: "#298B5CF6"; border.width: 1; border.color: "#558B5CF6"
                                                Text { id: pBadge; anchors.centerIn: parent; text: (gameRow.modelData.preset_name || "").toUpperCase(); color: "#DDD6FE"; font.family: "Noto Sans"; font.pixelSize: 8; font.weight: Font.DemiBold; font.letterSpacing: 0.6 }
                                            }
                                        }
                                    }
                                }
                                MouseArea {
                                    id: rowMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.selectGame(gameRow.modelData.id)
                                }
                            }
                        }
                        Text {
                            visible: root.games.length === 0
                            width: gameCol.width
                            text: "No games detected. Refresh the Library after installing a game."
                            color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap
                            topPadding: 8
                        }
                    }
                }
            }
        }

        // ---- Preset chooser ----
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 11

            // Selected game header
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        Layout.fillWidth: true
                        text: root.selectedGame ? root.selectedGame.name : "Select a game"
                        color: "#F5F7FF"; font.family: "Noto Sans"; font.pixelSize: 19; font.weight: Font.Bold
                        elide: Text.ElideRight
                    }
                    Text {
                        Layout.fillWidth: true
                        text: root.selectedGame
                              ? ((root.selectedGame.launcher_label || "") + "  ·  " + (root.selectedGame.installed ? "installed" : "not installed")
                                 + ((root.selectedGame.preset_name || "") !== "" ? "  ·  current preset: " + root.selectedGame.preset_name : "  ·  no preset applied"))
                              : "Pick a game from the list to configure its preset."
                        color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 12; elide: Text.ElideRight
                    }
                }
                Rectangle {
                    visible: root.selectedGame && (root.selectedGame.preset_name || "") !== ""
                    height: 24; radius: 12; width: curBadge.implicitWidth + 20
                    color: "#2234D399"; border.width: 1; border.color: "#5534D399"
                    Text { id: curBadge; anchors.centerIn: parent; text: "PRESET ACTIVE"; color: "#A7F3D0"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.9 }
                }
            }

            // Three preset cards
            RowLayout {
                Layout.fillWidth: true
                spacing: 11
                Repeater {
                    model: root.presetDefs
                    delegate: Rectangle {
                        id: pCard
                        required property var modelData
                        readonly property bool selected: root.selectedPreset === modelData.id
                        readonly property bool applied: root.selectedGame && root.selectedGame.preset === modelData.id
                        Layout.fillWidth: true
                        Layout.preferredWidth: 100
                        Layout.preferredHeight: 236
                        radius: 18
                        color: selected ? "#F21B1E38" : (pMouse.containsMouse ? "#F2181E30" : "#EB131826")
                        border.width: selected ? 2 : 1
                        border.color: selected ? "#8B5CF6" : (pMouse.containsMouse ? "#448B5CF6" : "#20FFFFFF")
                        Behavior on color { ColorAnimation { duration: 140 } }
                        Behavior on border.color { ColorAnimation { duration: 140 } }

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 15
                            spacing: 7

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 7
                                Rectangle {
                                    Layout.preferredWidth: 30; Layout.preferredHeight: 30; radius: 10
                                    color: pCard.selected ? "#338B5CF6" : "#18FFFFFF"
                                    border.width: 1; border.color: pCard.selected ? "#668B5CF6" : "#22FFFFFF"
                                    Image {
                                        anchors.centerIn: parent
                                        source: modelData.id === "competitive" ? "../../assets/icons/bolt.svg" : (modelData.id === "balanced" ? "../../assets/icons/sliders.svg" : "../../assets/icons/sparkles.svg")
                                        sourceSize: Qt.size(28, 28); width: 15; height: 15
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    Text { text: pCard.modelData.name; color: "#F5F7FF"; font.family: "Noto Sans"; font.pixelSize: 15; font.weight: Font.Bold }
                                    Text { Layout.fillWidth: true; text: pCard.modelData.tagline; color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 10; elide: Text.ElideRight }
                                }
                                Rectangle {
                                    visible: pCard.selected
                                    Layout.preferredWidth: 20; Layout.preferredHeight: 20; radius: 10
                                    color: "#8B5CF6"
                                    Image { anchors.centerIn: parent; source: "../../assets/icons/check.svg"; sourceSize: Qt.size(18, 18); width: 11; height: 11 }
                                }
                            }

                            Rectangle { Layout.fillWidth: true; height: 1; color: "#18FFFFFF" }

                            Text {
                                Layout.fillWidth: true
                                text: pCard.modelData.description
                                color: "#A9B4CD"; font.family: "Noto Sans"; font.pixelSize: 11
                                wrapMode: Text.WordWrap; lineHeight: 1.14
                                maximumLineCount: 4; elide: Text.ElideRight
                            }

                            Item { Layout.fillHeight: true }

                            Rectangle {
                                visible: pCard.applied
                                Layout.fillWidth: true
                                height: 26; radius: 9
                                color: "#1F34D399"; border.width: 1; border.color: "#4434D399"
                                Text { anchors.centerIn: parent; text: "CURRENTLY APPLIED"; color: "#A7F3D0"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.9 }
                            }
                            RowLayout {
                                visible: !pCard.applied
                                spacing: 5
                                Repeater {
                                    model: pCard.modelData.tweaks
                                    delegate: Rectangle {
                                        required property string modelData
                                        height: 22; radius: 11
                                        width: twTxt.implicitWidth + 14
                                        color: "#12FFFFFF"; border.width: 1; border.color: "#1FFFFFFF"
                                        Text {
                                            id: twTxt; anchors.centerIn: parent
                                            text: modelData === "cpu_governor" ? "governor" : (modelData === "kde_effects" ? "no fx" : "no lock")
                                            color: "#9FAAD0"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.Medium
                                        }
                                    }
                                }
                            }
                        }
                        MouseArea {
                            id: pMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.selectedPreset = pCard.modelData.id
                        }
                    }
                }
            }

            // Details + extra options
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: detailCol.implicitHeight + 24
                radius: 16
                color: "#EB131826"; border.width: 1; border.color: "#20FFFFFF"
                ColumnLayout {
                    id: detailCol
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.margins: 14
                    spacing: 7
                    Text {
                        Layout.fillWidth: true
                        text: root.currentDef
                              ? ("WHAT " + root.currentDef.name.toUpperCase() + " DOES")
                              : "PRESET DETAILS"
                        color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.2
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 14
                        Repeater {
                            model: root.currentDef ? root.currentDef.bullets : []
                            delegate: RowLayout {
                                required property string modelData
                                spacing: 6
                                Rectangle { width: 5; height: 5; radius: 2.5; color: "#22D3EE"; Layout.alignment: Qt.AlignTop; Layout.topMargin: 4 }
                                Text { text: modelData; color: "#B6C0D8"; font.family: "Noto Sans"; font.pixelSize: 11 }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 9
                        Text { text: "Extra gamescope options"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 11; font.weight: Font.Medium }
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
                            radius: 10
                            color: extraInput.activeFocus ? "#182036" : "#0D1322"
                            border.width: 1; border.color: extraInput.activeFocus ? "#808B5CF6" : "#1FFFFFFF"
                            TextInput {
                                id: extraInput
                                anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                                anchors.leftMargin: 11; anchors.rightMargin: 11
                                color: "#EDF1FF"; selectionColor: "#558B5CF6"; selectedTextColor: "#FFFFFF"
                                font.family: "Noto Sans Mono"; font.pixelSize: 11
                                clip: true
                                text: (root.backend && root.selectedGameId !== "") ? root.backend.gameExtraOptions(root.selectedGameId) : ""
                                onEditingFinished: if (root.backend && root.selectedGameId !== "") root.backend.setGameExtraOptions(root.selectedGameId, text)
                                Connections {
                                    target: root.backend
                                    function onPresetsChanged() {
                                        if (extraInput.activeFocus) return
                                        extraInput.text = (root.backend && root.selectedGameId !== "") ? root.backend.gameExtraOptions(root.selectedGameId) : ""
                                    }
                                }
                            }
                            Text {
                                anchors.left: parent.left; anchors.leftMargin: 11; anchors.verticalCenter: parent.verticalCenter
                                visible: extraInput.text === ""
                                text: "e.g. -F fsr --fsr-sharpness 5"
                                color: "#5F6A82"; font.family: "Noto Sans Mono"; font.pixelSize: 11
                            }
                        }
                    }
                }
            }

            Item { Layout.fillHeight: true }

            // Footer actions
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Image { source: "../../assets/icons/shield.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.6 }
                Text {
                    Layout.fillWidth: true
                    text: root.selectedGame && root.selectedGame.installed
                          ? "You will see the exact before/after change (and every tweak) before anything is written."
                          : (root.selectedGame ? "This game is not installed yet — presets can be applied once it is installed." : "Select a game to continue.")
                    color: "#7E8AA3"; font.family: "Noto Sans"; font.pixelSize: 11
                    wrapMode: Text.WordWrap
                }
                PillButton {
                    text: "Revert to original…"
                    iconSource: "../../assets/icons/refresh.svg"
                    variant: "secondary"
                    Layout.preferredHeight: 38
                    enabled: root.selectedGame !== null && (root.selectedGame.preset_name || "") !== ""
                    onClicked: if (root.selectedGame) root.revertRequested(root.selectedGame.id)
                }
                PillButton {
                    text: root.currentDef ? ("Preview " + root.currentDef.name) : "Preview preset"
                    iconSource: "../../assets/icons/bolt.svg"
                    Layout.preferredHeight: 38
                    Layout.minimumWidth: 168
                    enabled: root.selectedGame !== null && root.selectedGame.installed === true
                    onClicked: root.applyCurrent()
                }
            }
        }
    }
}
