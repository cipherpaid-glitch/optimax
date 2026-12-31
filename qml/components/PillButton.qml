import QtQuick
import QtQuick.Controls

Button {
    id: control
    property string variant: "primary" // primary | secondary | ghost | danger | success
    property string iconSource: ""
    property bool busy: false
    property alias labelText: label.text

    implicitHeight: 40
    implicitWidth: Math.max(72, row.implicitWidth + leftPadding + rightPadding)
    leftPadding: 16
    rightPadding: 16
    topPadding: 0
    bottomPadding: 0
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    opacity: enabled ? 1.0 : 0.42

    scale: down ? 0.97 : (hovered ? 1.02 : 1.0)
    Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 7
            opacity: control.busy ? 0.0 : 1.0
            Image {
                visible: control.iconSource !== ""
                source: control.iconSource
                sourceSize: Qt.size(30, 30)
                width: 15
                height: 15
                anchors.verticalCenter: parent.verticalCenter
                opacity: 0.92
            }
            Text {
                id: label
                text: control.text
                color: control.variant === "primary" ? "#08101C" : (control.variant === "danger" ? "#FECDD3" : (control.variant === "success" ? "#A7F3D0" : "#F5F7FF"))
                font.family: "Noto Sans"
                font.pixelSize: 13
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Text {
            anchors.centerIn: parent
            visible: control.busy
            text: "Working…"
            color: control.variant === "primary" ? "#08101C" : "#A6AEC4"
            font.family: "Noto Sans"
            font.pixelSize: 12
            font.weight: Font.DemiBold
        }
    }

    background: Rectangle {
        radius: 12
        border.width: 1
        border.color: {
            if (control.variant === "primary") return control.hovered ? "#55FFFFFF" : "#33FFFFFF"
            if (control.variant === "danger") return control.hovered ? "#99FB7185" : "#55FB7185"
            if (control.variant === "success") return control.hovered ? "#8834D399" : "#4434D399"
            if (control.variant === "ghost") return control.hovered ? "#33FFFFFF" : "#1FFFFFFF"
            return control.hovered ? "#55FFFFFF" : "#26FFFFFF"
        }
        gradient: control.variant === "primary" ? primaryGradient : null
        color: {
            if (control.variant === "primary") return "transparent"
            if (control.variant === "danger") return control.hovered ? "#3A1B27" : "#2A1620"
            if (control.variant === "success") return control.hovered ? "#14382E" : "#102B24"
            if (control.variant === "ghost") return control.hovered ? "#14FFFFFF" : "transparent"
            return control.hovered ? "#252D46" : "#1B2235"
        }
        Behavior on color { ColorAnimation { duration: 120 } }
    }

    Gradient {
        id: primaryGradient
        orientation: Gradient.Horizontal
        GradientStop { position: 0.0; color: control.hovered ? "#B7A0FF" : "#9B7BFF" }
        GradientStop { position: 0.55; color: control.hovered ? "#6EE7F9" : "#4FE0F5" }
        GradientStop { position: 1.0; color: control.hovered ? "#67E8F9" : "#22D3EE" }
    }
}
