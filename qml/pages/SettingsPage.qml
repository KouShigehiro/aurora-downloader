import QtQuick
import QtQuick.Controls
import theme
import "../components"

// 设置页（对齐参考 Settings 页）：42px 标题行 + 保存按钮 → 双列 settings 卡片 + setting-row
Item {
    id: page

    property Item navTarget: null

    // ---------------- 本地设置副本 ----------------
    property string downloadDir: ""
    property string proxy: ""
    property int concurrency: 3
    property int retries: 3
    property real retryBackoff: 1.5
    property int batchLimit: 500
    property string folderTemplate: ""
    property string filenameTemplate: ""
    property bool convertUgoira: false
    property real faInterval: 1.0

    property var cookieCounts: ({})
    property string cookieSite: "pixiv"
    property string cookieText: ""

    // 响应式网格宽度（双列 settings-grid，窄窗口退化为单列）
    property real gridWidth: 0
    readonly property real cardWidth: gridWidth >= 1040 ? (gridWidth - 18) / 2 : gridWidth

    readonly property var cookieSites: [
        { key: "pixiv", label: "Pixiv", hint: "PHPSESSID（R-18/敏感内容必需）" },
        { key: "fanbox", label: "FanBox", hint: "FANBOXSESSID（会员内容必需）" },
        { key: "furaffinity", label: "FurAffinity", hint: "a / b Cookie（成人内容）与 cf_clearance" },
        { key: "patreon", label: "Patreon", hint: "session_id（会员内容必需）" },
        { key: "pawchive", label: "Pawchive", hint: "一般无需登录" },
        { key: "youtube", label: "YouTube", hint: "可选（年龄限制/会员视频需要）" }
    ]

    function load() {
        var s = Bridge.getSettings()
        page.downloadDir = s.download_dir
        page.proxy = s.proxy
        page.concurrency = s.max_concurrency
        page.retries = s.retries
        page.retryBackoff = s.retry_backoff
        page.batchLimit = s.batch_limit
        page.folderTemplate = s.folder_template
        page.filenameTemplate = s.filename_template
        page.convertUgoira = s.convert_ugoira
        ytPanel.loadFrom({
            mode: s.youtube_mode,
            height: s.youtube_height,
            container: s.youtube_container,
            audio_abr: s.youtube_audio_abr,
            audio_fmt: s.youtube_audio_fmt
        })
        page.faInterval = s.fa_request_interval
        page.cookieCounts = s.cookies
        page.cookieText = Bridge.cookiesRaw(page.cookieSite)
    }

    function save() {
        Bridge.saveSettings({
            "download_dir": page.downloadDir,
            "proxy": page.proxy.trim(),
            "max_concurrency": page.concurrency,
            "retries": page.retries,
            "retry_backoff": page.retryBackoff,
            "batch_limit": page.batchLimit,
            "folder_template": page.folderTemplate,
            "filename_template": page.filenameTemplate,
            "convert_ugoira": page.convertUgoira,
            "youtube_mode": ytPanel.options.mode,
            "youtube_height": ytPanel.options.height,
            "youtube_container": ytPanel.options.container,
            "youtube_audio_abr": ytPanel.options.audio_abr,
            "youtube_audio_fmt": ytPanel.options.audio_fmt,
            "fa_request_interval": page.faInterval
        })
    }

    Component.onCompleted: load()

    // ---------------- 共享组件 ----------------
    component TF: TextField {
        color: Tokens.textMain
        font.pixelSize: Tokens.fontS
        font.family: Tokens.fontFamily
        selectByMouse: true
        leftPadding: 14
        rightPadding: 14
        implicitHeight: 44
        background: Rectangle {
            radius: Tokens.radiusM
            color: parent.activeFocus ? Tokens.surface3 : Tokens.surface2
            border.width: parent.activeFocus ? 2 : 1
            border.color: parent.activeFocus ? Tokens.focusRing : Tokens.stroke
            Behavior on border.color { ColorAnimation { duration: Tokens.durFast } }
        }
    }

    // setting-row（对齐参考 .setting-row）：label + desc 左，控件右
    component SettingRow: Item {
        id: row
        property string label: ""
        property string desc: ""
        property bool showTopLine: true
        default property alias control: controlArea.data

        width: parent.width
        implicitHeight: Math.max(labelCol.height, controlArea.childrenRect.height) + 24

        Rectangle {
            anchors.top: parent.top
            width: parent.width
            height: 1
            color: "#0DFFFFFF"
            visible: row.showTopLine
        }

        Column {
            id: labelCol
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(150, row.width - controlArea.childrenRect.width - 24)
            spacing: 3
            Text {
                width: parent.width
                text: row.label
                color: Tokens.textMain
                font.pixelSize: 14
                font.weight: Font.DemiBold
                font.family: Tokens.fontFamily
            }
            Text {
                width: parent.width
                visible: row.desc.length > 0
                text: row.desc
                color: Tokens.textFaint
                font.pixelSize: Tokens.fontXS
                font.family: Tokens.fontFamily
                wrapMode: Text.Wrap
            }
        }

        Item {
            id: controlArea
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: childrenRect.width
            height: childrenRect.height
        }
    }

    // settings 卡片（对齐参考 .settings-card）
    component SettingsCard: Rectangle {
        id: card
        property string title: ""
        default property alias content: cardCol.data

        width: page.cardWidth
        radius: Tokens.radiusXL
        border.width: 1
        border.color: Tokens.stroke
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#16FFFFFF" }
            GradientStop { position: 1.0; color: "#09FFFFFF" }
        }
        implicitHeight: cardCol.implicitHeight + 52

        Column {
            id: cardCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 26
            spacing: 0

            Text {
                text: card.title
                color: Tokens.textMain
                font.pixelSize: Tokens.fontM
                font.weight: Font.Bold
                font.family: Tokens.fontFamily
                bottomPadding: 14
            }
        }
    }

    // ---------------- 主体 ----------------
    ScrollView {
        id: scroller
        anchors.fill: parent
        anchors.topMargin: 10
        clip: true

        Item {
            width: scroller.availableWidth - 16
            implicitHeight: mainCol.implicitHeight + 120
            onWidthChanged: page.gridWidth = width
            Component.onCompleted: page.gridWidth = width

            Column {
                id: mainCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.leftMargin: Tokens.padPage - 8
                anchors.rightMargin: Tokens.padPage - 8
                spacing: 20

                // ---- 标题行 ----
                Item {
                    width: parent.width
                    height: 54

                    Text {
                        anchors.left: parent.left
                        anchors.bottom: parent.bottom
                        text: "设置"
                        color: Tokens.textMain
                        font.pixelSize: Tokens.fontTitle
                        font.weight: Font.ExtraBold
                        font.family: Tokens.fontFamily
                    }

                    Row {
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 4
                        spacing: 12

                        TVButton {
                            text: "保存设置"
                            icon: "\u2713"
                            primary: true
                            onClicked: page.save()
                        }
                        TVButton {
                            text: "重新载入"
                            icon: "\u21BB"
                            onClicked: page.load()
                        }
                    }
                }

                Flow {
                    width: parent.width
                    spacing: 18

                    // ============ 常规 ============
                    SettingsCard {
                        title: "常规"

                        SettingRow {
                            showTopLine: false
                            label: "下载目录"
                            desc: "文件保存的根目录"
                            Row {
                                spacing: 10
                                TF {
                                    id: dirField
                                    width: 320
                                    text: page.downloadDir
                                    onTextEdited: page.downloadDir = text
                                }
                                TVButton {
                                    compact: true
                                    text: "选择…"
                                    onClicked: {
                                        var picked = Bridge.chooseFolder(page.downloadDir)
                                        if (picked.length > 0) {
                                            page.downloadDir = picked
                                            dirField.text = picked
                                        }
                                    }
                                }
                            }
                        }

                        SettingRow {
                            label: "同时下载任务数"
                            desc: "1 - 8，建议按带宽调整"
                            Row {
                                spacing: 12
                                Slider {
                                    id: concSlider
                                    width: 220
                                    from: 1
                                    to: 8
                                    stepSize: 1
                                    value: page.concurrency
                                    onValueChanged: page.concurrency = Math.round(value)
                                }
                                Text {
                                    width: 26
                                    text: page.concurrency
                                    color: Tokens.textMain
                                    font.pixelSize: Tokens.fontM
                                    font.weight: Font.Bold
                                    font.family: Tokens.fontFamily
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                        }

                        SettingRow {
                            label: "单文件重试次数"
                            desc: "失败后的自动重试上限"
                            Row {
                                spacing: 12
                                Slider {
                                    width: 220
                                    from: 0
                                    to: 10
                                    stepSize: 1
                                    value: page.retries
                                    onValueChanged: page.retries = Math.round(value)
                                }
                                Text {
                                    width: 26
                                    text: page.retries
                                    color: Tokens.textMain
                                    font.pixelSize: Tokens.fontM
                                    font.weight: Font.Bold
                                    font.family: Tokens.fontFamily
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                        }

                        SettingRow {
                            label: "批量解析上限"
                            desc: "作者主页一次解析的作品数上限"
                            TF {
                                width: 150
                                text: String(page.batchLimit)
                                validator: IntValidator { bottom: 1; top: 5000 }
                                onTextEdited: page.batchLimit = Math.max(1, parseInt(text) || 500)
                            }
                        }

                        SettingRow {
                            label: "目录模板"
                            desc: "支持变量，见下方说明"
                            TF {
                                width: 320
                                text: page.folderTemplate
                                onTextEdited: page.folderTemplate = text
                            }
                        }

                        SettingRow {
                            label: "文件名模板"
                            TF {
                                width: 320
                                text: page.filenameTemplate
                                onTextEdited: page.filenameTemplate = text
                            }
                        }

                        SettingRow {
                            label: "模板变量"
                            desc: "{site} 站点 · {author} 作者 · {work_id} 作品 ID · {title} 标题 · {index} 序号 · {filename} 原文件名"
                        }

                        SettingRow {
                            label: "ugoira 动图转 MP4"
                            desc: "需要系统安装 ffmpeg"
                            Toggle {
                                checked: page.convertUgoira
                                onToggled: page.convertUgoira = checked
                            }
                        }

                        // YouTube 默认下载选项（模式 / 画质 / 音频质量 / 容器）
                        Column {
                            width: parent.width
                            topPadding: 24
                            spacing: 14

                            Column {
                                width: parent.width
                                spacing: 4

                                Text {
                                    text: "YouTube 默认选项"
                                    color: Tokens.textMain
                                    font.pixelSize: Tokens.fontS
                                    font.family: Tokens.fontFamily
                                }
                                Text {
                                    width: parent.width
                                    text: "画质/容器用于视频模式，音质/输出用于仅音频模式；添加页可针对单次下载调整"
                                    color: Tokens.textDim
                                    font.pixelSize: 12
                                    font.family: Tokens.fontFamily
                                    wrapMode: Text.Wrap
                                }
                            }

                            YoutubeOptionsPanel {
                                id: ytPanel
                            }
                        }
                    }

                    // ============ 网络 ============
                    SettingsCard {
                        title: "网络"

                        SettingRow {
                            showTopLine: false
                            label: "代理"
                            desc: "HTTP / SOCKS5，留空不使用"
                            TF {
                                width: 320
                                text: page.proxy
                                placeholderText: "http://127.0.0.1:7890"
                                onTextEdited: page.proxy = text
                            }
                        }

                        SettingRow {
                            label: "FurAffinity 请求间隔"
                            desc: "0 - 5 秒，防风控建议 ≥ 1 秒"
                            Row {
                                spacing: 12
                                Slider {
                                    width: 220
                                    from: 0
                                    to: 5
                                    stepSize: 0.5
                                    value: page.faInterval
                                    onValueChanged: page.faInterval = value
                                }
                                Text {
                                    width: 34
                                    text: page.faInterval.toFixed(1)
                                    color: Tokens.textMain
                                    font.pixelSize: Tokens.fontM
                                    font.weight: Font.Bold
                                    font.family: Tokens.fontFamily
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                        }
                    }

                    // ============ 登录凭证 ============
                    SettingsCard {
                        title: "登录凭证（Cookie）"
                        width: parent.width

                        Column {
                            width: parent.width
                            spacing: 14
                            topPadding: 2

                            Row {
                                spacing: 8

                                Repeater {
                                    model: page.cookieSites
                                    delegate: TagChip {
                                        required property var modelData
                                        text: {
                                            var n = page.cookieCounts[modelData.key] || 0
                                            return modelData.label + (n > 0 ? " · " + n : "")
                                        }
                                        selected: page.cookieSite === modelData.key
                                        dotColor: (page.cookieCounts[modelData.key] || 0) > 0
                                                 ? Tokens.success : "transparent"
                                        KeyNavigation.down: cookieArea
                                        onClicked: {
                                            page.cookieSite = modelData.key
                                            page.cookieText = Bridge.cookiesRaw(modelData.key)
                                            cookieArea.text = page.cookieText
                                        }
                                    }
                                }
                            }

                            Text {
                                width: parent.width
                                text: {
                                    for (var i = 0; i < page.cookieSites.length; i++) {
                                        if (page.cookieSites[i].key === page.cookieSite)
                                            return "提示: " + page.cookieSites[i].hint +
                                                   "  —  粘贴 key=value（每行一条或分号分隔），或导入浏览器导出的 cookies.txt"
                                    }
                                    return ""
                                }
                                color: Tokens.textFaint
                                font.pixelSize: Tokens.fontXS
                                font.family: Tokens.fontFamily
                                wrapMode: Text.Wrap
                            }

                            Rectangle {
                                width: parent.width
                                height: 150
                                radius: Tokens.radiusM
                                color: Qt.rgba(0, 0, 0, 0.45)
                                border.width: 1
                                border.color: cookieArea.activeFocus ? Tokens.focusRing : Tokens.stroke
                                Behavior on border.color { ColorAnimation { duration: Tokens.durFast } }

                                ScrollView {
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    clip: true

                                    TextArea {
                                        id: cookieArea
                                        color: Tokens.textMain
                                        font.pixelSize: Tokens.fontXS
                                        font.family: Tokens.monoFamily
                                        wrapMode: TextArea.WrapAnywhere
                                        selectByMouse: true
                                        placeholderText: "在此粘贴 Cookie，例如：\nPHPSESSID=xxxxx\n或\nFANBOXSESSID=xxxxx; p_ab_id=5"
                                        onTextChanged: page.cookieText = text
                                        Component.onCompleted: text = page.cookieText
                                        background: Item {}
                                    }
                                }
                            }

                            Row {
                                spacing: 12

                                TVButton {
                                    compact: true
                                    primary: true
                                    text: "保存粘贴内容"
                                    onClicked: {
                                        var count = Bridge.cookiesSaveSimple(page.cookieSite, cookieArea.text)
                                        if (count > 0) {
                                            page.cookieText = Bridge.cookiesRaw(page.cookieSite)
                                            cookieArea.text = page.cookieText
                                            page.load()
                                        }
                                    }
                                }
                                TVButton {
                                    compact: true
                                    text: "从文件导入…"
                                    onClicked: {
                                        var msg = Bridge.cookiesImport(page.cookieSite)
                                        if (msg.length > 0) {
                                            page.cookieText = Bridge.cookiesRaw(page.cookieSite)
                                            cookieArea.text = page.cookieText
                                            page.load()
                                        }
                                    }
                                }
                                TVButton {
                                    compact: true
                                    text: "清除该站点"
                                    destructive: true
                                    onClicked: {
                                        Bridge.cookiesClear(page.cookieSite)
                                        page.cookieText = ""
                                        cookieArea.text = ""
                                        page.load()
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
