import QtQuick
import theme

// 状态徽章（对齐参考 .chip 彩色变体）：圆点 + 12px 文字 + 彩色半透明底
Item {
    id: statusChip

    property string text: ""
    property string variant: "gray"   // green / red / orange / blue / purple / gray

    readonly property color variantColor: {
        if (variant === "green") return Tokens.success
        if (variant === "red") return Tokens.danger
        if (variant === "orange") return Tokens.warn
        if (variant === "blue") return Tokens.accent
        if (variant === "purple") return Tokens.purple
        return Tokens.textDim
    }
    readonly property color variantTextColor: {
        if (variant === "red") return Tokens.dangerText
        if (variant === "blue") return "#6CB4FF"
        return variantColor
    }

    implicitWidth: row.implicitWidth + 24
    implicitHeight: 26

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: Qt.rgba(statusChip.variantColor.r, statusChip.variantColor.g,
                       statusChip.variantColor.b, variant === "gray" ? 0.06 : 0.12)
        border.width: 1
        border.color: Qt.rgba(statusChip.variantColor.r, statusChip.variantColor.g,
                              statusChip.variantColor.b, variant === "gray" ? 0.16 : 0.25)

        Row {
            id: row
            anchors.centerIn: parent
            spacing: 6
            Rectangle {
                width: 7
                height: 7
                radius: 4
                color: statusChip.variantTextColor
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: statusChip.text
                anchors.verticalCenter: parent.verticalCenter
                color: statusChip.variantTextColor
                font.pixelSize: Tokens.fontXS
                font.weight: Font.DemiBold
                font.family: Tokens.fontFamily
            }
        }
    }
}
