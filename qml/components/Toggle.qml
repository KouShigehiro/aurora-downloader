import QtQuick
import theme

// iOS 风格开关（对齐参考 .switch）：50x30，开 = 绿色，圆点弹性滑动
Item {
    id: toggle

    property bool checked: false
    signal toggled()

    implicitWidth: 50
    implicitHeight: 30
    activeFocusOnTab: true
    scale: activeFocus ? 1.06 : 1.0

    Behavior on scale {
        NumberAnimation {
            duration: Tokens.durNorm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Tokens.springBezier
        }
    }

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: toggle.checked ? Tokens.success : Tokens.surface3
        Behavior on color { ColorAnimation { duration: Tokens.durFast } }

        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: "transparent"
            border.width: 1.5
            border.color: Tokens.focusRing
            opacity: toggle.activeFocus ? 1.0 : 0.0
            Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
        }

        Rectangle {
            id: knob
            y: 3
            width: 24
            height: 24
            radius: 12
            color: "#FFFFFF"
            x: toggle.checked ? parent.width - width - 3 : 3

            Behavior on x {
                NumberAnimation {
                    duration: 260
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Tokens.springBezier
                }
            }
        }
    }

    function toggle() {
        toggle.checked = !toggle.checked
        toggle.toggled()
    }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            toggle.forceActiveFocus()
            toggle.toggle()
        }
    }

    Keys.onReturnPressed: toggle.toggle()
    Keys.onEnterPressed: toggle.toggle()
    Keys.onSpacePressed: toggle.toggle()
}
