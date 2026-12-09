import QtQuick 2.9
import MuseScore 3.0

MuseScore {
    version: "0.1"
    title: "MCP Poll"
    description: "Spike S4: long-running plugin polling a local server"
    categoryCode: "composing-arranging-tools"
    pluginType: "dock"
    dockArea: "left"
    requiresScore: false

    property int ticks: 0

    function call(path, text) {
        var x = new XMLHttpRequest()
        x.open("GET", "http://127.0.0.1:8766/" + path + "?" + encodeURIComponent(text), false)
        try { x.send(); return x.responseText } catch (e) { return "" }
    }

    function execute(cmd) {
        if (cmd === "addnote" && curScore) {
            var cursor = curScore.newCursor()
            cursor.rewind(0)
            curScore.startCmd()
            cursor.setDuration(1, 4)
            cursor.addNote(74)
            curScore.endCmd()
            return "added D5"
        }
        if (cmd === "info") return "score=" + (curScore ? curScore.scoreName : "none") + " measures=" + (curScore ? curScore.nmeasures : 0)
        return "unknown " + cmd
    }

    Timer {
        interval: 1000; running: true; repeat: true
        onTriggered: {
            ticks++
            var cmd = call("poll", "tick=" + ticks)
            if (cmd !== "" && cmd !== "none") call("result", cmd + " -> " + execute(cmd))
        }
    }

    Rectangle { width: 160; height: 40; color: "#335"; Text { anchors.centerIn: parent; color: "white"; text: "MCP Poll " + ticks } }

    Component.onCompleted: call("started", "api=" + mscoreVersion)
}
