.pragma library

var bg0 = "#070910"
var bg1 = "#0B0E18"
var card = "#131826"
var cardHi = "#1B2235"
var stroke = "#24FFFFFF"
var strokeHi = "#47FFFFFF"
var text = "#F5F7FF"
var sub = "#A6AEC4"
var muted = "#6E7891"
var violet = "#8B5CF6"
var violetLight = "#A78BFA"
var violetDeep = "#6D4AE8"
var cyan = "#22D3EE"
var cyanLight = "#67E8F9"
var cyanDeep = "#0EA5C4"
var green = "#34D399"
var greenDeep = "#10B981"
var amber = "#FBBF24"
var red = "#FB7185"
var blue = "#60A5FA"

function alpha(hex, a) {
    // hex is "#RRGGBB"; returns "#AARRGGBB" for Qt colors
    var h = hex.replace("#", "")
    var aa = Math.round(Math.max(0, Math.min(1, a)) * 255).toString(16).padStart(2, "0")
    return "#" + aa + h
}

function presetName(id) {
    if (id === "competitive") return "Competitive"
    if (id === "balanced") return "Balanced"
    if (id === "cinematic") return "Cinematic"
    return ""
}

function launcherColor(launcher) {
    // A restrained, single-family accent treatment for launcher identity.
    if (launcher === "heroic") return violetLight
    if (launcher === "lutris") return "#C4B5FD"
    if (launcher === "steam") return cyan
    return "#93C5FD"
}

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v))
}
