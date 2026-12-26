import QtQuick
import theme

// 横向进度条（对齐参考 .progress-track / .progress-fill）
// 默认蓝色渐变；设 useGreen 变体可用（如已完成态）
Item {
    id: bar

    property real value: 0.0          // 0 - 1
    property color fromColor: Tokens.accentLight
    property color toColor: Tokens.accent
    property real thickness: 6

    implicitHeight: thickness

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: "#1AFFFFFF"

        Rectangle {
            width: parent.width * Math.max(0, Math.min(1, bar.value))
            height: parent.height
            radius: parent.radius
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: bar.fromColor }
                GradientStop { position: 1.0; color: bar.toColor }
            }
            Behavior on width {
                NumberAnimation {
                    duration: 500
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.easeOutBezier
                }
            }
        }
    }
}
