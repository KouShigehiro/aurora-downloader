import QtQuick
import QtQuick.Effects

// 毛玻璃背景：对 source 做一次性快照 + MultiEffect 模糊 + 暗色遮罩
Item {
    id: glass

    property Item source: null
    property real blur: 1.0
    property real dim: 0.52
    property bool ready: false

    ShaderEffectSource {
        id: snapshot
        anchors.fill: parent
        sourceItem: glass.source
        live: false
        hideSource: false
        recursive: true
        visible: glass.source !== null
    }

    MultiEffect {
        anchors.fill: parent
        visible: snapshot.visible
        source: snapshot
        blurEnabled: true
        blur: glass.blur
        blurMax: 64
        saturation: -0.18
        brightness: -0.06
    }

    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(0, 0, 0, glass.dim)
    }

    // 供外部在浮层打开后触发快照刷新
    function refresh() {
        if (glass.source !== null)
            snapshot.scheduleUpdate()
    }
}
