import QtQuick
import theme

// 胶囊按钮（对齐参考 .btn）：primary 蓝 / danger 半透明红 / 默认 surface
// 焦点 = 放大 1.06 + 白描边环；禁用 = 42% 透明
Item {
    id: btn

    property string text: ""
    property string icon: ""
    property color accentColor: Tokens.accent
    property bool primary: false
    property bool destructive: false
    property bool compact: false
    property bool large: false
    signal clicked()

    readonly property bool hovered: hoverArea.containsMouse
    readonly property bool lit: hovered || activeFocus

    implicitHeight: large ? 54 : (compact ? 38 : 46)
    implicitWidth: Math.max(compact ? 92 : 130, row.implicitWidth + (large ? 68 : (compact ? 32 : 44)))
    activeFocusOnTab: true
    scale: enabled && activeFocus ? 1.06 : 1.0
    z: activeFocus ? 2 : 1
    opacity: enabled ? 1.0 : 0.42

    Behavior on scale {
        NumberAnimation {
            duration: Tokens.durNorm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Tokens.springBezier
        }
    }
    Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }

    Rectangle {
        id: bg
        anchors.fill: parent
        radius: height / 2
        color: {
            if (btn.destructive)
                return btn.lit ? "#48FF453A" : Tokens.dangerSoft
            if (btn.primary)
                return btn.lit ? "#3395FF" : btn.accentColor
            return btn.lit ? Tokens.surface3 : Tokens.surface2
        }
        border.width: 1
        border.color: btn.destructive ? "#40FF453A" : "transparent"
        Behavior on color { ColorAnimation { duration: Tokens.durFast } }

        // 焦点环（0 0 0 1.5px rgba(255,255,255,0.22)）
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: "transparent"
            border.width: 1.5
            border.color: Tokens.focusRing
            opacity: btn.activeFocus ? 1.0 : 0.0
            Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
        }

        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Text {
                visible: btn.icon.length > 0
                text: btn.icon
                anchors.verticalCenter: parent.verticalCenter
                font.pixelSize: btn.compact ? Tokens.fontS : Tokens.fontM
                font.family: Tokens.fontFamily
                color: textLbl.color
            }
            Text {
                id: textLbl
                text: btn.text
                anchors.verticalCenter: parent.verticalCenter
                font.pixelSize: btn.compact ? 13 : Tokens.fontS
                font.weight: Font.DemiBold
                font.family: Tokens.fontFamily
                color: {
                    if (btn.destructive)
                        return Tokens.dangerText
                    if (btn.primary)
                        return "#FFFFFF"
                    return Tokens.textMain
                }
                Behavior on color { ColorAnimation { duration: Tokens.durFast } }
            }
        }
    }

    MouseArea {
        id: hoverArea
        anchors.fill: parent
        enabled: btn.enabled
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            btn.forceActiveFocus()
            btn.clicked()
        }
    }

    Keys.onReturnPressed: if (enabled) btn.clicked()
    Keys.onEnterPressed: if (enabled) btn.clicked()
    Keys.onSpacePressed: if (enabled) btn.clicked()
}
