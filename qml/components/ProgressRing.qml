import QtQuick
import QtQuick.Shapes
import theme

// 环形进度（详情页）：平滑插值
Item {
    id: ring

    property real progress: 0.0        // 0 - 1
    property color ringColor: Tokens.accent
    property real strokeWidth: 8
    property color trackColor: "#1AFFFFFF"

    property real animatedProgress: 0.0
    Behavior on animatedProgress {
        NumberAnimation {
            duration: 500
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Tokens.easeOutBezier
        }
    }
    onProgressChanged: animatedProgress = Math.max(0, Math.min(1, progress))

    Shape {
        anchors.fill: parent
        antialiasing: true

        ShapePath {
            strokeColor: ring.trackColor
            strokeWidth: ring.strokeWidth
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                centerX: ring.width / 2
                centerY: ring.height / 2
                radiusX: (ring.width - ring.strokeWidth) / 2
                radiusY: (ring.height - ring.strokeWidth) / 2
                startAngle: -90
                sweepAngle: 359.99
            }
        }

        ShapePath {
            strokeColor: ring.ringColor
            strokeWidth: ring.strokeWidth
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                centerX: ring.width / 2
                centerY: ring.height / 2
                radiusX: (ring.width - ring.strokeWidth) / 2
                radiusY: (ring.height - ring.strokeWidth) / 2
                startAngle: -90
                sweepAngle: Math.max(0.01, ring.animatedProgress * 359.99)
            }
            Behavior on strokeColor { ColorAnimation { duration: Tokens.durFast } }
        }
    }

    // 中央内容
    default property alias centerContent: centerArea.data
    Item {
        id: centerArea
        anchors.fill: parent
    }
}
