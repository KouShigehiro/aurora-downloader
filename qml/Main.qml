import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import theme
import "components"
import "pages"

// 应用外壳（对齐 X Media Downloader 设计系统）：
// 无边框窗口 + 径向光斑背景 + 56px 标题栏（品牌 / 居中胶囊 tabs / 交通灯窗控）
ApplicationWindow {
    id: window

    width: 1360
    height: 860
    minimumWidth: 1100
    minimumHeight: 720
    visible: true
    color: "#000000"
    title: "Aurora Downloader"
    flags: Qt.Window | Qt.FramelessWindowHint

    property int currentPage: 0
    property var statsData: ({ "total": 0, "active": 0, "pending": 0, "paused": 0,
                               "done": 0, "failed": 0, "cancelled": 0, "speed": 0 })
    readonly property var pageTitles: ["队列", "添加下载", "设置", "运行日志"]
    property var pageItems: [queueLoader.item, addLoader.item, settingsLoader.item, logLoader.item]

    // ---------------- 背景（app-shell：黑底 + 双径向光斑）----------------
    Rectangle {
        anchors.fill: parent
        color: Tokens.bg0
    }

    Shape {
        id: blueGlow
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: "transparent"
            startX: 0
            startY: 0
            fillGradient: RadialGradient {
                centerX: blueGlow.width * 0.7
                centerY: -blueGlow.height * 0.1
                centerRadius: Math.max(blueGlow.width * 0.46, 620)
                focalX: centerX
                focalY: centerY
                GradientStop { position: 0.0; color: Qt.rgba(50 / 255, 70 / 255, 130 / 255, 0.22) }
                GradientStop { position: 1.0; color: Qt.rgba(50 / 255, 70 / 255, 130 / 255, 0.0) }
            }
            PathRectangle {
                width: blueGlow.width
                height: blueGlow.height
            }
        }
    }

    Shape {
        id: purpleGlow
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: "transparent"
            startX: 0
            startY: 0
            fillGradient: RadialGradient {
                centerX: purpleGlow.width * 0.1
                centerY: purpleGlow.height * 1.1
                centerRadius: Math.max(purpleGlow.width * 0.4, 520)
                focalX: centerX
                focalY: centerY
                GradientStop { position: 0.0; color: Qt.rgba(120 / 255, 60 / 255, 160 / 255, 0.12) }
                GradientStop { position: 1.0; color: Qt.rgba(120 / 255, 60 / 255, 160 / 255, 0.0) }
            }
            PathRectangle {
                width: purpleGlow.width
                height: purpleGlow.height
            }
        }
    }

    // ---------------- 标题栏（56px）----------------
    Item {
        id: titlebar
        height: Tokens.titlebarH
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        z: 10

        // 拖拽层（底层，tabs / 窗控位于其上）
        MouseArea {
            anchors.fill: parent
            onPressed: window.startSystemMove()
            onDoubleClicked: window.toggleMaximize()
        }

        // 左侧品牌：蓝渐变圆点 + 发光
        Row {
            anchors.left: parent.left
            anchors.leftMargin: 20
            anchors.verticalCenter: parent.verticalCenter
            spacing: 9

            Item {
                width: 9
                height: 9
                anchors.verticalCenter: parent.verticalCenter

                Rectangle {
                    anchors.centerIn: parent
                    width: 21
                    height: 21
                    radius: 11
                    color: "#400A84FF"
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 9
                    height: 9
                    radius: 5
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: "#59A7FF" }
                        GradientStop { position: 1.0; color: "#0A84FF" }
                    }
                }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Aurora"
                color: Tokens.textMain
                font.pixelSize: 15
                font.weight: Font.Bold
                font.family: Tokens.fontFamily
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "下载器"
                color: Tokens.textFaint
                font.pixelSize: Tokens.fontXS
                font.family: Tokens.fontFamily
            }
        }

        // 中部胶囊 tabs
        Rectangle {
            id: tabBar
            anchors.centerIn: parent
            width: tabRow.width + 8
            height: tabRow.height + 8
            radius: height / 2
            color: "#0FFFFFFF"
            border.width: 1
            border.color: Tokens.stroke

            FocusScope {
                id: navBar
                anchors.fill: parent

                Keys.onPressed: function (event) {
                    if (window.handleShortcut(event))
                        event.accepted = true
                }

                Row {
                    id: tabRow
                    anchors.centerIn: parent
                    spacing: 4

                    Repeater {
                        id: tabRepeater
                        model: window.pageTitles

                        delegate: Item {
                            id: tab
                            required property int index
                            required property string modelData

                            width: tabText.implicitWidth + 40
                            height: 34
                            activeFocusOnTab: true
                            focus: index === window.currentPage
                            anchors.verticalCenter: parent.verticalCenter

                            scale: activeFocus ? 1.08 : 1.0
                            Behavior on scale {
                                NumberAnimation {
                                    duration: Tokens.durNorm
                                    easing.type: Easing.BezierSpline
                                    easing.bezierCurve: Tokens.springBezier
                                }
                            }

                            // active 胶囊（白 16%）
                            Rectangle {
                                anchors.fill: parent
                                radius: height / 2
                                color: window.currentPage === tab.index ? Tokens.surface3 : "transparent"
                                Behavior on color { ColorAnimation { duration: Tokens.durFast } }
                            }

                            // 焦点环
                            Rectangle {
                                anchors.fill: parent
                                radius: height / 2
                                color: "transparent"
                                border.width: 1.5
                                border.color: Tokens.focusRing
                                opacity: tab.activeFocus ? 1.0 : 0.0
                                Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
                            }

                            Text {
                                id: tabText
                                anchors.centerIn: parent
                                text: tab.modelData
                                color: (tab.activeFocus || window.currentPage === tab.index)
                                       ? Tokens.textMain : Tokens.textDim
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                                font.family: Tokens.fontFamily
                                Behavior on color { ColorAnimation { duration: Tokens.durFast } }
                            }

                            KeyNavigation.left: tab.index > 0 ? tabRepeater.itemAt(tab.index - 1) : null
                            KeyNavigation.right: tab.index < window.pageTitles.length - 1
                                                 ? tabRepeater.itemAt(tab.index + 1) : null

                            Keys.onDownPressed: window.focusCurrentPage()
                            Keys.onReturnPressed: window.switchPage(tab.index)
                            Keys.onEnterPressed: window.switchPage(tab.index)
                            Keys.onSpacePressed: window.switchPage(tab.index)

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    tab.forceActiveFocus()
                                    window.switchPage(tab.index)
                                }
                            }
                        }
                    }
                }
            }
        }

        // 右侧交通灯窗控（13px 圆点，hover 黄/绿/红）
        Row {
            anchors.right: parent.right
            anchors.rightMargin: 20
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8

            component WinDot: Rectangle {
                id: dot
                width: 13
                height: 13
                radius: 6.5

                property color hoverColor: "#52FFFFFF"
                signal clicked()

                color: dotArea.containsMouse ? hoverColor : Tokens.surface3
                Behavior on color { ColorAnimation { duration: Tokens.durFast } }

                MouseArea {
                    id: dotArea
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: dot.clicked()
                }
            }

            WinDot {
                hoverColor: Tokens.yellow
                onClicked: window.showMinimized()
            }
            WinDot {
                hoverColor: Tokens.success
                onClicked: window.toggleMaximize()
            }
            WinDot {
                hoverColor: Tokens.danger
                onClicked: window.close()
            }
        }
    }

    // ---------------- 页面容器 ----------------
    Item {
        id: pageHost
        anchors.top: titlebar.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        clip: true

        Keys.onPressed: function (event) {
            if (window.handleShortcut(event))
                event.accepted = true
        }

        Loader {
            id: queueLoader
            anchors.fill: parent
            source: "pages/QueuePage.qml"
            active: true
            visible: window.currentPage === 0
            opacity: visible ? 1.0 : 0.0
            y: visible ? 0 : 26
            Behavior on opacity { NumberAnimation { duration: Tokens.durNorm } }
            Behavior on y {
                NumberAnimation {
                    duration: Tokens.durNorm
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.springBezier
                }
            }
            onLoaded: {
                item.navTarget = navBar
                item.detailRequested.connect(function (taskId) {
                    detailOverlay.open(taskId)
                })
            }
        }

        Loader {
            id: addLoader
            // loadOnce：加载完成后保持实例，避免切页重载（命令式赋值打破 active↔status 绑定循环）
            property bool loadOnce: false
            anchors.fill: parent
            source: "pages/AddPage.qml"
            active: window.currentPage === 1 || loadOnce
            onStatusChanged: if (status === Loader.Ready) loadOnce = true
            visible: window.currentPage === 1
            opacity: visible ? 1.0 : 0.0
            y: visible ? 0 : 26
            Behavior on opacity { NumberAnimation { duration: Tokens.durNorm } }
            Behavior on y {
                NumberAnimation {
                    duration: Tokens.durNorm
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.springBezier
                }
            }
            onLoaded: item.navTarget = navBar
        }

        Loader {
            id: settingsLoader
            // loadOnce：加载完成后保持实例，避免切页重载（命令式赋值打破 active↔status 绑定循环）
            property bool loadOnce: false
            anchors.fill: parent
            source: "pages/SettingsPage.qml"
            active: window.currentPage === 2 || loadOnce
            onStatusChanged: if (status === Loader.Ready) loadOnce = true
            visible: window.currentPage === 2
            opacity: visible ? 1.0 : 0.0
            y: visible ? 0 : 26
            Behavior on opacity { NumberAnimation { duration: Tokens.durNorm } }
            Behavior on y {
                NumberAnimation {
                    duration: Tokens.durNorm
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.springBezier
                }
            }
            onLoaded: item.navTarget = navBar
        }

        Loader {
            id: logLoader
            // loadOnce：加载完成后保持实例，避免切页重载（命令式赋值打破 active↔status 绑定循环）
            property bool loadOnce: false
            anchors.fill: parent
            source: "pages/LogPage.qml"
            active: window.currentPage === 3 || loadOnce
            onStatusChanged: if (status === Loader.Ready) loadOnce = true
            visible: window.currentPage === 3
            opacity: visible ? 1.0 : 0.0
            y: visible ? 0 : 26
            Behavior on opacity { NumberAnimation { duration: Tokens.durNorm } }
            Behavior on y {
                NumberAnimation {
                    duration: Tokens.durNorm
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.springBezier
                }
            }
            onLoaded: item.navTarget = navBar
        }
    }

    // ---------------- 详情浮层 ----------------
    DetailOverlay {
        id: detailOverlay
        anchors.fill: parent
        blurSource: pageHost
        z: 50
        onClosed: window.focusCurrentPage()

        Keys.onPressed: function (event) {
            if (window.handleShortcut(event))
                event.accepted = true
        }
    }

    // ---------------- Toast ----------------
    Toast {
        id: toast
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height - height - 34
        z: 90
    }

    // ---------------- 窗口边缘 resize 热区（无边框窗口）----------------
    Item {
        id: resizeEdges
        anchors.fill: parent
        z: 300

        enabled: window.visibility !== Window.Maximized

        MouseArea { // 上
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            height: 5
            cursorShape: Qt.SizeVerCursor
            onPressed: window.startSystemResize(Qt.TopEdge)
        }
        MouseArea { // 下
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            height: 5
            cursorShape: Qt.SizeVerCursor
            onPressed: window.startSystemResize(Qt.BottomEdge)
        }
        MouseArea { // 左
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: 5
            cursorShape: Qt.SizeHorCursor
            onPressed: window.startSystemResize(Qt.LeftEdge)
        }
        MouseArea { // 右
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: 5
            cursorShape: Qt.SizeHorCursor
            onPressed: window.startSystemResize(Qt.RightEdge)
        }

        // 四角（后声明 → 更高层级，优先命中）
        MouseArea { // 左上
            anchors.top: parent.top
            anchors.left: parent.left
            width: 10
            height: 10
            cursorShape: Qt.SizeFDiagCursor
            onPressed: window.startSystemResize(Qt.TopEdge | Qt.LeftEdge)
        }
        MouseArea { // 右上
            anchors.top: parent.top
            anchors.right: parent.right
            width: 10
            height: 10
            cursorShape: Qt.SizeBDiagCursor
            onPressed: window.startSystemResize(Qt.TopEdge | Qt.RightEdge)
        }
        MouseArea { // 左下
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            width: 10
            height: 10
            cursorShape: Qt.SizeBDiagCursor
            onPressed: window.startSystemResize(Qt.BottomEdge | Qt.LeftEdge)
        }
        MouseArea { // 右下
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            width: 10
            height: 10
            cursorShape: Qt.SizeFDiagCursor
            onPressed: window.startSystemResize(Qt.BottomEdge | Qt.RightEdge)
        }
    }

    // ---------------- 逻辑 ----------------
    function toggleMaximize() {
        if (window.visibility === Window.Maximized)
            window.showNormal()
        else
            window.showMaximized()
    }

    function switchPage(index) {
        if (index === window.currentPage) {
            window.focusCurrentPage()
            return
        }
        window.currentPage = index
        focusSwitchTimer.pageIndex = index
        focusSwitchTimer.restart()
    }

    function focusCurrentPage() {
        var item = window.pageItems[window.currentPage]
        if (!item)
            return
        if (window.currentPage === 0 && item.focusGrid)
            item.focusGrid()
        else if (window.currentPage === 1 && item.focusInput)
            item.focusInput()
    }

    Timer {
        id: focusSwitchTimer
        property int pageIndex: 0
        interval: 60
        onTriggered: {
            if (window.currentPage === focusSwitchTimer.pageIndex)
                window.focusCurrentPage()
        }
    }

    Timer {
        id: statsTimer
        interval: 800
        running: true
        repeat: true
        onTriggered: window.statsData = Bridge.stats()
    }

    Component.onCompleted: {
        window.statsData = Bridge.stats()
    }

    Connections {
        target: Bridge
        function onStatsTick() {
            window.statsData = Bridge.stats()
        }
        function onToastRequested(message) {
            toast.show(message)
        }
        function onPreviewReady() {
            window.switchPage(1)
        }
    }

    // 全局快捷键：F1-F4 切换页面（键盘事件从焦点项沿父链冒泡，故挂在三个焦点根上）
    function handleShortcut(event) {
        if (event.key === Qt.Key_F1) {
            window.switchPage(0)
            return true
        }
        if (event.key === Qt.Key_F2) {
            window.switchPage(1)
            return true
        }
        if (event.key === Qt.Key_F3) {
            window.switchPage(2)
            return true
        }
        if (event.key === Qt.Key_F4) {
            window.switchPage(3)
            return true
        }
        return false
    }
}
