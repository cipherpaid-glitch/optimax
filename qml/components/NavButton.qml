import QtQuick

Item {
    id: root
    property string label: ""
    property string iconSource: ""
    property bool active: false
    property int badge: -1
    property bool pulsing: false
    signal clicked()

    implicitHeight: 46
    implicitWidth: 188

    Rectangle {
        anchors.fill: parent
        radius: 13
        color: root.active ? "#1F8B5CF6" : (hover.hovered ? "#12FFFFFF" : "transparent")
        border.width: 1
        border.color: root.active ? "#4D8B5CF6" : "transparent"
        Behavior on color { ColorAnimation { duration: 150 } }

        Rectangle {
            visible: root.active
            anchors.left: parent.left
            anchors.leftMargin: 0
            anchors.verticalCenter: parent.verticalCenter
            width: 3
            height: 22
            radius: 2
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#8B5CF6" }
                GradientStop { position: 1.0; color: "#22D3EE" }
            }
        }

        Row {
            anchors.fill: parent
            anchors.leftMargin: 15
            anchors.rightMargin: 12
            spacing: 11

            Image {
                source: root.iconSource
                sourceSize: Qt.size(40, 40)
                width: 19
                height: 19
                anchors.verticalCenter: parent.verticalCenter
                opacity: root.active ? 1.0 : (hover.hovered ? 0.85 : 0.55)
                Behavior on opacity { NumberAnimation { duration: 140 } }
            }

            Text {
                text: root.label
                color: root.active ? "#F5F7FF" : (hover.hovered ? "#DDE3F5" : "#9AA3BA")
                font.family: "Noto Sans"
                font.pixelSize: 14
                font.weight: root.active ? Font.DemiBold : Font.Medium
                anchors.verticalCenter: parent.verticalCenter
            }

        }

        Item {
            anchors.right: parent.right
            anchors.rightMargin: 11
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(badgeRect.width, pulse.width)
            height: 18

            Rectangle {
                id: badgeRect
                visible: root.badge >= 0
                anchors.centerIn: parent
                width: badgeText.implicitWidth + 14
                height: 19
                radius: 9.5
                color: root.active ? "#338B5CF6" : "#14FFFFFF"
                Text {
                    id: badgeText
                    anchors.centerIn: parent
                    text: root.badge
                    color: root.active ? "#DDD6FE" : "#9AA3BA"
                    font.family: "Noto Sans"
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                }
            }

            Rectangle {
                id: pulse
                visible: root.pulsing && !root.active
                anchors.centerIn: parent
                width: 7
                height: 7
                radius: 4
                color: "#34D399"
                SequentialAnimation on opacity {
                    running: pulse.visible
                    loops: Animation.Infinite
                    NumberAnimation { from: 1.0; to: 0.25; duration: 900; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.25; to: 1.0; duration: 900; easing.type: Easing.InOutSine }
                }
            }
        }
    }

    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
