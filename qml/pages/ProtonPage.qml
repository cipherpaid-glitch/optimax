import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: root
    property var backend: null
    signal confirmRequested(var spec)

    readonly property var protons: (backend && backend.protons) ? backend.protons : []
    readonly property var ge: (backend && backend.geLatest) ? backend.geLatest : ({})
    readonly property var caches: (backend && backend.shaderCaches) ? backend.shaderCaches : []
    readonly property var backups: (backend && backend.shaderBackups) ? backend.shaderBackups : []
    readonly property string shaderTotal: (backend && backend.shaderTotal) ? backend.shaderTotal : "0 B"

    function prettyVersion(p) {
        var d = (p.display_name || p.name || "")
        var parts = d.split(" ")
        if (parts.length > 1 && /^[0-9]+$/.test(parts[0])) {
            parts.shift()
            return parts.join(" ")
        }
        return d
    }
    function copyText(text) {
        if (backend) backend.copyToClipboard(text || "")
    }
    function formatDate(ts) {
        if (!ts) return ""
        var d = new Date(ts * 1000)
        var pad = function(n) { return (n < 10 ? "0" : "") + n }
        return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes())
    }
    function requestClear(entry) {
        if (!backend) return
        var pv = backend.previewShaderClear(entry.appid)
        if (!pv || pv.ok === false) {
            backend.pushToast(pv.message || "Could not prepare shader cache preview.", "error")
            return
        }
        root.confirmRequested({
            "action": "shader_clear", "token": pv.token, "appid": entry.appid,
            "title": "Clear shader cache — " + (entry.name || entry.appid),
            "subtitle": entry.size_text + " · " + entry.files + " files · moved to a reversible backup, not deleted",
            "steps": pv.steps || [], "commandText": "",
            "warning": pv.warning || "", "blocked": false,
            "confirmLabel": "Clear shader cache", "confirmVariant": "danger"
        })
    }
    function requestRestore(entry) {
        if (!backend) return
        var pv = backend.previewShaderRestore(entry.id)
        if (!pv || pv.ok === false) {
            backend.pushToast(pv.message || "Backup not available.", "error")
            return
        }
        root.confirmRequested({
            "action": "shader_restore", "token": pv.token, "backupId": entry.id,
            "title": "Restore shader cache — " + (entry.name || entry.appid),
            "subtitle": pv.size_text + " · moved back to the Steam shadercache folder",
            "steps": pv.steps || [], "commandText": "",
            "warning": pv.warning || "", "blocked": pv.blocked || "",
            "confirmLabel": "Restore cache", "confirmVariant": "primary"
        })
    }

    Connections {
        target: root.backend
        function onProtonsChanged() {}
    }

    Component.onCompleted: {
        if (backend && (!backend.geLatest || backend.geLatest.status === "idle")) backend.checkGeProton()
    }

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.leftMargin: 26
        anchors.rightMargin: 22
        anchors.topMargin: 6
        anchors.bottomMargin: 10
        clip: true
        contentWidth: width
        contentHeight: col.implicitHeight + 8
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: col
            width: flick.width - 8
            spacing: 13

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Layout.alignment: Qt.AlignTop

                // ---- Proton runtimes ----
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    implicitHeight: protonCol.implicitHeight + 28
                    radius: 18
                    color: "transparent"
                    border.width: 1
                    border.color: "#22FFFFFF"
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "#EB1A2032" }
                        GradientStop { position: 1.0; color: "#D90E131F" }
                    }
                    ColumnLayout {
                        id: protonCol
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: 16
                        spacing: 9
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            Image { source: "../../assets/icons/layers.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.8 }
                            Text { text: "PROTON RUNTIMES"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.3 }
                            Rectangle {
                                height: 19; radius: 9.5; width: pcCount.implicitWidth + 14
                                color: "#1F8B5CF6"; border.width: 1; border.color: "#448B5CF6"
                                Text { id: pcCount; anchors.centerIn: parent; text: root.protons.length + ""; color: "#DDD6FE"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.Bold }
                            }
                            Item { Layout.fillWidth: true }
                            PillButton {
                                text: "Rescan"
                                iconSource: "../../assets/icons/refresh.svg"
                                variant: "secondary"
                                Layout.preferredHeight: 30
                                onClicked: if (root.backend) root.backend.refreshProtons()
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: "From ~/.steam/root/compatibilitytools.d and Steam's common folder (Proton Experimental, GE-Proton, …)."
                            color: "#7E8AA3"; font.family: "Noto Sans"; font.pixelSize: 11; wrapMode: Text.WordWrap
                        }
                        Text {
                            visible: root.protons.length === 0
                            Layout.fillWidth: true
                            text: "No Proton runtimes found. Steam installs Proton Experimental in steamapps/common, and custom builds go in compatibilitytools.d."
                            color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap
                        }
                        Repeater {
                            model: root.protons
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: prRow.implicitHeight + 18
                                radius: 12
                                color: "#10FFFFFF"; border.width: 1; border.color: "#14FFFFFF"
                                RowLayout {
                                    id: prRow
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                    anchors.margins: 9
                                    spacing: 10
                                    Rectangle {
                                        Layout.preferredWidth: 32; Layout.preferredHeight: 32; radius: 10
                                        color: modelData.kind === "GE-Proton" ? "#298B5CF6" : "#1F22D3EE"
                                        border.width: 1
                                        border.color: modelData.kind === "GE-Proton" ? "#558B5CF6" : "#4422D3EE"
                                        Text {
                                            anchors.centerIn: parent
                                            text: modelData.kind === "GE-Proton" ? "GE" : "P"
                                            color: modelData.kind === "GE-Proton" ? "#DDD6FE" : "#A5F3FC"
                                            font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.Black
                                        }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 2
                                        RowLayout {
                                            spacing: 6
                                            Layout.fillWidth: true
                                            Text {
                                                Layout.fillWidth: true
                                                text: root.prettyVersion(modelData)
                                                color: "#F2F5FF"; font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.DemiBold
                                                elide: Text.ElideRight
                                            }
                                            Rectangle {
                                                height: 19; radius: 9.5; width: kindTxt.implicitWidth + 14
                                                color: modelData.kind === "GE-Proton" ? "#298B5CF6" : "#1F22D3EE"
                                                border.width: 1
                                                border.color: modelData.kind === "GE-Proton" ? "#558B5CF6" : "#4422D3EE"
                                                Text { id: kindTxt; anchors.centerIn: parent; text: modelData.kind; color: modelData.kind === "GE-Proton" ? "#DDD6FE" : "#A5F3FC"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.5 }
                                            }
                                        }
                                        Text {
                                            Layout.fillWidth: true
                                            text: modelData.path || ""
                                            color: "#6E7891"; font.family: "Noto Sans Mono"; font.pixelSize: 10
                                            elide: Text.ElideMiddle
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // ---- GE-Proton updater ----
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                    implicitHeight: Math.max(protonCol.implicitHeight + 28, geCol.implicitHeight + 28)
                    radius: 18
                    color: "transparent"
                    border.width: 1
                    border.color: "#22FFFFFF"
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "#EB1A2032" }
                        GradientStop { position: 1.0; color: "#D90E131F" }
                    }
                    ColumnLayout {
                        id: geCol
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: 16
                        spacing: 9
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            Image { source: "../../assets/icons/download.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.8 }
                            Text { text: "GE-PROTON UPDATES"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.3 }
                            Item { Layout.fillWidth: true }
                            Rectangle {
                                visible: root.ge.status === "ok"
                                height: 20; radius: 10; width: geBadgeTxt.implicitWidth + 16
                                color: root.ge.update_available ? "#26FBBF24" : "#2234D399"
                                border.width: 1
                                border.color: root.ge.update_available ? "#55FBBF24" : "#5534D399"
                                Text {
                                    id: geBadgeTxt
                                    anchors.centerIn: parent
                                    text: root.ge.update_available ? "UPDATE AVAILABLE" : "UP TO DATE"
                                    color: root.ge.update_available ? "#FDE68A" : "#A7F3D0"
                                    font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.8
                                }
                            }
                        }

                        // idle / loading
                        RowLayout {
                            visible: root.ge.status === "idle" || root.ge.status === "loading" || root.ge.status === undefined
                            Layout.fillWidth: true
                            spacing: 10
                            Text {
                                Layout.fillWidth: true
                                text: root.ge.status === "loading" ? "Checking GitHub for the latest GE-Proton release…" : "Check GitHub for the newest GloriousEggroll Proton build."
                                color: "#9AA4BC"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap
                            }
                            PillButton {
                                visible: root.ge.status !== "loading"
                                text: "Check GitHub"
                                iconSource: "../../assets/icons/refresh.svg"
                                Layout.preferredHeight: 34
                                onClicked: if (root.backend) root.backend.checkGeProton()
                            }
                        }

                        // ok
                        ColumnLayout {
                            visible: root.ge.status === "ok"
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: root.ge.tag || ""
                                color: "#F5F7FF"; font.family: "Noto Sans"; font.pixelSize: 19; font.weight: Font.Bold
                            }
                            Text {
                                Layout.fillWidth: true
                                text: (root.ge.installed
                                       ? "Installed in compatibilitytools.d — you are on the latest release."
                                       : "A newer GE-Proton release is available. Optimax never downloads or installs it for you; use the steps below.")
                                color: "#9AA4BC"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap; lineHeight: 1.15
                            }
                            Rectangle {
                                visible: !root.ge.installed && (root.ge.install_hint || "") !== ""
                                Layout.fillWidth: true
                                implicitHeight: hintBody.implicitHeight + 18
                                radius: 11
                                color: "#CC070A12"; border.width: 1; border.color: "#1FFFFFFF"
                                ColumnLayout {
                                    id: hintBody
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                    anchors.margins: 10
                                    spacing: 4
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: "MANUAL INSTALL (COMMANDS FOR YOU TO RUN)"; color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.8; Layout.fillWidth: true }
                                        Rectangle {
                                            height: 22; radius: 8; width: copyTxt.implicitWidth + 16
                                            color: copyMouse.containsMouse ? "#22FFFFFF" : "#14FFFFFF"
                                            Text { id: copyTxt; anchors.centerIn: parent; text: "Copy"; color: "#C7D2FE"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold }
                                            MouseArea { id: copyMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.copyText(root.ge.install_hint || "") }
                                        }
                                    }
                                    TextEdit {
                                        Layout.fillWidth: true
                                        text: root.ge.install_hint || ""
                                        readOnly: true; selectByMouse: true
                                        color: "#C7D2FE"; selectionColor: "#558B5CF6"
                                        font.family: "Noto Sans Mono"; font.pixelSize: 10
                                        wrapMode: TextEdit.WrapAnywhere
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                PillButton {
                                    text: "Open release page"
                                    iconSource: "../../assets/icons/external.svg"
                                    variant: "secondary"
                                    Layout.preferredHeight: 33
                                    onClicked: if (root.backend) root.backend.openUrl(root.ge.url || root.ge.releases_url || "")
                                }
                                PillButton {
                                    text: "Check again"
                                    iconSource: "../../assets/icons/refresh.svg"
                                    variant: "ghost"
                                    Layout.preferredHeight: 33
                                    onClicked: if (root.backend) root.backend.checkGeProton()
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    visible: !!root.ge.checked_at
                                    text: root.ge.checked_at ? ("checked " + root.formatDate(root.ge.checked_at)) : ""
                                    color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 10
                                }
                            }
                        }

                        // error
                        ColumnLayout {
                            visible: root.ge.status === "error"
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: "Could not check GitHub"
                                color: "#FDE68A"; font.family: "Noto Sans"; font.pixelSize: 13; font.weight: Font.DemiBold
                            }
                            Text {
                                Layout.fillWidth: true
                                text: root.ge.error || "Network request failed."
                                color: "#9AA4BC"; font.family: "Noto Sans"; font.pixelSize: 12; wrapMode: Text.WordWrap
                            }
                            RowLayout {
                                spacing: 8
                                PillButton {
                                    text: "Open releases page"
                                    iconSource: "../../assets/icons/external.svg"
                                    variant: "secondary"
                                    Layout.preferredHeight: 33
                                    onClicked: if (root.backend) root.backend.openUrl(root.ge.releases_url || "https://github.com/GloriousEggroll/proton-ge-custom/releases")
                                }
                                PillButton {
                                    text: "Retry"
                                    iconSource: "../../assets/icons/refresh.svg"
                                    Layout.preferredHeight: 33
                                    onClicked: if (root.backend) root.backend.checkGeProton()
                                }
                            }
                        }
                    }
                }
            }

            // ---- Shader caches ----
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: shaderCol.implicitHeight + 28
                radius: 18
                color: "transparent"
                border.width: 1
                border.color: "#22FFFFFF"
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#EB1A2032" }
                    GradientStop { position: 1.0; color: "#D90E131F" }
                }
                ColumnLayout {
                    id: shaderCol
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.margins: 16
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 7
                        Image { source: "../../assets/icons/trash.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.8 }
                        Text { text: "STEAM SHADER CACHES"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.3 }
                        Rectangle {
                            height: 20; radius: 10; width: totalTxt.implicitWidth + 16
                            color: "#1F22D3EE"; border.width: 1; border.color: "#4422D3EE"
                            Text { id: totalTxt; anchors.centerIn: parent; text: root.shaderTotal; color: "#A5F3FC"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold }
                        }
                        Item { Layout.fillWidth: true }
                        Text { text: "Reversible: moved to a backup folder, never deleted outright"; color: "#6E7891"; font.family: "Noto Sans"; font.pixelSize: 10 }
                        PillButton {
                            text: "Refresh"
                            iconSource: "../../assets/icons/refresh.svg"
                            variant: "secondary"
                            Layout.preferredHeight: 30
                            onClicked: if (root.backend) root.backend.refreshProtons()
                        }
                    }
                    Text {
                        visible: root.caches.length === 0
                        Layout.fillWidth: true
                        text: "No Steam shadercache folders found in your Steam libraries."
                        color: "#8E98B0"; font.family: "Noto Sans"; font.pixelSize: 12
                        topPadding: 2; bottomPadding: 2
                    }
                    Repeater {
                        model: root.caches
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: cacheRow.implicitHeight + 14
                            radius: 11
                            color: "#0DFFFFFF"; border.width: 1; border.color: "#12FFFFFF"
                            RowLayout {
                                id: cacheRow
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 8
                                spacing: 10
                                Rectangle {
                                    Layout.preferredWidth: 30; Layout.preferredHeight: 30; radius: 9
                                    color: "#1A22D3EE"; border.width: 1; border.color: "#3322D3EE"
                                    Image { anchors.centerIn: parent; source: "../../assets/icons/layers.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.85 }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text { Layout.fillWidth: true; text: modelData.name || modelData.appid; color: "#EEF2FF"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight }
                                    Text { Layout.fillWidth: true; text: "AppID " + modelData.appid + "  ·  " + modelData.files + " files  ·  " + modelData.path; color: "#6E7891"; font.family: "Noto Sans Mono"; font.pixelSize: 9; elide: Text.ElideMiddle }
                                }
                                Text { text: modelData.size_text; color: "#A5F3FC"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; Layout.preferredWidth: 70; horizontalAlignment: Text.AlignRight }
                                PillButton {
                                    text: "Clear…"
                                    iconSource: "../../assets/icons/trash.svg"
                                    variant: "danger"
                                    Layout.preferredHeight: 31
                                    Layout.preferredWidth: 96
                                    onClicked: root.requestClear(modelData)
                                }
                            }
                        }
                    }
                }
            }

            // ---- Shader backups ----
            Rectangle {
                visible: root.backups.length > 0
                Layout.fillWidth: true
                implicitHeight: backupCol.implicitHeight + 28
                radius: 18
                color: "transparent"
                border.width: 1
                border.color: "#22FFFFFF"
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#EB1A2032" }
                    GradientStop { position: 1.0; color: "#D90E131F" }
                }
                ColumnLayout {
                    id: backupCol
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.margins: 16
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 7
                        Image { source: "../../assets/icons/folder.svg"; sourceSize: Qt.size(26, 26); width: 14; height: 14; opacity: 0.8 }
                        Text { text: "SHADER CACHE BACKUPS"; color: "#8B96AF"; font.family: "Noto Sans"; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.3 }
                        Item { Layout.fillWidth: true }
                        PillButton {
                            text: "Open backup folder"
                            iconSource: "../../assets/icons/folder.svg"
                            variant: "ghost"
                            Layout.preferredHeight: 30
                            onClicked: if (root.backend) root.backend.openPath(root.backend.dataDir() + "/shader-cache-backups")
                        }
                    }
                    Repeater {
                        model: root.backups
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: bkRow.implicitHeight + 14
                            radius: 11
                            color: "#0DFFFFFF"; border.width: 1; border.color: "#12FFFFFF"
                            RowLayout {
                                id: bkRow
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 8
                                spacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text { Layout.fillWidth: true; text: (modelData.name || modelData.appid) + "  ·  " + modelData.size_text; color: "#EEF2FF"; font.family: "Noto Sans"; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight }
                                    Text { Layout.fillWidth: true; text: root.formatDate(modelData.created_at) + "  ·  " + modelData.backup_path; color: "#6E7891"; font.family: "Noto Sans Mono"; font.pixelSize: 9; elide: Text.ElideMiddle }
                                }
                                Rectangle {
                                    visible: !modelData.available
                                    height: 24; radius: 12; width: restoredTxt.implicitWidth + 18
                                    color: "#1AFFFFFF"; border.width: 1; border.color: "#24FFFFFF"
                                    Text { id: restoredTxt; anchors.centerIn: parent; text: modelData.restored_at ? "RESTORED" : "MISSING"; color: "#9AA4BC"; font.family: "Noto Sans"; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.7 }
                                }
                                PillButton {
                                    visible: modelData.available === true
                                    text: "Restore…"
                                    iconSource: "../../assets/icons/refresh.svg"
                                    variant: "secondary"
                                    Layout.preferredHeight: 31
                                    Layout.preferredWidth: 100
                                    onClicked: root.requestRestore(modelData)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
