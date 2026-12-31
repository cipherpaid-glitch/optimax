import QtQuick

Item {
    id: root
    property bool checked: false
    property bool enabled: true
    property bool busy: false
    signal toggleRequested()

    implicitWidth: 46
    implicitHeight: 26
    opacity: enabled ? 1.0 : 0.38

    Rectangle {
        anchors.fill: parent
        radius: 13
        color: root.checked ? "#2C2352" : "#1C2234"
        border.width: 1
        border.color: root.checked ? "#8B5CF6" : "#30FFFFFF"
        Behavior on color { ColorAnimation { duration: 160 } }
        Behavior on border.color { ColorAnimation { duration: 160 } }
    }

    Rectangle {
        width: 20
        height: 20
        radius: 10
        y: 3
        x: root.checked ? root.width - 23 : 3
        gradient: Gradient {
            GradientStop { position: 0.0; color: root.checked ? "#C4B5FD" : "#8B93A8" }
            GradientStop { position: 1.0; color: root.checked ? "#22D3EE" : "#697188" }
        }
        Behavior on x { NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }
    }

    MouseArea {
        anchors.fill: parent
        anchors.margins: -6
        enabled: root.enabled && !root.busy
        cursorShape: Qt.PointingHandCursor
        onClicked: root.toggleRequested()
    }
}
