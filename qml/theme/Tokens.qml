pragma Singleton
import QtQuick

// Aurora 设计令牌（tvOS 风格，视觉语言对齐 X Media Downloader 设计系统）
// 色板 / 圆角 / 字号 / 动效缓动 / 焦点光晕 统一在此定义
QtObject {
    // ---- 色板 ----
    readonly property color bg0: "#000000"
    readonly property color bg1: "#0A0A0D"
    readonly property color bg2: "#101114"
    readonly property color surface1: "#0FFFFFFF"      // 白 6%
    readonly property color surface2: "#1AFFFFFF"      // 白 10%
    readonly property color surface3: "#29FFFFFF"      // 白 16%
    readonly property color card: "#12FFFFFF"          // 卡片底（渐变基点）
    readonly property color cardUp: "#1AFFFFFF"
    readonly property color panel: "#0DFFFFFF"
    readonly property color stroke: "#14FFFFFF"        // 白 8%
    readonly property color strokeStrong: "#2EFFFFFF"  // 白 18%

    readonly property color textMain: "#F5F5F7"
    readonly property color textDim: "#9EF5F5F7"       // 62%
    readonly property color textFaint: "#5CF5F5F7"     // 36%

    readonly property color accent: "#0A84FF"
    readonly property color accentSoft: "#380A84FF"    // 22%
    readonly property color accentLight: "#59A7FF"
    readonly property color success: "#30D158"
    readonly property color warn: "#FF9F0A"
    readonly property color yellow: "#FFD60A"
    readonly property color danger: "#FF453A"
    readonly property color dangerSoft: "#29FF453A"    // 16%
    readonly property color dangerText: "#FF8A80"
    readonly property color purple: "#BF5AF2"

    // ---- 圆角 ----
    readonly property real radiusXL: 28
    readonly property real radiusL: 22
    readonly property real radiusM: 16
    readonly property real radiusS: 10

    // ---- 字号 ----
    readonly property int fontHero: 40       // hero 大标题
    readonly property int fontTitle: 42      // 页面标题
    readonly property int fontXL: 30
    readonly property int fontL: 22
    readonly property int fontM: 17
    readonly property int fontS: 14
    readonly property int fontXS: 12

    // ---- 间距 ----
    readonly property real padPage: 48
    readonly property real gap: 18
    readonly property real titlebarH: 56

    // ---- 动效 ----
    readonly property int durFast: 180
    readonly property int durNorm: 320
    readonly property int durSlow: 480
    readonly property int easeCurve: Easing.OutCubic
    readonly property var easeOutBezier: [0.22, 1.0, 0.36, 1.0]   // CSS ease-out
    readonly property var springBezier: [0.34, 1.28, 0.46, 1.0]   // CSS spring（微回弹）

    // ---- 焦点 ----
    readonly property color focusRing: "#38FFFFFF"     // 白 22% 描边环
    readonly property color focusGlow: "#17FFFFFF"     // 白 9% 外发光

    // ---- 字体族（Windows 上优先 Segoe UI Variable，回落雅黑）----
    readonly property string fontFamily: "Segoe UI Variable Display"
    readonly property string monoFamily: "Cascadia Mono"
}
