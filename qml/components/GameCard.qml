import QtQuick
import QtQuick.Layouts

Rectangle {
    id: root
    property var game: ({})
    property string presetId: ""
    property string presetName: ""
    property bool running: false
    signal optimizeClicked()
    signal launchClicked()

    readonly property bool installed: game.installed !== false
    readonly property bool canLaunch: installed && game.launchable !== false
    readonly property string launcherLabel: (game.launcher_label || "Game")

    radius: 22
    color: "transparent"
    border.width: 1
    border.color: hover.hovered ? "#808B5CF6" : "#24FFFFFF"
    gradient: Gradient {
        GradientStop { position: 0.0; color: hover.hovered ? "#F21A2033" : "#EB141928" }
        GradientStop { position: 1.0; color: hover.hovered ? "#F2111624" : "#E60D111B" }
    }
    scale: hover.hovered ? 1.018 : 1.0
    z: hover.hovered ? 5 : 1
    transformOrigin: Item.Center
    Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    Behavior on border.color { ColorAnimation { duration: 160 } }

    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }

    // Cover area
    CoverArt {
        id: art
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: 7
        anchors.leftMargin: 7
        anchors.rightMargin: 7
        height: 232
        radius: 16
        game: root.game
    }

    // Top-left launcher badge
    Rectangle {
        anchors.top: art.top
        anchors.left: art.left
        anchors.topMargin: 11
        anchors.leftMargin: 11
        height: 25
        width: launcherRow.implicitWidth + 18
        radius: 12.5
        color: "#CC090C15"
        border.width: 1
        border.color: "#2EFFFFFF"

        Row {
            id: launcherRow
            anchors.centerIn: parent
            spacing: 6
            Rectangle {
                width: 6; height: 6; radius: 3
                anchors.verticalCenter: parent.verticalCenter
                color: root.game.launcher === "heroic" ? "#A78BFA" : "#22D3EE"
            }
            Text {
                text: root.launcherLabel.toUpperCase()
                color: "#EDF1FF"
                font.family: "Noto Sans"
                font.pixelSize: 8
                font.weight: Font.DemiBold
                font.letterSpacing: 1.0
            }
        }
    }

    // Top-right status badge
    Rectangle {
        visible: root.running || !root.installed || root.presetName !== ""
        anchors.top: art.top
        anchors.right: art.right
        anchors.topMargin: 11
        anchors.rightMargin: 11
        height: 25
        width: statusText.implicitWidth + 18
        radius: 12.5
        color: root.running ? "#CC0F3A2D" : (!root.installed ? "#CC1B2030" : "#CC2A1F56")
        border.width: 1
        border.color: root.running ? "#6634D399" : (!root.installed ? "#33FFFFFF" : "#668B5CF6")
        Text {
            id: statusText
            anchors.centerIn: parent
            text: root.running ? "● RUNNING" : (!root.installed ? "NOT INSTALLED" : (root.presetName ? root.presetName.toUpperCase() : ""))
            visible: root.running || !root.installed || root.presetName !== ""
            color: root.running ? "#A7F3D0" : (root.installed ? "#DDD6FE" : "#C3CADB")
            font.family: "Noto Sans"
            font.pixelSize: 8
            font.weight: Font.DemiBold
            font.letterSpacing: 0.9
        }
    }

    // Bottom metadata / actions
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 158
        color: "transparent"

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            anchors.topMargin: 10
            anchors.bottomMargin: 13
            spacing: 0

            Text {
                text: root.game.name || "Unknown game"
                color: "#F5F7FF"
                font.family: "Noto Sans"
                font.pixelSize: 16
                font.weight: Font.Bold
                lineHeight: 0.95
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                Layout.fillWidth: true
                Layout.preferredHeight: 40
                verticalAlignment: Text.AlignVCenter
            }

            Item { Layout.preferredHeight: 3 }

            Text {
                text: {
                    if (!root.installed) return "In library · not installed"
                    var parts = []
                    if (root.game.last_played_text) parts.push(root.game.last_played_text)
                    if (root.game.install_size_text && root.game.install_size_text !== "0 B") parts.push(root.game.install_size_text)
                    return parts.join("  ·  ")
                }
                color: "#7F8AA3"
                font.family: "Noto Sans"
                font.pixelSize: 10
                elide: Text.ElideRight
                Layout.fillWidth: true
                Layout.preferredHeight: 16
            }

            Item { Layout.fillHeight: true }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                PillButton {
                    Layout.preferredWidth: 108
                    Layout.preferredHeight: 37
                    text: "Optimize"
                    iconSource: "../../assets/icons/bolt.svg"
                    variant: "primary"
                    font.pixelSize: 12
                    enabled: root.installed
                    onClicked: root.optimizeClicked()
                }

                PillButton {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 37
                    text: root.running ? "Running" : (!root.installed ? "Not installed" : "Launch")
                    iconSource: root.running ? "../../assets/icons/check.svg" : "../../assets/icons/play.svg"
                    variant: root.running ? "success" : "secondary"
                    font.pixelSize: 12
                    enabled: root.canLaunch && !root.running
                    onClicked: root.launchClicked()
                }
            }
        }
    }
}
