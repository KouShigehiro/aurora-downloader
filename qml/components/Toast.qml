import QtQuick
import theme

// 底部 Toast 通知（对齐参考 .toast）：深灰胶囊 + 彩色圆点、自动消失
Item {
    id: toast

    property string message: ""
    property color dotColor: Tokens.success
    property bool shown: false
    property int durationMs: 2600

    visible: opacity > 0.01
    opacity: 0.0
    anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
    implicitWidth: toastRow.implicitWidth + 44
    implicitHeight: 46
    z: 100

    Behavior on opacity { NumberAnimation { duration: Tokens.durNorm } }
    Behavior on y {
        NumberAnimation {
            duration: Tokens.durNorm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Tokens.springBezier
        }
    }

    function show(text) {
        toast.message = text
        toast.shown = true
        toast.opacity = 1.0
        hideTimer.restart()
    }

    Timer {
        id: hideTimer
        interval: toast.durationMs
        onTriggered: toast.opacity = 0.0
    }

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: Qt.rgba(28 / 255, 28 / 255, 32 / 255, 0.92)
        border.width: 1
        border.color: Tokens.strokeStrong

        Row {
            id: toastRow
            anchors.centerIn: parent
            spacing: 9

            Rectangle {
                width: 7
                height: 7
                radius: 4
                color: toast.dotColor
                anchors.verticalCenter: parent.verticalCenter
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: toast.message
                color: Tokens.textMain
                font.pixelSize: 13
                font.weight: Font.DemiBold
                font.family: Tokens.fontFamily
            }
        }
    }
}
