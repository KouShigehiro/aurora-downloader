import QtQuick
import theme

// YouTube 专用下载选项面板（添加页 / 设置页复用）：
// 模式（视频+音频 / 仅音频）、画质上限、合并容器、音质上限、音频输出格式。
// 用法: YoutubeOptionsPanel { onOptionsChanged: ... }；
//       读取 options 得到选项字典；loadFrom(o) 批量回填。
Item {
    id: panel

    property string mode: "video"        // video | audio
    property int maxHeight: 0            // 画质上限：0=最佳；2160/1440/1080/720/480/360
    property string container: "auto"    // auto | mp4 | mkv
    property int audioAbr: 0             // 0=最佳；192/128
    property string audioFmt: "native"   // native | mp3 | m4a

    // 供页面接入全局键盘导航
    property Item keyNavUp: null
    property Item keyNavDown: null

    // 注：optionsChanged 信号由下方 options 绑定自动生成，无需手动发射
    readonly property var options: ({
        "mode": panel.mode,
        "height": panel.maxHeight,
        "container": panel.container,
        "audio_abr": panel.audioAbr,
        "audio_fmt": panel.audioFmt
    })

    implicitWidth: layout.implicitWidth
    implicitHeight: layout.implicitHeight

    function loadFrom(o) {
        if (!o)
            return
        panel.mode = o.mode === "audio" ? "audio" : "video"
        panel.maxHeight = parseInt(o.height) || 0
        panel.container = (o.container === "mp4" || o.container === "mkv") ? o.container : "auto"
        panel.audioAbr = parseInt(o.audio_abr) || 0
        panel.audioFmt = (o.audio_fmt === "mp3" || o.audio_fmt === "m4a") ? o.audio_fmt : "native"
    }

    function focusFirst() {
        modeSeg.firstItem.forceActiveFocus()
    }

    component OptionLabel: Text {
        width: 64
        anchors.verticalCenter: parent.verticalCenter
        color: Tokens.textDim
        font.pixelSize: 13
        font.family: Tokens.fontFamily
    }

    Column {
        id: layout
        spacing: 14

        // ---- 模式 ----
        Row {
            spacing: 14

            OptionLabel { text: "模式" }

            SegmentedControl {
                id: modeSeg
                model: [
                    { key: "video", label: "视频 + 音频" },
                    { key: "audio", label: "仅音频" }
                ]
                currentKey: panel.mode
                keyNavUp: panel.keyNavUp
                keyNavDown: panel.mode === "video" ? qualitySeg : audioQualitySeg
                onActivated: function (key) {
                    panel.mode = key
                }
            }
        }

        // ---- 画质（视频模式）----
        Row {
            spacing: 14
            visible: panel.mode === "video"
            height: visible ? implicitHeight : 0

            OptionLabel { text: "画质上限" }

            SegmentedControl {
                id: qualitySeg
                model: [
                    { key: "0", label: "最佳" },
                    { key: "2160", label: "2160p" },
                    { key: "1440", label: "1440p" },
                    { key: "1080", label: "1080p" },
                    { key: "720", label: "720p" },
                    { key: "480", label: "480p" },
                    { key: "360", label: "360p" }
                ]
                currentKey: String(panel.maxHeight)
                keyNavUp: modeSeg
                keyNavDown: containerSeg
                onActivated: function (key) {
                    panel.maxHeight = parseInt(key)
                }
            }
        }

        // ---- 合并容器（视频模式）----
        Row {
            spacing: 14
            visible: panel.mode === "video"
            height: visible ? implicitHeight : 0

            OptionLabel { text: "输出容器" }

            SegmentedControl {
                id: containerSeg
                model: [
                    { key: "auto", label: "自动" },
                    { key: "mp4", label: "MP4" },
                    { key: "mkv", label: "MKV" }
                ]
                currentKey: panel.container
                keyNavUp: qualitySeg
                keyNavDown: panel.keyNavDown
                onActivated: function (key) {
                    panel.container = key
                }
            }
        }

        // ---- 音质上限（仅音频）----
        Row {
            spacing: 14
            visible: panel.mode === "audio"
            height: visible ? implicitHeight : 0

            OptionLabel { text: "音质上限" }

            SegmentedControl {
                id: audioQualitySeg
                model: [
                    { key: "0", label: "最佳" },
                    { key: "192", label: "≤192k" },
                    { key: "128", label: "≤128k" }
                ]
                currentKey: String(panel.audioAbr)
                keyNavUp: modeSeg
                keyNavDown: audioFmtSeg
                onActivated: function (key) {
                    panel.audioAbr = parseInt(key)
                }
            }
        }

        // ---- 音频输出（仅音频）----
        Row {
            spacing: 14
            visible: panel.mode === "audio"
            height: visible ? implicitHeight : 0

            OptionLabel { text: "音频输出" }

            SegmentedControl {
                id: audioFmtSeg
                model: [
                    { key: "native", label: "原始音轨" },
                    { key: "mp3", label: "MP3" },
                    { key: "m4a", label: "M4A" }
                ]
                currentKey: panel.audioFmt
                keyNavUp: audioQualitySeg
                keyNavDown: panel.keyNavDown
                onActivated: function (key) {
                    panel.audioFmt = key
                }
            }
        }
    }
}
