import QtQuick 2.9
import MuseScore 3.0

MuseScore {
    version: "0.1"
    title: "MCP Spike"
    description: "Spike S2/S3: HTTP reachability and note writing"
    categoryCode: "composing-arranging-tools"
    requiresScore: true

    function report(path, text) {
        var x = new XMLHttpRequest()
        x.open("GET", "http://127.0.0.1:8765/" + path + "?" + encodeURIComponent(text), false)
        try { x.send() } catch (e) { console.log("spike send failed: " + e) }
    }

    onRun: {
        report("hello", "api=" + mscoreVersion + " score=" + (curScore ? curScore.scoreName : "none"))
        try {
            var cursor = curScore.newCursor()
            cursor.rewind(0)
            curScore.startCmd()
            cursor.setDuration(1, 4)
            cursor.addNote(72)
            curScore.endCmd()
            report("note", "added C5")
        } catch (e) {
            report("note", "FAILED " + e)
        }
        quit()
    }
}
