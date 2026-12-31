import QtQuick
import QtQuick.Layouts

Item {
    id: root
    width: 430
    height: 300
    z: 1000

    function show(message, kind) {
        if (!message) return
        toastModel.append({ "message": message, "kind": kind || "info" })
        if (toastModel.count > 5) toastModel.remove(0)
    }

    ListModel { id: toastModel }

    Column {
        anchors.top: parent.top
        anchors.right: parent.right
        spacing: 9
        width: parent.width

        Repeater {
            model: toastModel
            delegate: Rectangle {
                id: toast
                required property int index
                required property string message
                required property string kind

                width: toastRow.implicitWidth + 34
                height: Math.max(46, toastText.implicitHeight + 24)
                anchors.right: parent.right
                radius: 14
                color: "#F2141928"
                border.width: 1
                border.color: kind === "error" ? "#77FB7185" : (kind === "warning" ? "#77FBBF24" : (kind === "success" ? "#7734D399" : "#558B5CF6"))
                opacity: 0.0
                Component.onCompleted: opacity = 1.0
                Behavior on opacity { NumberAnimation { duration: 220 } }

                RowLayout {
                    id: toastRow
                    anchors.fill: parent
                    anchors.leftMargin: 13
                    anchors.rightMargin: 13
                    spacing: 9

                    Rectangle {
                        Layout.preferredWidth: 26
                        Layout.preferredHeight: 26
                        radius: 13
                        color: toast.kind === "error" ? "#33FB7185" : (toast.kind === "warning" ? "#33FBBF24" : (toast.kind === "success" ? "#3334D399" : "#338B5CF6"))
                        Image {
                            anchors.centerIn: parent
                            source: toast.kind === "success" ? "../../assets/icons/check.svg" : (toast.kind === "info" ? "../../assets/icons/info.svg" : "../../assets/icons/alert.svg")
                            sourceSize: Qt.size(28, 28)
                            width: 14; height: 14
                            opacity: 0.95
                        }
                    }
                    Text {
                        id: toastText
                        Layout.fillWidth: true
                        text: toast.message
                        color: "#EEF2FF"
                        font.family: "Noto Sans"
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                    }
                }

                Timer {
                    interval: toast.kind === "error" ? 6500 : 4200
                    running: true
                    onTriggered: {
                        if (toast.index >= 0 && toast.index < toastModel.count) toastModel.remove(toast.index)
                    }
                }
            }
        }
    }
}
