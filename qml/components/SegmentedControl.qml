import QtQuick
import theme

// 胶囊分段控件（对齐参考 .seg）：容器白 6% + 选中项白 18% 胶囊
// model: [{ key, label }]；currentKey 选中项；activated(key) 通知外部
Item {
    id: seg

    property var model: []
    property string currentKey: ""
    property Item keyNavUp: null
    property Item keyNavDown: null
    signal activated(string key)

    readonly property alias count: segRepeater.count
    readonly property Item firstItem: segRepeater.count > 0 ? segRepeater.itemAt(0) : null

    implicitWidth: row.implicitWidth + 8
    implicitHeight: 40

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: Tokens.surface1
        border.width: 1
        border.color: Tokens.stroke

        Row {
            id: row
            anchors.centerIn: parent
            spacing: 4

            Repeater {
                id: segRepeater
                model: seg.model

                delegate: Item {
                    id: segItem
                    required property var modelData
                    required property int index

                    width: segLabel.implicitWidth + 32
                    height: 32
                    activeFocusOnTab: true
                    anchors.verticalCenter: parent.verticalCenter

                    scale: activeFocus ? 1.07 : 1.0

                    Behavior on scale {
                        NumberAnimation {
                            duration: Tokens.durNorm
                            easing.type: Easing.BezierSpline
                            easing.bezierCurve: Tokens.springBezier
                        }
                    }

                    // 选中胶囊（白 18%）
                    Rectangle {
                        anchors.fill: parent
                        radius: height / 2
                        color: seg.currentKey === segItem.modelData.key ? "#2EFFFFFF" : "transparent"
                        Behavior on color { ColorAnimation { duration: Tokens.durFast } }
                    }

                    // 焦点环
                    Rectangle {
                        anchors.fill: parent
                        radius: height / 2
                        color: "transparent"
                        border.width: 1.5
                        border.color: Tokens.focusRing
                        opacity: segItem.activeFocus ? 1.0 : 0.0
                        Behavior on opacity { NumberAnimation { duration: Tokens.durFast } }
                    }

                    Text {
                        id: segLabel
                        anchors.centerIn: parent
                        text: segItem.modelData.label
                        color: (seg.currentKey === segItem.modelData.key || segItem.activeFocus)
                               ? Tokens.textMain : Tokens.textDim
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        font.family: Tokens.fontFamily
                        Behavior on color { ColorAnimation { duration: Tokens.durFast } }
                    }

                    KeyNavigation.left: segItem.index > 0 ? segRepeater.itemAt(segItem.index - 1) : null
                    KeyNavigation.right: segItem.index < seg.model.length - 1
                                         ? segRepeater.itemAt(segItem.index + 1) : null
                    KeyNavigation.up: seg.keyNavUp
                    KeyNavigation.down: seg.keyNavDown

                    Keys.onReturnPressed: seg.activated(segItem.modelData.key)
                    Keys.onEnterPressed: seg.activated(segItem.modelData.key)
                    Keys.onSpacePressed: seg.activated(segItem.modelData.key)

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            segItem.forceActiveFocus()
                            seg.activated(segItem.modelData.key)
                        }
                    }
                }
            }
        }
    }
}
