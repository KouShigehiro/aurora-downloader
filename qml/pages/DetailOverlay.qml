import QtQuick
import QtQuick.Controls
import theme
import "../components"

// 任务详情浮层（对齐参考 TaskDetail 模态）：
// 毛玻璃背景 + 渐变面板 + header（标题/圆形关闭）+ 封面信息 + stat-grid + ProgressBar + 文件列表 + 按钮行
Item {
    id: overlay

    visible: opacity > 0.01
    opacity: 0.0
    property Item blurSource: null
    property string taskId: ""
    property var detail: ({})
    property var fileRows: []
    property real reveal: 0.0
    property int lastFilesDone: -1
    signal closed()

    Behavior on opacity { NumberAnimation { duration: Tokens.durNorm } }

    function open(id) {
        taskId = id
        lastFilesDone = -1
        refresh(true)
        opacity = 1.0
        reveal = 0.0
        revealTimer.restart()
        snapshotTimer.restart()
        focusScope.forceActiveFocus()
    }

    function close() {
        opacity = 0.0
        closeTimer.restart()
    }

    function refresh(force) {
        if (taskId.length === 0)
            return
        var d = Bridge.taskDetail(taskId)
        if (!d || d.taskId === undefined) {
            // 任务已被移除
            detail = ({})
            fileRows = []
            close()
            return
        }
        detail = d
        if (force || d.filesDone !== lastFilesDone) {
            lastFilesDone = d.filesDone
            fileRows = Bridge.taskFiles(taskId)
        }
    }

    Timer {
        id: revealTimer
        interval: 30
        onTriggered: overlay.reveal = 1.0
    }
    Timer {
        id: snapshotTimer
        interval: 120
        onTriggered: backdrop.refresh()
    }
    Timer {
        id: closeTimer
        interval: Tokens.durNorm
        onTriggered: {
            if (overlay.opacity < 0.05) {
                overlay.taskId = ""
                overlay.detail = ({})
                overlay.fileRows = []
                overlay.closed()
            }
        }
    }

    Connections {
        target: Bridge
        function onTaskUpdated(task) {
            if (overlay.visible && task.taskId === overlay.taskId)
                overlay.refresh(false)
        }
    }

    // ---------------- stat-block（对齐参考 .stat-grid .stat-block）----------------
    component StatBlock: Rectangle {
        id: statBlock
        property string num: "—"
        property string lab: ""
        property color numColor: Tokens.textMain

        width: Math.max(120, (statRow.width - 48) / 5)
        height: 78
        radius: Tokens.radiusM
        color: "#0DFFFFFF"
        border.width: 1
        border.color: Tokens.stroke

        Column {
            anchors.centerIn: parent
            spacing: 3
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: statBlock.num
                color: statBlock.numColor
                font.pixelSize: Tokens.fontL
                font.weight: Font.ExtraBold
                font.family: Tokens.fontFamily
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: statBlock.lab
                color: Tokens.textDim
                font.pixelSize: Tokens.fontXS
                font.family: Tokens.fontFamily
            }
        }
    }

    // 毛玻璃背景
    GlassBackdrop {
        id: backdrop
        anchors.fill: parent
        source: overlay.blurSource
        dim: 0.62
    }

    // 面板
    FocusScope {
        id: focusScope
        anchors.fill: parent

        Rectangle {
            id: panel
            width: Math.min(920, parent.width * 0.88)
            height: Math.min(700, parent.height * 0.88)
            anchors.centerIn: parent
            radius: Tokens.radiusXL
            border.width: 1
            border.color: Tokens.strokeStrong
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#17181D" }
                GradientStop { position: 1.0; color: "#0E0F13" }
            }
            scale: 0.965 + 0.035 * overlay.reveal

            Behavior on scale {
                NumberAnimation {
                    duration: Tokens.durSlow
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.springBezier
                }
            }

            focus: true

            // ---------- header ----------
            Item {
                id: header
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 28
                anchors.rightMargin: 20
                anchors.topMargin: 22
                height: 44

                Column {
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 60
                    spacing: 3

                    Row {
                        spacing: 8
                        Rectangle {
                            width: 8
                            height: 8
                            radius: 4
                            color: overlay.detail.siteColor ? overlay.detail.siteColor : Tokens.accent
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: overlay.detail.siteLabel ? overlay.detail.siteLabel : ""
                            color: Tokens.textDim
                            font.pixelSize: Tokens.fontXS
                            font.weight: Font.DemiBold
                            font.family: Tokens.fontFamily
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }

                    Text {
                        width: parent.width
                        text: overlay.detail.title ? overlay.detail.title : ""
                        color: Tokens.textMain
                        font.pixelSize: Tokens.fontL
                        font.weight: Font.ExtraBold
                        font.family: Tokens.fontFamily
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }
                }

                // 圆形关闭按钮（对齐参考 .modal-close）
                Rectangle {
                    id: closeBtn
                    width: 32
                    height: 32
                    radius: 16
                    anchors.right: parent.right
                    anchors.top: parent.top
                    color: closeArea.containsMouse || closeBtn.activeFocus
                           ? Tokens.surface3 : Tokens.surface2
                    border.width: 1
                    border.color: closeBtn.activeFocus ? Tokens.focusRing : Tokens.stroke
                    activeFocusOnTab: true
                    Behavior on color { ColorAnimation { duration: Tokens.durFast } }

                    Text {
                        anchors.centerIn: parent
                        text: "\u2715"
                        color: closeBtn.activeFocus ? Tokens.textMain : Tokens.textDim
                        font.pixelSize: 14
                        font.family: Tokens.fontFamily
                    }

                    MouseArea {
                        id: closeArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            closeBtn.forceActiveFocus()
                            overlay.close()
                        }
                    }

                    Keys.onReturnPressed: overlay.close()
                    Keys.onEnterPressed: overlay.close()
                    Keys.onSpacePressed: overlay.close()
                }
            }

            // ---------- 封面 + 概要 ----------
            Item {
                id: summary
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: header.bottom
                anchors.leftMargin: 28
                anchors.rightMargin: 28
                anchors.topMargin: 16
                height: 168

                CoverImage {
                    id: coverBox
                    anchors.left: parent.left
                    anchors.top: parent.top
                    width: 262
                    height: 168
                    radius: Tokens.radiusL
                    url: overlay.detail.thumb ? overlay.detail.thumb : ""
                    site: overlay.detail.site ? overlay.detail.site : ""
                    kind: overlay.detail.kind ? overlay.detail.kind : "image"
                }

                Column {
                    anchors.left: coverBox.right
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.leftMargin: 24
                    spacing: 10

                    Row {
                        spacing: 10

                        StatusChip {
                            variant: {
                                var s = overlay.detail.status
                                if (s === "downloading" || s === "resolving") return "blue"
                                if (s === "done") return "green"
                                if (s === "failed") return "red"
                                if (s === "paused") return "orange"
                                return "gray"
                            }
                            text: overlay.detail.statusText ? overlay.detail.statusText : ""
                        }

                        Text {
                            text: overlay.detail.author ? overlay.detail.author : ""
                            color: Tokens.textDim
                            font.pixelSize: Tokens.fontS
                            font.family: Tokens.fontFamily
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }

                    Text {
                        width: parent.width
                        text: {
                            if (!Bridge)
                                return ""
                            var d = overlay.detail
                            if (!d.status)
                                return ""
                            if (d.status === "done")
                                return "已完成 · 共 " + d.filesTotal + " 个文件 · " + Bridge.formatSize(d.bytesTotal)
                            if (d.status === "failed")
                                return "下载失败"
                            return d.statusText + " · " + d.filesDone + "/" + d.filesTotal + " 个文件"
                        }
                        color: Tokens.textDim
                        font.pixelSize: Tokens.fontM
                        font.family: Tokens.fontFamily
                        wrapMode: Text.Wrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                    }

                    // 错误信息（failed 时）
                    Rectangle {
                        visible: overlay.detail.status === "failed"
                                     && overlay.detail.error !== undefined
                                     && overlay.detail.error.length > 0
                        width: parent.width
                        height: errText.implicitHeight + 18
                        radius: Tokens.radiusS
                        color: Tokens.dangerSoft
                        border.width: 1
                        border.color: "#40FF453A"

                        Text {
                            id: errText
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.margins: 10
                            text: overlay.detail.error ? overlay.detail.error : ""
                            color: Tokens.dangerText
                            font.pixelSize: Tokens.fontXS
                            font.family: Tokens.fontFamily
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                        }
                    }
                }
            }

            // ---------- stat-grid ----------
            Row {
                id: statRow
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: summary.bottom
                anchors.leftMargin: 28
                anchors.rightMargin: 28
                anchors.topMargin: 16
                spacing: 12

                StatBlock {
                    num: (overlay.detail.progress !== undefined
                          ? Math.round(overlay.detail.progress * 100) : 0) + "%"
                    lab: "进度"
                    numColor: Tokens.accentLight
                }
                StatBlock {
                    num: (overlay.detail.status === "downloading" && Bridge)
                         ? Bridge.formatSpeed(overlay.detail.speed ? overlay.detail.speed : 0) : "—"
                    lab: "速度"
                }
                StatBlock {
                    num: (overlay.detail.status === "downloading" && Bridge)
                         ? Bridge.formatEta(overlay.detail.eta ? overlay.detail.eta : 0) : "—"
                    lab: "剩余时间"
                }
                StatBlock {
                    num: Bridge ? Bridge.formatSize(overlay.detail.bytesDone ? overlay.detail.bytesDone : 0) : "—"
                    lab: "已下载"
                }
                StatBlock {
                    num: (overlay.detail.filesDone ? overlay.detail.filesDone : 0)
                         + "/" + (overlay.detail.filesTotal ? overlay.detail.filesTotal : 0)
                    lab: "文件数"
                }
            }

            // ---------- 进度条 ----------
            ProgressBar {
                id: progBar
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: statRow.bottom
                anchors.leftMargin: 28
                anchors.rightMargin: 28
                anchors.topMargin: 14
                thickness: 6
                value: {
                    var s = overlay.detail.status
                    if (s === "done" || s === "failed")
                        return 1.0
                    return overlay.detail.progress ? overlay.detail.progress : 0
                }
                fromColor: {
                    var s = overlay.detail.status
                    if (s === "failed") return "#E2887F"
                    if (s === "paused") return "#FFBF5C"
                    if (s === "done") return "#5FE08A"
                    return Tokens.accentLight
                }
                toColor: {
                    var s = overlay.detail.status
                    if (s === "failed") return Tokens.danger
                    if (s === "paused") return Tokens.warn
                    if (s === "done") return Tokens.success
                    return Tokens.accent
                }
            }

            // ---------- 文件列表（对齐参考 .log-box）----------
            Rectangle {
                id: filePanel
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: progBar.bottom
                anchors.bottom: buttonRow.top
                anchors.leftMargin: 28
                anchors.rightMargin: 28
                anchors.topMargin: 16
                anchors.bottomMargin: 18
                radius: Tokens.radiusM
                color: Qt.rgba(0, 0, 0, 0.45)
                border.width: 1
                border.color: Tokens.stroke
                clip: true

                Text {
                    anchors.centerIn: parent
                    visible: fileList.count === 0
                    text: overlay.detail.status === "resolving" || overlay.detail.status === "pending"
                          ? "正在解析文件列表…" : "暂无文件信息"
                    color: Tokens.textFaint
                    font.pixelSize: Tokens.fontS
                    font.family: Tokens.fontFamily
                }

                ListView {
                    id: fileList
                    anchors.fill: parent
                    anchors.margins: 12
                    clip: true
                    spacing: 3
                    model: overlay.fileRows
                    boundsBehavior: Flickable.StopAtBounds

                    delegate: Row {
                        id: fileRow
                        required property var modelData
                        width: fileList.width
                        spacing: 10

                        Text {
                            width: 22
                            text: fileRow.modelData.done ? "\u2713" : "\u25CB"
                            color: fileRow.modelData.done ? Tokens.success : Tokens.textFaint
                            font.pixelSize: Tokens.fontS
                            font.family: Tokens.fontFamily
                        }
                        Text {
                            width: parent.width - 300
                            text: fileRow.modelData.filename
                            color: fileRow.modelData.done ? Tokens.textMain : Tokens.textDim
                            font.pixelSize: Tokens.fontXS
                            font.family: Tokens.fontFamily
                            elide: Text.ElideMiddle
                        }
                        Text {
                            width: 100
                            horizontalAlignment: Text.AlignRight
                            text: (fileRow.modelData.size > 0 && Bridge) ? Bridge.formatSize(fileRow.modelData.size) : "—"
                            color: Tokens.textFaint
                            font.pixelSize: Tokens.fontXS
                            font.family: Tokens.fontFamily
                        }
                        Text {
                            width: 56
                            horizontalAlignment: Text.AlignRight
                            text: fileRow.modelData.isZip ? "压缩包" : ""
                            color: Tokens.purple
                            font.pixelSize: Tokens.fontXS
                            font.family: Tokens.fontFamily
                        }
                    }
                }
            }

            // ---------- 操作按钮 ----------
            Row {
                id: buttonRow
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottomMargin: 24
                spacing: 12

                TVButton {
                    id: pauseBtn
                    compact: true
                    text: overlay.detail.status === "paused" ? "继续" : "暂停"
                    icon: overlay.detail.status === "paused" ? "\u25B6" : "\u23F8"
                    visible: overlay.detail.status === "downloading"
                             || overlay.detail.status === "resolving"
                             || overlay.detail.status === "pending"
                             || overlay.detail.status === "paused"
                    onClicked: {
                        if (overlay.detail.status === "paused")
                            Bridge.resumeTask(overlay.taskId)
                        else
                            Bridge.pauseTask(overlay.taskId)
                    }
                }

                TVButton {
                    id: retryBtn
                    compact: true
                    text: "重试"
                    icon: "\u21BB"
                    visible: overlay.detail.status === "failed" || overlay.detail.status === "cancelled"
                    onClicked: Bridge.retryTask(overlay.taskId)
                }

                TVButton {
                    id: folderBtn
                    compact: true
                    text: "打开文件夹"
                    onClicked: Bridge.openFolder(overlay.taskId)
                }

                TVButton {
                    id: webBtn
                    compact: true
                    text: "打开原页"
                    icon: "\u2197"
                    visible: overlay.detail.pageUrl !== undefined && overlay.detail.pageUrl !== ""
                    onClicked: Bridge.openUrl(overlay.detail.pageUrl)
                }

                TVButton {
                    id: removeBtn
                    compact: true
                    text: "移除任务"
                    destructive: true
                    visible: overlay.detail.status === "failed"
                             || overlay.detail.status === "cancelled"
                             || overlay.detail.status === "done"
                    onClicked: {
                        Bridge.removeTask(overlay.taskId)
                        overlay.close()
                    }
                }

                TVButton {
                    id: closeFootBtn
                    compact: true
                    text: "关闭"
                    onClicked: overlay.close()
                }
            }

            Keys.onPressed: function (event) {
                if (event.key === Qt.Key_Escape) {
                    overlay.close()
                    event.accepted = true
                }
            }
        }
    }
}
