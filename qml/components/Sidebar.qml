import QtQuick
import QtQuick.Layouts

Rectangle {
    id: root
    property string currentPage: "library"
    property int gamesCount: 0
    property bool gameRunning: false
    property string sessionLabel: "KDE Plasma"
    property string versionLabel: "v0.1.0"
    signal navigate(string page)

    width: 218
    color: "transparent"
    gradient: Gradient {
        GradientStop { position: 0.0; color: "#F20C1019" }
        GradientStop { position: 1.0; color: "#E6080B13" }
    }

    Rectangle {
        anchors.right: parent.right
        width: 1
        height: parent.height
        color: "#14FFFFFF"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 14
        anchors.topMargin: 20
        anchors.bottomMargin: 16
        spacing: 0

        // Brand
        RowLayout {
            Layout.leftMargin: 4
            spacing: 11
            Image {
                source: "../../assets/icon.svg"
                sourceSize: Qt.size(96, 96)
                Layout.preferredWidth: 42
                Layout.preferredHeight: 42
            }
            ColumnLayout {
                spacing: 0
                Text {
                    text: "Optimax"
                    color: "#F5F7FF"
                    font.family: "Noto Sans"
                    font.pixelSize: 16
                    font.weight: Font.Bold
                }
                Text {
                    text: "PERFORMANCE STUDIO"
                    color: "#22D3EE"
                    font.family: "Noto Sans"
                    font.pixelSize: 8
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.4
                    opacity: 0.85
                }
            }
        }

        Item { Layout.preferredHeight: 26 }

        Text {
            text: "WORKSPACE"
            color: "#65708A"
            font.family: "Noto Sans"
            font.pixelSize: 9
            font.weight: Font.DemiBold
            font.letterSpacing: 1.6
            Layout.leftMargin: 14
            Layout.bottomMargin: 8
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 5

            NavButton {
                Layout.fillWidth: true
                label: "Library"
                iconSource: "../../assets/icons/library.svg"
                active: root.currentPage === "library"
                badge: root.gamesCount
                onClicked: root.navigate("library")
            }
            NavButton {
                Layout.fillWidth: true
                label: "System"
                iconSource: "../../assets/icons/cpu.svg"
                active: root.currentPage === "system"
                onClicked: root.navigate("system")
            }
            NavButton {
                Layout.fillWidth: true
                label: "Proton"
                iconSource: "../../assets/icons/layers.svg"
                active: root.currentPage === "proton"
                onClicked: root.navigate("proton")
            }
            NavButton {
                Layout.fillWidth: true
                label: "Live Monitor"
                iconSource: "../../assets/icons/activity.svg"
                active: root.currentPage === "monitor"
                pulsing: root.gameRunning
                onClicked: root.navigate("monitor")
            }
            NavButton {
                Layout.fillWidth: true
                label: "Presets"
                iconSource: "../../assets/icons/sparkles.svg"
                active: root.currentPage === "presets"
                onClicked: root.navigate("presets")
            }
        }

        Item { Layout.fillHeight: true }

        // Session card
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 76
            radius: 15
            color: "#0FFFFFFF"
            border.width: 1
            border.color: "#18FFFFFF"

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 13
                anchors.rightMargin: 13
                anchors.topMargin: 11
                anchors.bottomMargin: 10
                spacing: 3
                RowLayout {
                    spacing: 7
                    Rectangle {
                        width: 7; height: 7; radius: 4; color: "#34D399"
                        SequentialAnimation on opacity {
                            loops: Animation.Infinite
                            NumberAnimation { from: 1.0; to: 0.35; duration: 1400; easing.type: Easing.InOutSine }
                            NumberAnimation { from: 0.35; to: 1.0; duration: 1400; easing.type: Easing.InOutSine }
                        }
                    }
                    Text {
                        text: "SESSION ACTIVE"
                        color: "#A7F3D0"
                        font.family: "Noto Sans"
                        font.pixelSize: 9
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.1
                    }
                }
                Text {
                    text: root.sessionLabel
                    color: "#DDE3F5"
                    font.family: "Noto Sans"
                    font.pixelSize: 12
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
                Text {
                    text: root.versionLabel
                    color: "#69738C"
                    font.family: "Noto Sans"
                    font.pixelSize: 10
                }
            }
        }
    }
}
