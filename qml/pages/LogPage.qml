import QtQuick
import QtQuick.Controls
import theme
import "../components"

// 日志页（对齐参考 log-box）：42px 标题行 + segmented 级别筛选 + 黑底日志面板
Item {
    id: page

    property Item navTarget: null
    property string levelFilter: ""
    property bool autoScroll: true
    readonly property var levelFilters: [
        { key: "", label: "全部" },
        { key: "INFO", label: "信息" },
        { key: "WARNING", label: "警告" },
        { key: "ERROR", label: "错误" },
        { key: "DEBUG", label: "调试" }
    ]

    Row {
        id: headArea
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: Tokens.padPage
        anchors.topMargin: 10
        spacing: 24

        Text {
            text: "运行日志"
            color: Tokens.textMain
            font.pixelSize: Tokens.fontTitle
            font.weight: Font.ExtraBold
            font.family: Tokens.fontFamily
            anchors.verticalCenter: parent.verticalCenter
        }

        SegmentedControl {
            id: levelSeg
            model: page.levelFilters
            currentKey: page.levelFilter
            keyNavUp: page.navTarget
            keyNavDown: logList
            anchors.verticalCenter: parent.verticalCenter
            onActivated: function (key) {
                page.levelFilter = key
            }
        }

        Item {
            width: parent.width - 640
            height: 1
        }

        TVButton {
            compact: true
            text: "清空"
            anchors.verticalCenter: parent.verticalCenter
            onClicked: LogModel.clear()
        }
        TVButton {
            compact: true
            text: page.autoScroll ? "自动滚动: 开" : "自动滚动: 关"
            anchors.verticalCenter: parent.verticalCenter
            onClicked: page.autoScroll = !page.autoScroll
        }
    }

    // 日志面板（参考 .log-box）
    Rectangle {
        id: logPanel
        anchors.top: headArea.bottom
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: Tokens.padPage
        anchors.topMargin: 22
        anchors.bottomMargin: Tokens.padPage - 16
        radius: Tokens.radiusM
        color: Qt.rgba(0, 0, 0, 0.45)
        border.width: 1
        border.color: Tokens.stroke
        clip: true

        Text {
            anchors.centerIn: parent
            visible: logList.count === 0
            text: "暂无日志"
            color: Tokens.textFaint
            font.pixelSize: Tokens.fontS
            font.family: Tokens.fontFamily
        }

        ListView {
            id: logList
            anchors.fill: parent
            anchors.margins: 16
            clip: true
            spacing: 2
            model: LogModel
            boundsBehavior: Flickable.StopAtBounds
            cacheBuffer: 600
            focus: true

            delegate: Item {
                id: logRow
                width: logList.width
                height: visible ? Math.max(logText.implicitHeight, 20) + 4 : 0

                required property int index
                required property string time
                required property string level
                required property string name
                required property string message

                visible: page.levelFilter === "" || logRow.level === page.levelFilter

                Row {
                    spacing: 12
                    width: parent.width

                    Text {
                        text: logRow.time
                        color: Tokens.textFaint
                        font.pixelSize: Tokens.fontXS
                        font.family: Tokens.monoFamily
                        width: 70
                    }
                    Text {
                        text: logRow.level
                        color: {
                            if (logRow.level === "ERROR" || logRow.level === "CRITICAL")
                                return Tokens.dangerText
                            if (logRow.level === "WARNING")
                                return Tokens.warn
                            if (logRow.level === "DEBUG")
                                return Tokens.textFaint
                            return Tokens.success
                        }
                        font.pixelSize: Tokens.fontXS
                        font.family: Tokens.monoFamily
                        font.weight: Font.DemiBold
                        width: 80
                    }
                    Text {
                        id: logText
                        width: parent.width - 70 - 80 - 24
                        text: logRow.message
                        color: "#B8F5F5F7"
                        font.pixelSize: Tokens.fontXS
                        font.family: Tokens.monoFamily
                        wrapMode: Text.WrapAnywhere
                    }
                }
            }

            onCountChanged: {
                if (page.autoScroll)
                    Qt.callLater(logList.positionViewAtEnd)
            }
        }
    }
}
