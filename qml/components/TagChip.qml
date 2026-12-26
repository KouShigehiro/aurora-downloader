import QtQuick
import theme

// 筛选胶囊（对齐参考 .chip.clickable）：圆点 + 文字
// 选中 = 白 16% 胶囊白字；焦点 = 放大 1.06 + 白描边环
Item {
    id: chip

    property string text: ""
    property string value: ""
    property bool selected: false
    property color dotColor: "transparent"
    signal clicked()

    readonly property bool hovered: hoverArea.containsMouse

    implicitWidth: label.implicitWidth + 28
    implicitHeight: 32
    activeFocusOnTab: true
    scale: activeFocus ? 1.06 : 1.0
    z: activeFocus ? 2 : 1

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
        color: {
            if (chip.selected)
                return Tokens.surface3
            if (chip.hovered || chip.activeFocus)
                return "#17FFFFFF"
            return Tokens.surface2
        }
        border.width: 1
        border.color: (chip.selected || chip.hovered || chip.activeFocus)
                      ? "#40FFFFFF" : Tokens.stroke
        Behavior on color { ColorAnimation { duration: Tokens.durFast } }

        // 焦点环
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: "transparent"
            border.width: 1.5
            border.color: Tokens.focusRing
            opacity: chip.activeFocus ? 1.0 : 0.0
            Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
        }

        Row {
            id: label
            anchors.centerIn: parent
            spacing: 6
            Rectangle {
                visible: chip.dotColor !== "transparent"
                width: 7
                height: 7
                radius: 4
                color: chip.dotColor
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: chip.text
                anchors.verticalCenter: parent.verticalCenter
                font.pixelSize: Tokens.fontXS
                font.weight: Font.DemiBold
                font.family: Tokens.fontFamily
                color: chip.selected || chip.hovered || chip.activeFocus
                       ? Tokens.textMain : Tokens.textDim
                Behavior on color { ColorAnimation { duration: Tokens.durFast } }
            }
        }
    }

    MouseArea {
        id: hoverArea
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            chip.forceActiveFocus()
            chip.clicked()
        }
    }

    Keys.onReturnPressed: chip.clicked()
    Keys.onEnterPressed: chip.clicked()
    Keys.onSpacePressed: chip.clicked()
}
