import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    anchors.fill: parent
    visible: open
    z: 900

    property bool open: false
    property var spec: ({})
    property var steps: (spec && spec.steps) ? spec.steps : []
    property string warningText: (spec && spec.warning) ? spec.warning : ""
    readonly property bool isBlocked: !!(spec && spec.blocked)
    readonly property string blockedText: {
        if (!spec || !spec.blocked) return ""
        if (typeof spec.blocked === "string") return spec.blocked
        return "This action is not available right now."
    }
    property string commandText: (spec && spec.commandText) ? spec.commandText : ""
    signal confirmed()
    signal cancelled()

    function show(s) {
        spec = s || ({})
        open = true
        dlgContent.contentY = 0
    }
    function close() { open = false }

    Shortcut {
        sequence: "Escape"
        enabled: root.open
        onActivated: { root.close(); root.cancelled() }
    }

    Rectangle {
        anchors.fill: parent
        color: "#B8060810"
        MouseArea { anchors.fill: parent; hoverEnabled: true }
    }

    GlassCard {
        id: card
        anchors.centerIn: parent
        width: Math.min(parent.width - 60, 760)
        height: Math.min(parent.height - 44, 640)
        radius: 22

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 24
            anchors.rightMargin: 24
            anchors.topMargin: 20
            anchors.bottomMargin: 18
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Rectangle {
                    Layout.preferredWidth: 38
                    Layout.preferredHeight: 38
                    radius: 12
                    color: "#268B5CF6"
                    border.width: 1
                    border.color: "#4D8B5CF6"
                    Image {
                        anchors.centerIn: parent
                        source: "../../assets/icons/shield.svg"
                        sourceSize: Qt.size(36, 36)
                        width: 18; height: 18
                        opacity: 0.95
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        Layout.fillWidth: true
                        text: (root.spec && root.spec.title) ? root.spec.title : "Confirm change"
                        color: "#F5F7FF"
                        font.family: "Noto Sans"
                        font.pixelSize: 18
                        font.weight: Font.Bold
                        elide: Text.ElideRight
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: (root.spec && root.spec.subtitle) ? root.spec.subtitle : ""
                        color: "#93A0BC"
                        font.family: "Noto Sans"
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                    }
                }
                Rectangle {
                    Layout.preferredWidth: 30
                    Layout.preferredHeight: 30
                    radius: 10
                    color: closeMouse.containsMouse ? "#22FFFFFF" : "transparent"
                    Image { anchors.centerIn: parent; source: "../../assets/icons/close.svg"; sourceSize: Qt.size(24, 24); width: 12; height: 12; opacity: 0.8 }
                    MouseArea { id: closeMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { root.close(); root.cancelled() } }
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1AFFFFFF" }

            Flickable {
                id: dlgContent
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: contentCol.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                ColumnLayout {
                    id: contentCol
                    width: dlgContent.width - 8
                    spacing: 10

                    Repeater {
                        model: root.steps
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: stepText.implicitHeight + 18
                            radius: 12
                            color: "#12FFFFFF"
                            border.width: 1
                            border.color: "#14FFFFFF"
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 13
                                anchors.rightMargin: 13
                                anchors.topMargin: 8
                                anchors.bottomMargin: 8
                                spacing: 2
                                Text {
                                    text: modelData.label || ""
                                    color: "#A78BFA"
                                    font.family: "Noto Sans"
                                    font.pixelSize: 10
                                    font.weight: Font.DemiBold
                                    font.letterSpacing: 0.8
                                }
                                Text {
                                    id: stepText
                                    Layout.fillWidth: true
                                    text: modelData.detail || ""
                                    color: "#E6EBFF"
                                    font.family: "Noto Sans"
                                    font.pixelSize: 12
                                    wrapMode: Text.WrapAnywhere
                                    lineHeight: 1.15
                                }
                            }
                        }
                    }

                    Rectangle {
                        visible: root.commandText !== ""
                        Layout.fillWidth: true
                        implicitHeight: cmdCol.implicitHeight + 20
                        radius: 12
                        color: "#CC070A12"
                        border.width: 1
                        border.color: "#22FFFFFF"
                        ColumnLayout {
                            id: cmdCol
                            anchors.fill: parent
                            anchors.margins: 11
                            spacing: 5
                            Text {
                                text: "COMMAND"
                                color: "#6E7891"
                                font.family: "Noto Sans"
                                font.pixelSize: 9
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.1
                            }
                            TextEdit {
                                Layout.fillWidth: true
                                text: root.commandText
                                readOnly: true
                                selectByMouse: true
                                color: "#C7D2FE"
                                selectionColor: "#558B5CF6"
                                font.family: "Noto Sans Mono"
                                font.pixelSize: 10
                                wrapMode: TextEdit.WrapAnywhere
                            }
                        }
                    }

                    Rectangle {
                        visible: root.warningText !== ""
                        Layout.fillWidth: true
                        implicitHeight: warnText.implicitHeight + 20
                        radius: 12
                        color: "#1FFBBF24"
                        border.width: 1
                        border.color: "#55FBBF24"
                        RowLayout {
                            anchors.fill: parent
                            anchors.margins: 10
                            spacing: 8
                            Image { source: "../../assets/icons/alert.svg"; sourceSize: Qt.size(28, 28); width: 15; height: 15; Layout.alignment: Qt.AlignTop }
                            Text {
                                id: warnText
                                Layout.fillWidth: true
                                text: root.warningText
                                color: "#FDE68A"
                                font.family: "Noto Sans"
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                            }
                        }
                    }

                    Rectangle {
                        visible: root.blockedText !== ""
                        Layout.fillWidth: true
                        implicitHeight: blockedText_el.implicitHeight + 20
                        radius: 12
                        color: "#26FB7185"
                        border.width: 1
                        border.color: "#66FB7185"
                        Text {
                            id: blockedText_el
                            anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: 12; anchors.rightMargin: 12
                            text: root.blockedText
                            color: "#FECDD3"
                            font.family: "Noto Sans"
                            font.pixelSize: 12
                            wrapMode: Text.WordWrap
                        }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1AFFFFFF" }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text {
                    Layout.fillWidth: true
                    text: "Nothing is changed until you confirm."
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
                    text: (root.spec && root.spec.confirmLabel) ? root.spec.confirmLabel : "Confirm"
                    variant: (root.spec && root.spec.confirmVariant) ? root.spec.confirmVariant : "primary"
                    Layout.preferredHeight: 38
                    Layout.preferredWidth: Math.max(140, implicitWidth)
                    enabled: !root.isBlocked
                    onClicked: { root.close(); root.confirmed() }
                }
            }
        }
    }
}
