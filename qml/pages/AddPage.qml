import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import theme
import "../components"

// 添加页（对齐参考 NewTask 页）：42px 标题 + 卡片式链接输入区 → 解析预览 → 勾选入队
Item {
    id: page

    property Item navTarget: null
    property var previewItems: []
    property string errorText: ""
    property bool parsing: false
    property string lastUrl: ""

    // 链接是否为 YouTube（显示专用下载选项面板）
    readonly property bool isYoutubeUrl:
        urlField.text.indexOf("youtube.com") >= 0 || urlField.text.indexOf("youtu.be") >= 0

    // ---------------- 加载指示（参考 .spinner）----------------
    component Spinner: Item {
        id: spinner
        property bool running: true
        width: 22
        height: 22

        Shape {
            anchors.fill: parent
            antialiasing: true

            ShapePath {
                strokeColor: "#29FFFFFF"
                strokeWidth: 2.5
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                PathAngleArc {
                    centerX: 11
                    centerY: 11
                    radiusX: 9.75
                    radiusY: 9.75
                    startAngle: 0
                    sweepAngle: 359.99
                }
            }
            ShapePath {
                strokeColor: "#F5F5F7"
                strokeWidth: 2.5
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                PathAngleArc {
                    centerX: 11
                    centerY: 11
                    radiusX: 9.75
                    radiusY: 9.75
                    startAngle: 0
                    sweepAngle: 90
                }
            }
        }

        RotationAnimation on rotation {
            running: spinner.running
            loops: Animation.Infinite
            from: 0
            to: 360
            duration: 800
        }
    }

    // ---------------- 输入区 ----------------
    Column {
        id: inputArea
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: Tokens.padPage
        anchors.topMargin: 10
        spacing: 18

        Item {
            width: parent.width
            height: pageTitle.implicitHeight + pageSub.implicitHeight + 18

            Text {
                id: pageTitle
                anchors.left: parent.left
                anchors.top: parent.top
                text: "添加下载"
                color: Tokens.textMain
                font.pixelSize: Tokens.fontTitle
                font.weight: Font.ExtraBold
                font.family: Tokens.fontFamily
            }
            Text {
                id: pageSub
                anchors.left: parent.left
                anchors.top: pageTitle.bottom
                anchors.topMargin: 8
                text: "支持 Pixiv / FanBox / FurAffinity / Patreon / Pawchive 的作品与作者主页，以及 YouTube 视频与播放列表"
                color: Tokens.textDim
                font.pixelSize: 15
                font.family: Tokens.fontFamily
            }
        }

        // 链接输入卡片（settings-card 风格）
        Rectangle {
            width: parent.width
            implicitHeight: inputCardCol.implicitHeight + 52
            radius: Tokens.radiusXL
            border.width: 1
            border.color: Tokens.stroke
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#16FFFFFF" }
                GradientStop { position: 1.0; color: "#09FFFFFF" }
            }

            Column {
                id: inputCardCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 26
                spacing: 16

                Text {
                    text: "链接"
                    color: Tokens.textMain
                    font.pixelSize: Tokens.fontM
                    font.weight: Font.Bold
                    font.family: Tokens.fontFamily
                }

                Row {
                    spacing: 12
                    width: parent.width

                    Rectangle {
                        id: urlBox
                        width: parent.width - 420
                        height: 54
                        radius: Tokens.radiusM
                        color: urlField.activeFocus ? Tokens.surface3 : Tokens.surface2
                        border.width: urlField.activeFocus ? 2 : 1
                        border.color: urlField.activeFocus ? Tokens.focusRing : Tokens.stroke
                        Behavior on border.color { ColorAnimation { duration: Tokens.durFast } }
                        Behavior on color { ColorAnimation { duration: Tokens.durFast } }

                        TextInput {
                            id: urlField
                            anchors.fill: parent
                            anchors.leftMargin: 18
                            anchors.rightMargin: 18
                            verticalAlignment: TextInput.AlignVCenter
                            color: Tokens.textMain
                            font.pixelSize: Tokens.fontS
                            font.family: Tokens.fontFamily
                            selectionColor: Tokens.accent
                            selectByMouse: true
                            clip: true
                            focus: true

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                visible: urlField.text.length === 0
                                text: "粘贴作品链接或作者主页链接…"
                                color: Tokens.textFaint
                                font: urlField.font
                            }

                            Keys.onReturnPressed: page.startParse(false)
                            Keys.onUpPressed: if (page.navTarget !== null) page.navTarget.forceActiveFocus()
                            Keys.onDownPressed: {
                                if (ytCard.visible)
                                    ytPanel.focusFirst()
                                else
                                    previewGrid.forceActiveFocus()
                            }
                        }
                    }

                    TVButton {
                        id: parseBtn
                        text: page.parsing ? "解析中…" : "解析预览"
                        icon: "\u2315"
                        primary: true
                        enabled: !page.parsing && urlField.text.trim().length > 0
                        anchors.verticalCenter: urlBox.verticalCenter
                        KeyNavigation.left: urlBox
                        KeyNavigation.down: previewGrid
                        onClicked: page.startParse(false)
                    }

                    TVButton {
                        text: "快速添加"
                        icon: "\u26A1"
                        enabled: !page.parsing && urlField.text.trim().length > 0
                        anchors.verticalCenter: urlBox.verticalCenter
                        KeyNavigation.down: previewGrid
                        onClicked: page.startParse(true)
                    }
                }

                // 解析中 / 错误提示
                Row {
                    spacing: 10
                    visible: page.parsing || page.errorText.length > 0
                    height: visible ? Math.max(spinnerBox.height, errText.implicitHeight) : 0

                    Spinner {
                        id: spinnerBox
                        running: page.parsing
                        visible: page.parsing
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        id: errText
                        anchors.verticalCenter: parent.verticalCenter
                        text: page.parsing ? "正在解析，请稍候…" : page.errorText
                        color: page.parsing ? Tokens.textDim : Tokens.dangerText
                        font.pixelSize: 13
                        font.family: Tokens.fontFamily
                        width: Math.min(implicitWidth, page.width - Tokens.padPage * 2 - 52)
                        wrapMode: Text.Wrap
                    }
                }
            }
        }

        // YouTube 专用下载选项（链接为 YouTube 时显示）：分辨率 / 音频质量 / 容器
        Rectangle {
            id: ytCard
            width: parent.width
            visible: page.isYoutubeUrl
            height: visible ? ytCardCol.implicitHeight + 44 : 0
            radius: Tokens.radiusXL
            border.width: 1
            border.color: Tokens.stroke
            clip: true
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#14FF4D64" }
                GradientStop { position: 1.0; color: "#08FF4D64" }
            }

            Column {
                id: ytCardCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 26
                spacing: 16

                Row {
                    spacing: 12

                    Rectangle {
                        width: 10
                        height: 10
                        radius: 5
                        color: "#FF4D64"
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        text: "YouTube 下载选项"
                        color: Tokens.textMain
                        font.pixelSize: Tokens.fontM
                        font.weight: Font.Bold
                        font.family: Tokens.fontFamily
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        text: "高清画质分流下载视频/音频后自动合并 · 仅音频模式可提取音轨"
                        color: Tokens.textFaint
                        font.pixelSize: Tokens.fontXS
                        font.family: Tokens.fontFamily
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }

                YoutubeOptionsPanel {
                    id: ytPanel
                    keyNavUp: urlBox
                    keyNavDown: previewGrid.visible ? previewGrid : null
                    onOptionsChanged: Bridge.setYoutubeOptions(ytPanel.options)
                }
            }
        }
    }

    // ---------------- 预览区 ----------------
    Item {
        id: previewArea
        anchors.top: inputArea.bottom
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: Tokens.padPage
        anchors.rightMargin: Tokens.padPage
        anchors.topMargin: 26
        visible: previewModel.count > 0

        Row {
            id: previewHeader
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            spacing: 16

            Text {
                text: "解析到 " + previewModel.count + " 个作品"
                color: Tokens.textMain
                font.pixelSize: Tokens.fontL
                font.weight: Font.Bold
                font.family: Tokens.fontFamily
                anchors.verticalCenter: parent.verticalCenter
            }

            TVButton {
                compact: true
                text: "全选"
                anchors.verticalCenter: parent.verticalCenter
                onClicked: page.selectAll(true)
            }
            TVButton {
                compact: true
                text: "全不选"
                anchors.verticalCenter: parent.verticalCenter
                onClicked: page.selectAll(false)
            }

            Item { width: 12; height: 1 }

            TVButton {
                id: enqueueBtn
                compact: true
                primary: true
                text: "下载已选 (" + page.selectionCount() + ")"
                enabled: page.selectionCount() > 0
                anchors.verticalCenter: parent.verticalCenter
                KeyNavigation.up: urlBox
                onClicked: page.enqueueSelected()
            }
        }

        GridView {
            id: previewGrid
            anchors.top: previewHeader.bottom
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.topMargin: 18
            clip: true
            cellWidth: Math.min(360, width / 3)
            cellHeight: 330
            keyNavigationWraps: true
            boundsBehavior: Flickable.StopAtBounds

            model: ListModel { id: previewModel }

            delegate: Item {
                id: pcell
                width: previewGrid.cellWidth
                height: previewGrid.cellHeight

                required property int index
                required property string title
                required property string author
                required property string site
                required property string siteLabel
                required property color siteColor
                required property string kind
                required property string thumb
                required property string pageUrl
                required property bool selected

                readonly property bool focused: previewGrid.currentIndex === pcell.index && previewGrid.activeFocus

                Rectangle {
                    id: pcard
                    width: parent.width - 22
                    height: parent.height - 22
                    anchors.centerIn: parent
                    radius: Tokens.radiusL
                    border.width: pcell.selected ? 2 : 1
                    border.color: pcell.focused ? Tokens.focusRing
                                                  : (pcell.selected ? Tokens.accent : Tokens.stroke)
                    gradient: Gradient {
                        GradientStop {
                            position: 0.0
                            color: pcell.selected ? "#1F2C40" : "#16FFFFFF"
                        }
                        GradientStop {
                            position: 1.0
                            color: pcell.selected ? "#141C28" : "#09FFFFFF"
                        }
                    }
                    scale: pcell.focused ? 1.065 : 1.0
                    transformOrigin: Item.Center

                    Behavior on scale {
                        NumberAnimation {
                            duration: Tokens.durNorm
                            easing.type: Easing.BezierSpline
                            easing.bezierCurve: Tokens.springBezier
                        }
                    }
                    Behavior on border.color { ColorAnimation { duration: Tokens.durFast } }

                    CoverImage {
                        id: pcover
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 6
                        height: parent.height * 0.66
                        radius: Tokens.radiusM
                        url: pcell.thumb
                        site: pcell.site
                        kind: pcell.kind
                    }

                    // 勾选指示
                    Rectangle {
                        id: checkDot
                        anchors.right: pcover.right
                        anchors.top: pcover.top
                        anchors.margins: 12
                        width: 28
                        height: 28
                        radius: 14
                        color: pcell.selected ? Tokens.accent : "#8C000000"
                        border.width: 2
                        border.color: pcell.selected ? "#FFFFFF" : "#66FFFFFF"
                        Text {
                            anchors.centerIn: parent
                            text: "\u2713"
                            color: "#FFFFFF"
                            font.pixelSize: 15
                            font.weight: Font.Bold
                            opacity: pcell.selected ? 1.0 : 0.0
                            Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
                        }
                    }

                    // 站点色点
                    Rectangle {
                        anchors.left: pcover.left
                        anchors.top: pcover.top
                        anchors.margins: 13
                        width: 9
                        height: 9
                        radius: 5
                        color: pcell.siteColor
                    }

                    Column {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: pcover.bottom
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.topMargin: 12
                        spacing: 3
                        Text {
                            width: parent.width
                            text: pcell.title
                            color: Tokens.textMain
                            font.pixelSize: 15
                            font.weight: Font.Bold
                            font.family: Tokens.fontFamily
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }
                        Text {
                            width: parent.width
                            text: pcell.author + " · " + pcell.siteLabel
                            color: Tokens.textDim
                            font.pixelSize: Tokens.fontXS
                            font.family: Tokens.fontFamily
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }
                    }
                }

                function toggle() {
                    previewModel.setProperty(pcell.index, "selected", !pcell.selected)
                }

                Keys.onReturnPressed: pcell.toggle()
                Keys.onEnterPressed: pcell.toggle()
                Keys.onSpacePressed: pcell.toggle()
                Keys.onUpPressed: {
                    if (pcell.index < previewGrid.columns) {
                        previewGrid.forceActiveFocus()
                        if (page.navTarget !== null)
                            page.navTarget.forceActiveFocus()
                    } else {
                        previewGrid.moveCurrentIndexUp()
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        previewGrid.forceActiveFocus()
                        previewGrid.currentIndex = pcell.index
                        pcell.toggle()
                    }
                }
            }
        }
    }

    // ---------------- 逻辑 ----------------
    function startParse(quick) {
        var url = urlField.text.trim()
        if (url.length === 0)
            return
        page.lastUrl = url
        page.parsing = true
        page.errorText = ""
        if (!quick) {
            previewModel.clear()
            page.previewItems = []
        }
        if (quick)
            Bridge.quickAdd(url)
        else
            Bridge.parseUrl(url)
    }

    function selectionCount() {
        var n = 0
        for (var i = 0; i < previewModel.count; i++) {
            if (previewModel.get(i).selected)
                n++
        }
        return n
    }

    function selectAll(value) {
        for (var i = 0; i < previewModel.count; i++)
            previewModel.setProperty(i, "selected", value)
    }

    function enqueueSelected() {
        var indices = []
        for (var i = 0; i < previewModel.count; i++) {
            if (previewModel.get(i).selected)
                indices.push(i)
        }
        if (indices.length > 0) {
            Bridge.enqueueSelected(indices)
            previewModel.clear()
            page.previewItems = []
        }
    }

    Connections {
        target: Bridge
        function onPreviewReady(items) {
            page.parsing = false
            page.errorText = ""
            page.previewItems = items
            previewModel.clear()
            for (var i = 0; i < items.length; i++) {
                var w = items[i]
                previewModel.append({
                    "index": w.index,
                    "title": w.title,
                    "author": w.author,
                    "site": w.site,
                    "siteLabel": w.siteLabel,
                    "siteColor": w.siteColor,
                    "kind": w.kind,
                    "thumb": w.thumb,
                    "pageUrl": w.pageUrl,
                    "selected": true
                })
            }
            if (items.length > 0)
                previewGrid.forceActiveFocus()
        }
        function onPreviewFailed(message) {
            page.parsing = false
            if (message.length > 0)
                page.errorText = message
        }
        function onPreviewStarted(url) {
            page.parsing = true
            page.errorText = ""
        }
    }

    function focusInput() {
        urlField.forceActiveFocus()
    }

    // 初始同步面板选项到后端（入队时随任务快照）
    Component.onCompleted: Bridge.setYoutubeOptions(ytPanel.options)
}
