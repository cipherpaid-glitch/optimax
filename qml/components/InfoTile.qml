import QtQuick
import QtQuick.Layouts

Rectangle {
    id: root
    property string label: ""
    property string iconSource: ""
    property string headline: ""
    property string subline: ""
    property var chips: []
    property color accent: "#8B5CF6"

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
        anchors.leftMargin: 16
        anchors.rightMargin: 14
        anchors.topMargin: 14
        anchors.bottomMargin: 12
        spacing: 5

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                radius: 9
                color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.16)
                border.width: 1
                border.color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.36)
                Image {
                    anchors.centerIn: parent
                    source: root.iconSource
                    sourceSize: Qt.size(28, 28)
                    width: 15; height: 15
                }
            }
            Text {
                text: root.label.toUpperCase()
                color: "#8B96AF"
                font.family: "Noto Sans"
                font.pixelSize: 9
                font.weight: Font.DemiBold
                font.letterSpacing: 1.2
            }
            Item { Layout.fillWidth: true }
        }

        Text {
            Layout.fillWidth: true
            text: root.headline
            color: "#F5F7FF"
            font.family: "Noto Sans"
            font.pixelSize: 14
            font.weight: Font.Bold
            elide: Text.ElideRight
            maximumLineCount: 2
            wrapMode: Text.WordWrap
            lineHeight: 1.02
        }
        Text {
            Layout.fillWidth: true
            text: root.subline
            color: "#8E98B0"
            font.family: "Noto Sans"
            font.pixelSize: 10
            elide: Text.ElideRight
            maximumLineCount: 1
        }
        Item { Layout.fillHeight: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: 5
            Repeater {
                model: root.chips
                delegate: Rectangle {
                    required property var modelData
                    readonly property color tone: {
                        if (modelData.tone === "ok") return "#34D399"
                        if (modelData.tone === "warn") return "#FBBF24"
                        if (modelData.tone === "bad") return "#FB7185"
                        if (modelData.tone === "cyan") return "#22D3EE"
                        if (modelData.tone === "violet") return "#A78BFA"
                        return "#9AA3BA"
                    }
                    height: 20
                    radius: 10
                    width: Math.min(chipText.implicitWidth + 16, 150)
                    color: Qt.rgba(tone.r, tone.g, tone.b, 0.14)
                    border.width: 1
                    border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.36)
                    Text {
                        id: chipText
                        anchors.centerIn: parent
                        width: Math.min(implicitWidth, 134)
                        text: modelData.text || ""
                        color: Qt.lighter(parent.tone, 1.25)
                        font.family: "Noto Sans"
                        font.pixelSize: 9
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
}
