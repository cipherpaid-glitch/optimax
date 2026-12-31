import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    anchors.fill: parent
    visible: open
    z: 900

    property bool open: false
    property bool allowPresetSwitch: true
    property var pv: ({})
    property string selectedPreset: ""
    signal confirmed()
    signal cancelled()
    signal presetChanged(string presetId)

    readonly property bool supported: pv && pv.supported === true
    readonly property bool isRevert: pv && pv.preset_id === "original"
    readonly property bool changed: pv && pv.changed === true
    readonly property var tweaks: (pv && pv.tweaks) ? pv.tweaks : []
    readonly property var skipped: (pv && pv.skipped) ? pv.skipped : []
    readonly property var notes: (pv && pv.notes) ? pv.notes : []
    readonly property var warnings: (pv && pv.warnings) ? pv.warnings : []
    readonly property bool hasTweakWork: {
        if (!pv || isRevert) return false
        for (var i = 0; i < tweaks.length; ++i) {
            if (tweaks[i].apply && tweaks[i].available !== false && !tweaks[i].already) return true
        }
        return false
    }
    readonly property bool canConfirm: {
        if (!pv || pv.ok === false) return false
        if (supported && changed) return true
        if (hasTweakWork) return true
        if (isRevert) return supported && changed
        return false
    }
    readonly property string confirmLabel: {
        if (isRevert) return "Revert to original"
        if (supported && changed) return "Apply changes"
        if (hasTweakWork) return "Apply session tweaks"
        return "Nothing to apply"
    }

    function show(preview) {
        pv = preview || ({})
        selectedPreset = pv.preset_id || ""
        open = true
        scroll.contentY = 0
    }
    function close() { open = false }

    Shortcut {
        sequence: "Escape"
        enabled: root.open
        onActivated: { root.close(); root.cancelled() }
    }

    Rectangle {
        anchors.fill: parent
        color: "#C2060810"
        MouseArea { anchors.fill: parent; hoverEnabled: true }
    }

    GlassCard {
        anchors.centerIn: parent
        width: Math.min(parent.width - 44, 880)
        height: Math.min(parent.height - 32, 700)
        radius: 22

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 22
            anchors.rightMargin: 22
            anchors.topMargin: 18
            anchors.bottomMargin: 16
            spacing: 11

            // Header
            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Rectangle {
                    Layout.preferredWidth: 40
                    Layout.preferredHeight: 40
                    radius: 13
                    color: "#268B5CF6"
                    border.width: 1
                    border.color: "#4D8B5CF6"
                    Image { anchors.centerIn: parent; source: "../../assets/icons/bolt.svg"; sourceSize: Qt.size(36, 36); width: 19; height: 19 }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    RowLayout {
                        spacing: 8
                        Layout.fillWidth: true
                        Text {
                            text: root.isRevert ? "Revert to original" : ("Apply " + (root.pv.preset_name || "preset"))
                            color: "#F5F7FF"
                            font.family: "Noto Sans"
                            font.pixelSize: 18
                            font.weight: Font.Bold
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Rectangle {
                            visible: root.isRevert
                            height: 22; radius: 11
                            width: revLabel.implicitWidth + 18
                            color: "#2AFBBF24"; border.width: 1; border.color: "#55FBBF24"
                            Text { id: revLabel; anchors.centerIn: parent; text: "RESTORE"; color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.0 }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: (root.pv.game_name || "") + "  ·  " + (root.pv.launcher_label || "") + "  ·  " + (root.pv.target_label || "No launcher file")
                        color: "#93A0BC"
                        font.family: "Noto Sans"
                        font.pixelSize: 12
                        elide: Text.ElideRight
                    }
                }
                Rectangle {
                    Layout.preferredWidth: 30; Layout.preferredHeight: 30; radius: 10
                    color: closeMouse.containsMouse ? "#22FFFFFF" : "transparent"
                    Image { anchors.centerIn: parent; source: "../../assets/icons/close.svg"; sourceSize: Qt.size(24, 24); width: 12; height: 12; opacity: 0.8 }
                    MouseArea { id: closeMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { root.close(); root.cancelled() } }
                }
            }

            // Optional preset switcher for quick optimize from a library card
            RowLayout {
                visible: root.allowPresetSwitch && !root.isRevert
                Layout.fillWidth: true
                spacing: 7
                Text { text: "PRESET"; color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.2 }
                Repeater {
                    model: [{ "id": "competitive", "name": "Competitive" }, { "id": "balanced", "name": "Balanced" }, { "id": "cinematic", "name": "Cinematic" }]
                    delegate: Rectangle {
                        required property var modelData
                        height: 30
                        width: chipT.implicitWidth + 24
                        radius: 15
                        color: root.selectedPreset === modelData.id ? "#2B8B5CF6" : (chipM.containsMouse ? "#18FFFFFF" : "#0EFFFFFF")
                        border.width: 1
                        border.color: root.selectedPreset === modelData.id ? "#778B5CF6" : "#1FFFFFFF"
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Text {
                            id: chipT
                            anchors.centerIn: parent
                            text: modelData.name
                            color: root.selectedPreset === modelData.id ? "#EDE9FE" : "#9AA3BA"
                            font.family: "Noto Sans"
                            font.pixelSize: 11
                            font.weight: root.selectedPreset === modelData.id ? Font.DemiBold : Font.Medium
                        }
                        MouseArea {
                            id: chipM
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (root.selectedPreset !== modelData.id) {
                                    root.selectedPreset = modelData.id
                                    root.presetChanged(modelData.id)
                                }
                            }
                        }
                    }
                }
                Item { Layout.fillWidth: true }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1AFFFFFF" }

            // Unsupported reason
            Rectangle {
                visible: root.pv.ok === false || !root.supported
                Layout.fillWidth: true
                implicitHeight: unsupText.implicitHeight + 20
                radius: 12
                color: "#1FFBBF24"; border.width: 1; border.color: "#55FBBF24"
                RowLayout {
                    anchors.fill: parent; anchors.margins: 10; spacing: 8
                    Image { source: "../../assets/icons/info.svg"; sourceSize: Qt.size(28, 28); width: 15; height: 15; Layout.alignment: Qt.AlignTop }
                    Text {
                        id: unsupText
                        Layout.fillWidth: true
                        text: root.pv.ok === false ? (root.pv.reason || "Preview failed.") : (root.pv.reason || "This launcher cannot be edited automatically.")
                        color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap
                    }
                }
            }

            Flickable {
                id: scroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: col.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                ColumnLayout {
                    id: col
                    width: scroll.width - 10
                    spacing: 10

                    // Before / After
                    RowLayout {
                        visible: root.supported && root.pv.ok !== false
                        Layout.fillWidth: true
                        spacing: 10

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 100
                            implicitHeight: beforeCol.implicitHeight + 20
                            radius: 13
                            color: "#14FB7185"
                            border.width: 1
                            border.color: "#33FB7185"
                            ColumnLayout {
                                id: beforeCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 11
                                spacing: 5
                                RowLayout {
                                    spacing: 6
                                    Rectangle { width: 6; height: 6; radius: 3; color: "#FB7185" }
                                    Text { text: "CURRENT"; color: "#FDA4AF"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                                }
                                TextEdit {
                                    Layout.fillWidth: true
                                    text: root.pv.before || "(empty)"
                                    readOnly: true; selectByMouse: true
                                    color: "#FFE4E6"; selectionColor: "#558B5CF6"
                                    font.family: "Noto Sans Mono"; font.pixelSize: 11
                                    wrapMode: TextEdit.WrapAnywhere
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 100
                            implicitHeight: afterCol.implicitHeight + 20
                            radius: 13
                            color: "#1434D399"
                            border.width: 1
                            border.color: "#3334D399"
                            ColumnLayout {
                                id: afterCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 11
                                spacing: 5
                                RowLayout {
                                    spacing: 6
                                    Rectangle { width: 6; height: 6; radius: 3; color: "#34D399" }
                                    Text { text: "AFTER"; color: "#6EE7B7"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                                    Item { Layout.fillWidth: true }
                                    Text { visible: !root.changed; text: "no file change"; color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 10 }
                                }
                                TextEdit {
                                    Layout.fillWidth: true
                                    text: root.pv.after || "(empty)"
                                    readOnly: true; selectByMouse: true
                                    color: "#D1FAE5"; selectionColor: "#558B5CF6"
                                    font.family: "Noto Sans Mono"; font.pixelSize: 11
                                    wrapMode: TextEdit.WrapAnywhere
                                }
                            }
                        }
                    }

                    // Notes
                    Repeater {
                        model: root.notes
                        delegate: RowLayout {
                            required property string modelData
                            Layout.fillWidth: true
                            spacing: 8
                            Rectangle { width: 5; height: 5; radius: 2.5; color: "#67E8F9"; Layout.alignment: Qt.AlignTop; Layout.topMargin: 5 }
                            Text { Layout.fillWidth: true; text: modelData; color: "#B6C0D8"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap; lineHeight: 1.15 }
                        }
                    }

                    // Warnings
                    Repeater {
                        model: root.warnings
                        delegate: Rectangle {
                            required property string modelData
                            Layout.fillWidth: true
                            implicitHeight: wText.implicitHeight + 18
                            radius: 11
                            color: "#1FFBBF24"; border.width: 1; border.color: "#44FBBF24"
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 11; anchors.rightMargin: 11; spacing: 8
                                Image { source: "../../assets/icons/alert.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14 }
                                Text { id: wText; Layout.fillWidth: true; text: modelData; color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap }
                            }
                        }
                    }

                    // Skipped components
                    Rectangle {
                        visible: root.skipped.length > 0
                        Layout.fillWidth: true
                        implicitHeight: skippedCol.implicitHeight + 22
                        radius: 13
                        color: "#14FBBF24"; border.width: 1; border.color: "#33FBBF24"
                        ColumnLayout {
                            id: skippedCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 12
                            spacing: 6
                            RowLayout {
                                spacing: 7
                                Image { source: "../../assets/icons/info.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14 }
                                Text { text: "SKIPPED — NOT INSTALLED, SO OMITTED FROM LAUNCH OPTIONS"; color: "#FCD34D"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 0.9 }
                            }
                            Repeater {
                                model: root.skipped
                                delegate: Text {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    text: "• " + modelData.label + " — " + modelData.purpose
                                    color: "#E8DDB7"; font.family: "Noto Sans"; font.pixelSize: 11; wrapMode: Text.WordWrap; lineHeight: 1.15
                                }
                            }
                            Text {
                                visible: (root.pv.install_hint || "") !== ""
                                Layout.fillWidth: true
                                text: "Install hint (not run by Optimax):\n" + (root.pv.install_hint || "")
                                color: "#C7D2FE"; font.family: "Noto Sans Mono"; font.pixelSize: 10; wrapMode: Text.WrapAnywhere
                            }
                        }
                    }

                    // Tweaks applied with the preset
                    ColumnLayout {
                        visible: root.tweaks.length > 0
                        Layout.fillWidth: true
                        spacing: 8
                        Text {
                            text: "SESSION TWEAKS APPLIED WITH THIS PRESET"
                            color: "#6E7891"
                            font.family: "Noto Sans"
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.2
                        }
                        Repeater {
                            model: root.tweaks
                            delegate: Rectangle {
                                id: tweakBox
                                required property var modelData
                                readonly property bool willRun: modelData.apply && modelData.available !== false && !modelData.already
                                Layout.fillWidth: true
                                implicitHeight: tweakCol.implicitHeight + 20
                                radius: 13
                                color: "#12FFFFFF"; border.width: 1; border.color: "#1CFFFFFF"
                                ColumnLayout {
                                    id: tweakCol
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                    anchors.margins: 11
                                    spacing: 4
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 8
                                        Text {
                                            Layout.fillWidth: true
                                            text: modelData.title || modelData.name
                                            color: "#EDF1FF"; font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.DemiBold
                                        }
                                        Rectangle {
                                            height: 20; radius: 10
                                            width: stateLabel.implicitWidth + 16
                                            color: tweakBox.willRun ? "#2234D399" : (modelData.already ? "#228B5CF6" : "#22FBBF24")
                                            border.width: 1
                                            border.color: tweakBox.willRun ? "#5534D399" : (modelData.already ? "#558B5CF6" : "#55FBBF24")
                                            Text {
                                                id: stateLabel
                                                anchors.centerIn: parent
                                                text: tweakBox.willRun ? "WILL APPLY" : (modelData.already ? "ALREADY ACTIVE" : "UNAVAILABLE")
                                                color: tweakBox.willRun ? "#A7F3D0" : (modelData.already ? "#DDD6FE" : "#FDE68A")
                                                font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.8
                                            }
                                        }
                                    }
                                    Text {
                                        visible: (modelData.warning || "") !== ""
                                        Layout.fillWidth: true
                                        text: modelData.warning || ""
                                        color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 11; wrapMode: Text.WordWrap
                                    }
                                    Repeater {
                                        model: modelData.steps || []
                                        delegate: Text {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            text: "• " + modelData.label + ": " + modelData.detail
                                            color: "#B6C0D8"; font.family: "Noto Sans"; font.pixelSize: 11; wrapMode: Text.WordWrap; lineHeight: 1.15
                                        }
                                    }
                                    TextEdit {
                                        visible: (modelData.command_text || "") !== "" && !modelData.already
                                        Layout.fillWidth: true
                                        text: modelData.command_text || ""
                                        readOnly: true; selectByMouse: true
                                        color: "#9FB0D8"; selectionColor: "#558B5CF6"
                                        font.family: "Noto Sans Mono"; font.pixelSize: 10
                                        wrapMode: TextEdit.WrapAnywhere
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1AFFFFFF" }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Image { source: "../../assets/icons/shield.svg"; sourceSize: Qt.size(24, 24); width: 13; height: 13; opacity: 0.55 }
                Text {
                    Layout.fillWidth: true
                    text: "Reversible · original configs are backed up with a timestamp before writing."
                    color: "#7E8AA3"
                    font.family: "Noto Sans"
                    font.pixelSize: 11
                    elide: Text.ElideRight
                }
                PillButton {
                    text: "Cancel"
                    variant: "secondary"
                    Layout.preferredHeight: 38
                    onClicked: { root.close(); root.cancelled() }
                }
                PillButton {
                    text: root.confirmLabel
                    variant: root.isRevert ? "danger" : "primary"
                    iconSource: root.isRevert ? "../../assets/icons/refresh.svg" : "../../assets/icons/check.svg"
                    Layout.preferredHeight: 38
                    Layout.minimumWidth: 160
                    enabled: root.canConfirm
                    onClicked: { root.confirmed() }
                }
            }
        }
    }
}
