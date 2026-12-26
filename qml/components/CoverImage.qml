import QtQuick
import QtQuick.Effects
import theme

// 封面图：异步缩略图缓存 + 圆角遮罩 + 占位图标
Item {
    id: cover

    property string url: ""
    property string site: ""
    property string kind: "image"
    property int fillMode: Image.PreserveAspectCrop
    property real radius: Tokens.radiusL
    property string localPath: ""

    onUrlChanged: refresh()
    Component.onCompleted: refresh()

    function refresh() {
        if (cover.url.length > 0)
            cover.localPath = Thumbnails.get(cover.url, cover.site)
        else
            cover.localPath = ""
    }

    Connections {
        target: Thumbnails
        function onReady(u, path) {
            if (u === cover.url)
                cover.localPath = path
        }
    }

    // 占位底色
    Rectangle {
        anchors.fill: parent
        radius: cover.radius
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#1B1C21" }
            GradientStop { position: 1.0; color: "#101114" }
        }
    }

    // 占位图标（无图时显示）
    Text {
        anchors.centerIn: parent
        visible: cover.localPath.length === 0
        text: cover.kind === "zip" ? "\u25A3" : (cover.kind === "video" ? "\u25B6" : "\u25A1")
        color: Tokens.textFaint
        font.pixelSize: Math.min(cover.width, cover.height) * 0.30
        font.family: Tokens.fontFamily
    }

    // 原图（经 MultiEffect 做圆角遮罩）
    Image {
        id: img
        anchors.fill: parent
        source: cover.localPath
        fillMode: cover.fillMode
        asynchronous: true
        smooth: true
        cache: true
        visible: false
        sourceSize.width: Math.ceil(cover.width * 2)
        sourceSize.height: Math.ceil(cover.height * 2)
    }

    Rectangle {
        id: mask
        anchors.fill: parent
        radius: cover.radius
        color: "black"
        visible: false
        layer.enabled: true
    }

    MultiEffect {
        anchors.fill: parent
        visible: img.status === Image.Ready
        source: img
        maskEnabled: true
        maskSource: mask
        maskThresholdMin: 0.5
        maskSpreadAtMin: 0.5
    }

    // 底部渐变遮罩（卡片标题可读性）
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: parent.height * 0.45
        visible: img.status === Image.Ready
        radius: cover.radius
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#00000000" }
            GradientStop { position: 1.0; color: "#B3000000" }
        }
        layer.enabled: true
    }
}
