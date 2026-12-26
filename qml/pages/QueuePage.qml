import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import theme
import "../components"

// 队列页（对齐参考 Tasks 页 + Home hero）：
// hero（标题 + 状态 chips + stat-block 统计）→ 控制行（segmented 状态筛选 + 批量操作）
// → 站点 chips → 任务卡片网格（进度环 + 状态徽章 + 进度条 + mini 操作）
Item {
    id: page

    property Item navTarget: null        // 顶部导航（由 Main.qml 注入）
    property string currentTaskId: ""
    property var stats: ({ "total": 0, "active": 0, "pending": 0, "paused": 0,
                           "done": 0, "failed": 0, "cancelled": 0, "speed": 0 })
    signal detailRequested(string taskId)

    // ---------------- 筛选定义 ----------------
    readonly property var siteFilters: [
        { key: "", label: "全部", color: "transparent" },
        { key: "pixiv", label: "Pixiv", color: "#0096FA" },
        { key: "fanbox", label: "FanBox", color: "#E6455A" },
        { key: "furaffinity", label: "FurAffinity", color: "#FF8A00" },
        { key: "patreon", label: "Patreon", color: "#F96854" },
        { key: "pawchive", label: "Pawchive", color: "#9B6EF3" },
        { key: "youtube", label: "YouTube", color: "#FF0033" }
    ]
    readonly property var statusFilters: [
        { key: "", label: "全部" },
        { key: "active", label: "下载中" },
        { key: "pending", label: "排队中" },
        { key: "paused", label: "已暂停" },
        { key: "done", label: "已完成" },
        { key: "failed", label: "失败" }
    ]
    property string siteFilter: ""
    property string statusFilter: ""

    // ---------------- 内联组件 ----------------
    component StatBlock: Rectangle {
        id: statBlock
        property string num: "0"
        property string lab: ""
        property color numColor: Tokens.textMain

        width: 112
        height: 86
        radius: Tokens.radiusL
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
                font.pixelSize: Tokens.fontXL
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

    component MiniBtn: Rectangle {
        id: mini
        property string glyph: ""
        property string label: ""
        property bool danger: false
        signal clicked()

        height: 30
        width: miniRow.implicitWidth + 22
        radius: 15
        color: {
            if (mini.danger)
                return miniArea.containsMouse ? "#40FF453A" : Tokens.dangerSoft
            return miniArea.containsMouse ? Tokens.surface3 : Tokens.surface2
        }
        border.width: 1
        border.color: mini.danger ? "#40FF453A" : Tokens.stroke
        Behavior on color { ColorAnimation { duration: Tokens.durFast } }

        Row {
            id: miniRow
            anchors.centerIn: parent
            spacing: 5
            Text {
                visible: mini.glyph.length > 0
                text: mini.glyph
                anchors.verticalCenter: parent.verticalCenter
                color: mini.danger ? Tokens.dangerText : Tokens.textDim
                font.pixelSize: Tokens.fontXS
                font.family: Tokens.fontFamily
            }
            Text {
                text: mini.label
                anchors.verticalCenter: parent.verticalCenter
                color: mini.danger ? Tokens.dangerText : Tokens.textMain
                font.pixelSize: Tokens.fontXS
                font.weight: Font.DemiBold
                font.family: Tokens.fontFamily
            }
        }

        MouseArea {
            id: miniArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: mini.clicked()
        }
    }

    // ---------------- 卡片网格 ----------------
    ScrollView {
        id: scroll
        anchors.fill: parent
        anchors.leftMargin: Tokens.padPage - 12
        anchors.rightMargin: Tokens.padPage - 12
        clip: true

        GridView {
            id: grid
            focus: true
            cellWidth: Math.min(560, width / 2)
            cellHeight: 396
            leftMargin: 12
            rightMargin: 12
            topMargin: 4
            bottomMargin: 40
            keyNavigationWraps: true
            boundsBehavior: Flickable.StopAtBounds
            cacheBuffer: 800

            // 控制区锚点（header 内 segmented 完成后写入）
            property Item controlsAnchor: null

            model: QueueModel

            Component.onCompleted: {
                QueueModel.setSiteFilter("")
                QueueModel.setStatusFilter("")
            }

            displaced: Transition {
                NumberAnimation { properties: "x,y"; duration: Tokens.durFast }
            }

            // ============ header：hero + 控制行 + 站点 chips ============
            header: Item {
                id: headerArea
                width: grid.width
                height: headerCol.implicitHeight + 26

                Column {
                    id: headerCol
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    spacing: 20

                    // ---- hero ----
                    Rectangle {
                        id: hero
                        width: parent.width
                        height: Math.max(heroLeft.height, heroRight.height) + 68
                        radius: Tokens.radiusXL
                        border.width: 1
                        border.color: Tokens.stroke
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0.0; color: "#E6171E34" }
                            GradientStop { position: 0.55; color: "#EB0C0D11" }
                            GradientStop { position: 1.0; color: "#EB0C0D11" }
                        }

                        // 右上角蓝色柔光
                        Shape {
                            id: heroGlow
                            anchors.fill: parent
                            preferredRendererType: Shape.CurveRenderer

                            ShapePath {
                                strokeColor: "transparent"
                                startX: 0
                                startY: 0
                                fillGradient: RadialGradient {
                                    centerX: heroGlow.width * 0.9
                                    centerY: heroGlow.height * 0.05
                                    centerRadius: Math.max(heroGlow.width * 0.3, 300)
                                    focalX: centerX
                                    focalY: centerY
                                    GradientStop { position: 0.0; color: Qt.rgba(10 / 255, 132 / 255, 255 / 255, 0.16) }
                                    GradientStop { position: 1.0; color: Qt.rgba(10 / 255, 132 / 255, 255 / 255, 0.0) }
                                }
                                PathRectangle {
                                    width: heroGlow.width
                                    height: heroGlow.height
                                }
                            }
                        }

                        // 左侧：标题 + 副标题 + 状态 chips
                        Column {
                            id: heroLeft
                            anchors.left: parent.left
                            anchors.leftMargin: 38
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 10

                            Text {
                                text: "下载队列"
                                color: Tokens.textMain
                                font.pixelSize: Tokens.fontHero
                                font.weight: Font.ExtraBold
                                font.family: Tokens.fontFamily
                            }

                            Text {
                                text: "集中管理全部下载任务：解析、下载、暂停与重试"
                                color: Tokens.textDim
                                font.pixelSize: 15
                                font.family: Tokens.fontFamily
                            }

                            Row {
                                spacing: 8
                                topPadding: 4
                                visible: page.stats.total > 0

                                StatusChip {
                                    visible: page.stats.active > 0
                                    variant: "blue"
                                    text: "下载中 " + page.stats.active + " · " + (Bridge ? Bridge.formatSpeed(page.stats.speed) : "")
                                }
                                StatusChip {
                                    visible: page.stats.pending > 0
                                    variant: "gray"
                                    text: "等待 " + page.stats.pending
                                }
                                StatusChip {
                                    visible: page.stats.failed > 0
                                    variant: "red"
                                    text: "失败 " + page.stats.failed
                                }
                                StatusChip {
                                    visible: page.stats.done > 0
                                    variant: "green"
                                    text: "已完成 " + page.stats.done
                                }
                            }
                        }

                        // 右侧：stat-block 统计
                        Row {
                            id: heroRight
                            anchors.right: parent.right
                            anchors.rightMargin: 38
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 12

                            StatBlock { num: String(page.stats.active); lab: "进行中"; numColor: Tokens.accentLight }
                            StatBlock { num: String(page.stats.done); lab: "已完成"; numColor: Tokens.success }
                            StatBlock { num: String(page.stats.failed); lab: "失败"; numColor: Tokens.dangerText }
                            StatBlock { num: String(page.stats.total); lab: "总任务" }
                        }
                    }

                    // ---- 控制行：segmented 状态筛选 + 批量按钮 ----
                    Item {
                        width: parent.width
                        height: 40

                        SegmentedControl {
                            id: statusSeg
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            model: page.statusFilters
                            currentKey: page.statusFilter
                            keyNavUp: page.navTarget
                            keyNavDown: grid

                            onActivated: function (key) {
                                page.statusFilter = key
                                QueueModel.setStatusFilter(key)
                            }

                            Component.onCompleted: {
                                Qt.callLater(function () {
                                    grid.controlsAnchor = statusSeg.firstItem
                                })
                            }
                        }

                        Row {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 10

                            TVButton {
                                compact: true
                                text: "重试失败"
                                icon: "\u21BB"
                                destructive: true
                                visible: page.stats.failed > 0
                                onClicked: Bridge.retryAllFailed()
                            }
                            TVButton {
                                compact: true
                                text: "清除已结束"
                                visible: page.stats.done + page.stats.cancelled > 0
                                onClicked: Bridge.clearFinishedTasks()
                            }
                        }
                    }

                    // ---- 站点 chips ----
                    Row {
                        id: siteRow
                        spacing: 8

                        Repeater {
                            model: page.siteFilters
                            delegate: TagChip {
                                id: siteChip
                                required property var modelData
                                required property int index

                                text: modelData.label
                                dotColor: modelData.color
                                selected: page.siteFilter === modelData.key
                                KeyNavigation.down: grid
                                KeyNavigation.up: {
                                    if (index > 0)
                                        return siteRowChildAt(index - 1)
                                    return statusSeg.firstItem
                                }
                                onClicked: {
                                    page.siteFilter = modelData.key
                                    QueueModel.setSiteFilter(modelData.key)
                                }
                            }
                        }
                    }

                    // ---- 空状态 ----
                    Item {
                        width: parent.width
                        height: grid.count === 0 ? 240 : 0
                        visible: grid.count === 0

                        Column {
                            anchors.centerIn: parent
                            spacing: 10

                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: "\u2B07"
                                font.pixelSize: 40
                                opacity: 0.55
                                color: Tokens.textFaint
                            }
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: page.stats.total === 0 ? "队列为空" : "没有符合筛选条件的任务"
                                color: Tokens.textDim
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                                font.family: Tokens.fontFamily
                            }
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: "到「添加下载」粘贴作品或作者主页链接"
                                color: Tokens.textFaint
                                font.pixelSize: 13
                                font.family: Tokens.fontFamily
                            }
                        }
                    }
                }

                function siteRowChildAt(i) {
                    return siteRow.children[i]
                }
            }

            // ============ 任务卡片 ============
            delegate: Item {
                id: cell
                width: grid.cellWidth
                height: grid.cellHeight

                required property int index
                required property string taskId
                required property string title
                required property string author
                required property string site
                required property string siteLabel
                required property color siteColor
                required property string status
                required property string statusText
                required property real progress
                required property real filesDone
                required property real filesTotal
                required property real bytesDone
                required property real bytesTotal
                required property real speed
                required property real eta
                required property string thumb
                required property string kind
                required property string error
                required property bool isActive
                required property string detailText

                readonly property bool focused: grid.currentIndex === cell.index && grid.activeFocus

                Item {
                    id: cardWrap
                    width: parent.width - 24
                    height: parent.height - 24
                    anchors.centerIn: parent
                    scale: cell.focused ? 1.055 : 1.0
                    z: cell.focused ? 2 : 1
                    transformOrigin: Item.Center

                    Behavior on scale {
                        NumberAnimation {
                            duration: Tokens.durNorm
                            easing.type: Easing.BezierSpline
                            easing.bezierCurve: Tokens.springBezier
                        }
                    }

                    // 焦点外环（模拟 shadow-focus 的白色描边）
                    Rectangle {
                        anchors.fill: card
                        anchors.margins: -3
                        radius: card.radius + 3
                        color: "transparent"
                        border.width: 2
                        border.color: Tokens.focusRing
                        opacity: cell.focused ? 1.0 : 0.0
                        Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
                    }

                    Rectangle {
                        id: card
                        anchors.fill: parent
                        radius: Tokens.radiusL
                        border.width: 1
                        border.color: Tokens.stroke
                        gradient: Gradient {
                            GradientStop { position: 0.0; color: "#16FFFFFF" }
                            GradientStop { position: 1.0; color: "#09FFFFFF" }
                        }

                        // ---------- 封面 ----------
                        Item {
                            id: coverArea
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.leftMargin: 6
                            anchors.rightMargin: 6
                            anchors.topMargin: 6
                            height: 200

                            CoverImage {
                                anchors.fill: parent
                                radius: Tokens.radiusM
                                url: cell.thumb
                                site: cell.site
                                kind: cell.kind
                            }

                            // 站点徽标（左上）
                            Rectangle {
                                anchors.left: parent.left
                                anchors.top: parent.top
                                anchors.margins: 14
                                width: badgeRow.implicitWidth + 22
                                height: 26
                                radius: 13
                                color: "#A6000000"

                                Row {
                                    id: badgeRow
                                    anchors.centerIn: parent
                                    spacing: 6
                                    Rectangle {
                                        width: 7
                                        height: 7
                                        radius: 4
                                        color: cell.siteColor
                                        anchors.verticalCenter: parent.verticalCenter
                                    }
                                    Text {
                                        text: cell.siteLabel
                                        color: "#FFFFFF"
                                        font.pixelSize: Tokens.fontXS
                                        font.weight: Font.DemiBold
                                        font.family: Tokens.fontFamily
                                        anchors.verticalCenter: parent.verticalCenter
                                    }
                                }
                            }

                            // 状态徽章（右上）
                            StatusChip {
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.margins: 14
                                variant: {
                                    if (cell.status === "downloading" || cell.status === "resolving") return "blue"
                                    if (cell.status === "done") return "green"
                                    if (cell.status === "failed") return "red"
                                    if (cell.status === "paused") return "orange"
                                    return "gray"
                                }
                                text: cell.statusText
                            }
                        }

                        // ---------- 信息区 ----------
                        Column {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: coverArea.bottom
                            anchors.leftMargin: 18
                            anchors.rightMargin: 18
                            anchors.topMargin: 14
                            spacing: 12

                            // 行 1：进度环 + 标题
                            Item {
                                width: parent.width
                                height: 52

                                ProgressRing {
                                    id: ring
                                    width: 52
                                    height: 52
                                    anchors.left: parent.left
                                    anchors.verticalCenter: parent.verticalCenter
                                    strokeWidth: 5
                                    progress: (cell.status === "done" || cell.status === "failed")
                                              ? 1.0 : cell.progress
                                    ringColor: {
                                        if (cell.status === "failed") return Tokens.danger
                                        if (cell.status === "paused") return Tokens.warn
                                        if (cell.status === "done") return Tokens.success
                                        return Tokens.accent
                                    }

                                    Text {
                                        anchors.centerIn: parent
                                        text: {
                                            if (cell.status === "done") return "\u2713"
                                            if (cell.status === "failed") return "\u2715"
                                            if (cell.status === "paused") return "\u23F8"
                                            return Math.round(ring.animatedProgress * 100) + "%"
                                        }
                                        color: cell.status === "failed" ? Tokens.dangerText
                                               : (cell.status === "done" ? Tokens.success : Tokens.textMain)
                                        font.pixelSize: (cell.status === "done" || cell.status === "failed"
                                                         || cell.status === "paused") ? 17 : 12
                                        font.weight: Font.Bold
                                        font.family: Tokens.fontFamily
                                    }
                                }

                                Column {
                                    anchors.left: ring.right
                                    anchors.leftMargin: 13
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 4

                                    Text {
                                        width: parent.width
                                        text: cell.title
                                        color: Tokens.textMain
                                        font.pixelSize: 16
                                        font.weight: Font.Bold
                                        font.family: Tokens.fontFamily
                                        elide: Text.ElideRight
                                        maximumLineCount: 1
                                    }
                                    Text {
                                        width: parent.width
                                        text: cell.author + " · " + cell.siteLabel
                                        color: Tokens.textDim
                                        font.pixelSize: 13
                                        font.family: Tokens.fontFamily
                                        elide: Text.ElideRight
                                        maximumLineCount: 1
                                    }
                                }
                            }

                            // 行 2：进度条
                            ProgressBar {
                                width: parent.width
                                thickness: 5
                                value: (cell.status === "done" || cell.status === "failed")
                                       ? 1.0 : cell.progress
                                fromColor: {
                                    if (cell.status === "failed") return "#E2887F"
                                    if (cell.status === "paused") return "#FFBF5C"
                                    if (cell.status === "done") return "#5FE08A"
                                    return Tokens.accentLight
                                }
                                toColor: {
                                    if (cell.status === "failed") return Tokens.danger
                                    if (cell.status === "paused") return Tokens.warn
                                    if (cell.status === "done") return Tokens.success
                                    return Tokens.accent
                                }
                            }

                            // 行 3：统计文本
                            Text {
                                width: parent.width
                                text: {
                                    if (!Bridge)
                                        return ""
                                    if (cell.status === "failed")
                                        return cell.error.length > 0 ? cell.error : "未知错误"
                                    if (cell.status === "done")
                                        return cell.filesTotal + " 个文件 · " + Bridge.formatSize(cell.bytesTotal)
                                    if (cell.status === "downloading")
                                        return Bridge.formatSpeed(cell.speed) + " · 剩 " + Bridge.formatEta(cell.eta)
                                               + " · " + cell.filesDone + "/" + cell.filesTotal
                                    if (cell.status === "paused")
                                        return "已暂停 · " + cell.filesDone + "/" + cell.filesTotal + " 个文件"
                                    return cell.detailText
                                }
                                color: cell.status === "failed" ? Tokens.dangerText : Tokens.textDim
                                font.pixelSize: Tokens.fontXS
                                font.family: Tokens.fontFamily
                                elide: Text.ElideRight
                                maximumLineCount: 1
                            }

                            // 行 4：mini 操作按钮
                            Row {
                                spacing: 8

                                MiniBtn {
                                    visible: cell.status === "downloading" || cell.status === "resolving"
                                             || cell.status === "pending"
                                    glyph: "\u23F8"
                                    label: "暂停"
                                    onClicked: Bridge.pauseTask(cell.taskId)
                                }
                                MiniBtn {
                                    visible: cell.status === "paused"
                                    glyph: "\u25B6"
                                    label: "继续"
                                    onClicked: Bridge.resumeTask(cell.taskId)
                                }
                                MiniBtn {
                                    visible: cell.status === "failed" || cell.status === "cancelled"
                                    glyph: "\u21BB"
                                    label: "重试"
                                    onClicked: Bridge.retryTask(cell.taskId)
                                }
                                MiniBtn {
                                    visible: cell.status !== "resolving" && cell.status !== "pending"
                                    label: "文件夹"
                                    onClicked: Bridge.openFolder(cell.taskId)
                                }
                                MiniBtn {
                                    visible: cell.status === "done" || cell.status === "failed"
                                             || cell.status === "cancelled"
                                    label: "移除"
                                    danger: true
                                    onClicked: Bridge.removeTask(cell.taskId)
                                }
                            }
                        }
                    }
                }

                // 键盘导航
                KeyNavigation.up: cell.index < grid.columns ? grid.controlsAnchor : null
                KeyNavigation.down: null

                Keys.onReturnPressed: page.detailRequested(cell.taskId)
                Keys.onEnterPressed: page.detailRequested(cell.taskId)

                Keys.onPressed: function (event) {
                    if (event.key === Qt.Key_Space) {
                        if (cell.status === "downloading" || cell.status === "resolving" || cell.status === "pending")
                            Bridge.pauseTask(cell.taskId)
                        else if (cell.status === "paused")
                            Bridge.resumeTask(cell.taskId)
                        event.accepted = true
                    } else if (event.key === Qt.Key_R) {
                        Bridge.retryTask(cell.taskId)
                        event.accepted = true
                    } else if (event.key === Qt.Key_Delete) {
                        Bridge.removeTask(cell.taskId)
                        event.accepted = true
                    } else if (event.key === Qt.Key_O) {
                        Bridge.openFolder(cell.taskId)
                        event.accepted = true
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        grid.forceActiveFocus()
                        grid.currentIndex = cell.index
                        page.detailRequested(cell.taskId)
                    }
                }
            }
        }
    }

    // ScrollView 滚动跟随焦点
    Connections {
        target: grid
        function onCurrentIndexChanged() {
            grid.positionViewAtIndex(grid.currentIndex, GridView.Contain)
        }
    }

    // 页面快捷键
    Keys.onPressed: function (event) {
        if (event.key === Qt.Key_Escape && page.navTarget !== null) {
            page.navTarget.forceActiveFocus()
            event.accepted = true
        }
    }

    function focusGrid() {
        grid.forceActiveFocus()
    }

    // ---------------- 统计刷新 ----------------
    function refreshStats() {
        page.stats = Bridge.stats()
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: page.refreshStats()
    }

    Connections {
        target: Bridge
        function onStatsTick() {
            page.refreshStats()
        }
    }

    Component.onCompleted: {
        page.refreshStats()
        grid.forceActiveFocus()
    }
}
