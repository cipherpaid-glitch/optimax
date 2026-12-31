import QtQuick

Rectangle {
    id: root
    property bool interactive: false
    property bool hovered: interactive && hover.hovered
    property bool glow: true

    radius: 20
    color: "transparent"
    border.width: 1
    border.color: root.hovered ? "#668B5CF6" : (root.glow ? "#22FFFFFF" : "#1AFFFFFF")
    gradient: Gradient {
        GradientStop { position: 0.0; color: root.hovered ? "#F2222942" : "#EB1A2032" }
        GradientStop { position: 1.0; color: root.hovered ? "#EB141A2A" : "#D90E131F" }
    }
    Behavior on border.color { ColorAnimation { duration: 160 } }

    HoverHandler { id: hover }
}
