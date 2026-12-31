import QtQuick

Item {
    id: root
    property var values: []
    property color lineColor: "#22D3EE"
    property color fillColor: "#3322D3EE"
    property real maxValue: 100
    property real minValue: 0
    property bool autoScale: false
    property int maxSamples: 90
    property real lineWidth: 2.0
    property bool showGrid: true

    onValuesChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()
    onLineColorChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            var ctx = getContext("2d")
            var w = width, h = height
            ctx.clearRect(0, 0, w, h)
            if (w < 8 || h < 8) return

            var vals = root.values || []
            var n = Math.min(vals.length, root.maxSamples)
            var start = vals.length - n

            // Grid
            if (root.showGrid) {
                ctx.strokeStyle = "rgba(255,255,255,0.055)"
                ctx.lineWidth = 1
                for (var g = 1; g <= 3; ++g) {
                    var gy = Math.round(h * g / 4) + 0.5
                    ctx.beginPath()
                    ctx.moveTo(0, gy)
                    ctx.lineTo(w, gy)
                    ctx.stroke()
                }
            }

            // Determine scale
            var lo = root.minValue
            var hi = root.maxValue
            if (root.autoScale) {
                var found = false
                var mn = Infinity, mx = -Infinity
                for (var i = 0; i < n; ++i) {
                    var v = vals[start + i]
                    if (v === null || v === undefined || isNaN(v)) continue
                    found = true
                    if (v < mn) mn = v
                    if (v > mx) mx = v
                }
                if (found) {
                    lo = Math.min(0, mn)
                    hi = Math.max(mx * 1.15, mn + 1)
                    if (hi - lo < 5) hi = lo + 5
                } else {
                    lo = 0; hi = 100
                }
            }
            var span = Math.max(0.0001, hi - lo)

            var stepX = w / Math.max(1, n - 1)
            var xOffset = n < root.maxSamples ? w - stepX * (n - 1) : 0
            var pts = []
            for (var k = 0; k < n; ++k) {
                var val = vals[start + k]
                if (val === null || val === undefined || isNaN(val)) {
                    pts.push(null)
                } else {
                    var y = h - Math.max(0, Math.min(1, (val - lo) / span)) * (h - 3) - 1.5
                    pts.push([xOffset + k * stepX, y])
                }
            }

            // Split into contiguous segments
            var segs = []
            var cur = []
            for (var p = 0; p < pts.length; ++p) {
                if (pts[p] === null) {
                    if (cur.length > 0) { segs.push(cur); cur = [] }
                } else {
                    cur.push(pts[p])
                }
            }
            if (cur.length > 0) segs.push(cur)
            if (segs.length === 0) return

            // Fill under each segment
            for (var s = 0; s < segs.length; ++s) {
                var seg = segs[s]
                if (seg.length < 2) continue
                ctx.beginPath()
                ctx.moveTo(seg[0][0], h)
                ctx.lineTo(seg[0][0], seg[0][1])
                for (var q = 1; q < seg.length; ++q) {
                    var prev = seg[q - 1], now = seg[q]
                    var mx = (prev[0] + now[0]) / 2
                    ctx.bezierCurveTo(mx, prev[1], mx, now[1], now[0], now[1])
                }
                ctx.lineTo(seg[seg.length - 1][0], h)
                ctx.closePath()
                var grad = ctx.createLinearGradient(0, 0, 0, h)
                grad.addColorStop(0.0, root.fillColor)
                grad.addColorStop(1.0, "rgba(0,0,0,0)")
                ctx.fillStyle = grad
                ctx.fill()
            }

            // Stroke lines
            ctx.lineWidth = root.lineWidth
            ctx.lineJoin = "round"
            ctx.lineCap = "round"
            ctx.strokeStyle = root.lineColor
            for (var s2 = 0; s2 < segs.length; ++s2) {
                var sg = segs[s2]
                ctx.beginPath()
                ctx.moveTo(sg[0][0], sg[0][1])
                if (sg.length === 1) {
                    ctx.lineTo(sg[0][0] + 0.5, sg[0][1])
                } else {
                    for (var j = 1; j < sg.length; ++j) {
                        var a = sg[j - 1], b = sg[j]
                        var cxm = (a[0] + b[0]) / 2
                        ctx.bezierCurveTo(cxm, a[1], cxm, b[1], b[0], b[1])
                    }
                }
                ctx.stroke()
            }

            // Leading dot
            var lastSeg = segs[segs.length - 1]
            if (lastSeg && lastSeg.length > 0) {
                var lp = lastSeg[lastSeg.length - 1]
                ctx.beginPath()
                ctx.arc(lp[0], lp[1], 3.0, 0, Math.PI * 2)
                ctx.fillStyle = root.lineColor
                ctx.fill()
                ctx.beginPath()
                ctx.arc(lp[0], lp[1], 5.5, 0, Math.PI * 2)
                ctx.fillStyle = Qt.rgba(root.lineColor.r, root.lineColor.g, root.lineColor.b, 0.22)
                ctx.fill()
            }
        }
    }
}
