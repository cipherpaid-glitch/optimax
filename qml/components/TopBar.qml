import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property string title: "Library"
    property string subtitle: ""
    property string gpuChip: ""
    property string displayChip: ""
    property string sessionChip: ""
    property int runningCount: 0

    implicitHeight: 76

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 26
        anchors.rightMargin: 26
        spacing: 12

        ColumnLayout {
            spacing: 3
            Layout.fillWidth: true
            Text {
                text: root.title
                color: "#F5F7FF"
                font.family: "Noto Sans"
                font.pixelSize: 25
                font.weight: Font.Bold
            }
            Text {
                text: root.subtitle
                color: "#8E98B0"
                font.family: "Noto Sans"
                font.pixelSize: 12
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }

        // Running indicator
        Rectangle {
            visible: root.runningCount > 0
            implicitWidth: runRow.implicitWidth + 22
            implicitHeight: 30
            radius: 15
            color: "#1734D399"
            border.width: 1
            border.color: "#5534D399"
            Row {
                id: runRow
                anchors.centerIn: parent
                spacing: 7
                Rectangle {
                    width: 7; height: 7; radius: 4; color: "#34D399"; anchors.verticalCenter: parent.verticalCenter
                    SequentialAnimation on opacity {
                        loops: Animation.Infinite
                        NumberAnimation { from: 1.0; to: 0.3; duration: 900; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 0.3; to: 1.0; duration: 900; easing.type: Easing.InOutSine }
                    }
                }
                Text {
                    text: root.runningCount === 1 ? "1 game running" : root.runningCount + " games running"
                    color: "#A7F3D0"
                    font.family: "Noto Sans"
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                }
            }
        }

        // Info chips
        Repeater {
            model: [root.gpuChip, root.displayChip, root.sessionChip]
            delegate: Rectangle {
                visible: modelData !== ""
                implicitWidth: chipText.implicitWidth + 22
                implicitHeight: 30
                radius: 15
                color: "#0FFFFFFF"
                border.width: 1
                border.color: "#1CFFFFFF"
                Text {
                    id: chipText
                    anchors.centerIn: parent
                    text: modelData
                    color: "#AEB7CC"
                    font.family: "Noto Sans"
                    font.pixelSize: 11
                    font.weight: Font.Medium
                }
            }
        }
    }

    Rectangle {
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.leftMargin: 26
        anchors.right: parent.right
        anchors.rightMargin: 26
        height: 1
        color: "#12FFFFFF"
    }
}
