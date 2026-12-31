import QtQuick

Item {
    id: root
    property var game: ({})
    property real radius: 16
    property bool showShade: true

    readonly property var g: (game && game.name !== undefined) ? game : ({
        "name": "", "cover": "", "cover_remote": "", "icon_path": "", "launcher": "desktop"
    })
    readonly property string imageSource: (g.cover || g.cover_remote || "")
    readonly property bool hasCover: imageSource !== ""
    readonly property bool hasIcon: !hasCover && (g.icon_path || "") !== ""
    property bool loaded: false

    onImageSourceChanged: loaded = false
    clip: true

    // Rich fallback artwork when no cover exists (or while loading).
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#1B2442" }
            GradientStop { position: 0.48; color: "#272254" }
            GradientStop { position: 1.0; color: "#0E3B4A" }
        }

        Rectangle {
            width: parent.width * 0.95
            height: width
            radius: width / 2
            x: parent.width * 0.36
            y: -parent.height * 0.25
            rotation: 25
            color: "#2A22D3EE"
            opacity: 0.55
        }
        Rectangle {
            width: parent.width * 0.85
            height: width
            radius: width / 2
            x: -parent.width * 0.42
            y: parent.height * 0.48
            rotation: -15
            color: "#3D8B5CF6"
            opacity: 0.5
        }
        Rectangle {
            width: parent.width * 0.62
            height: width
            radius: width / 2
            anchors.centerIn: parent
            color: "transparent"
            border.width: 1
            border.color: "#22FFFFFF"
            opacity: 0.6
        }
        Rectangle {
            width: parent.width * 0.86
            height: width
            radius: width / 2
            anchors.centerIn: parent
            color: "transparent"
            border.width: 1
            border.color: "#14FFFFFF"
            opacity: 0.6
        }
    }

    // Fallback monogram
    Text {
        visible: !root.hasCover
        anchors.centerIn: parent
        anchors.verticalCenterOffset: root.hasIcon ? 0 : -4
        text: (root.g.name || "?").substring(0, 1).toUpperCase()
        color: root.hasIcon ? "#26FFFFFF" : "#40FFFFFF"
        font.family: "Noto Sans"
        font.pixelSize: root.hasIcon ? 120 : 104
        font.weight: Font.Black
    }

    // Cover artwork (local file or remote URL)
    Image {
        id: coverImage
        anchors.fill: parent
        source: root.hasCover ? root.imageSource : ""
        sourceSize: Qt.size(Math.round(width * 2), Math.round(height * 2))
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        smooth: true
        opacity: (root.loaded || status === Image.Ready) ? 1.0 : 0.0
        visible: opacity > 0.0
        onStatusChanged: if (status === Image.Ready) root.loaded = true
        Behavior on opacity { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
    }

    // Fallback remote cover failure: try remote URL only if local missing is already handled in detector.

    // Desktop game icons
    Image {
        visible: root.hasIcon
        anchors.centerIn: parent
        source: root.hasIcon ? (root.g.icon_path || "") : ""
        sourceSize: Qt.size(168, 168)
        width: 84
        height: 84
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        smooth: true
    }

    // Bottom shade for overlaid controls
    Rectangle {
        visible: root.showShade
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 74
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#00070910" }
            GradientStop { position: 1.0; color: "#D9070910" }
        }
    }

    // Soft rounded frame to keep corners visually consistent
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: "transparent"
        border.width: 1
        border.color: "#26FFFFFF"
    }
}
