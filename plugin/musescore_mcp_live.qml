import QtQuick 2.9
import MuseScore 3.0

// MuseScore MCP live bridge. Start it once per MuseScore session (menu Plug-ins). It polls the local MCP
// server (127.0.0.1:8765 by default) for commands, runs them on the open score and posts the result back.
MuseScore {
    version: "0.1"
    title: "MuseScore MCP Live"
    description: "Lets the MuseScore MCP server read and edit the open score. Polls 127.0.0.1 only."
    categoryCode: "composing-arranging-tools"
    pluginType: "dock"
    dockArea: "left"
    requiresScore: false

    property string base: "http://127.0.0.1:8765"
    property int polls: 0
    property string status: "waiting"
    property int ticksPerQuarter: 480

    function http(method, path, body) {
        var x = new XMLHttpRequest()
        x.open(method, base + path, false)
        try {
            if (method === "POST") { x.setRequestHeader("Content-Type", "application/json"); x.send(body) } else { x.send() }
            return x.status === 200 ? x.responseText : null
        } catch (e) { return null }
    }

    function fraction(name, dots) {
        var d = { "whole": 1, "half": 2, "quarter": 4, "eighth": 8, "16th": 16, "32nd": 32 }[name]
        if (!d) throw "unknown duration " + name
        var n = 1, m = d
        if (dots === 1) { n = 3; m = d * 2 } else if (dots === 2) { n = 7; m = d * 4 }
        return { n: n, d: m, ticks: ticksPerQuarter * 4 * n / m }
    }

    function measureAt(index) {
        var m = curScore.firstMeasure, i = 1
        while (m && i < index) { m = m.nextMeasure; i++ }
        return m
    }

    function opInfo() {
        return { api: mscoreVersion, score: curScore ? curScore.scoreName : null, measures: curScore ? curScore.nmeasures : 0,
                 staves: curScore ? curScore.nstaves : 0 }
    }

    function opRead(a) {
        if (!curScore) throw "no score open"
        var from = a.measure_from || 1, to = a.measure_to || curScore.nmeasures
        var staff = (a.staff || 1) - 1, voice = (a.voice || 1) - 1, track = staff * 4 + voice
        var out = [], m = measureAt(from), index = from
        while (m && index <= to) {
            var start = m.firstSegment.tick
            var end = m.nextMeasure ? m.nextMeasure.firstSegment.tick : 2147483647
            for (var seg = m.firstSegment; seg && seg.tick < end; seg = seg.next) {
                var e = seg.elementAt(track)
                if (!e) continue
                if (e.type === Element.CHORD) {
                    var pitches = []
                    for (var i = 0; i < e.notes.length; i++) pitches.push(e.notes[i].pitch)
                    var item = { measure: index, beat: (seg.tick - start) / ticksPerQuarter, type: "chord", pitches: pitches,
                                 ticks: e.duration.ticks }
                    if (e.lyrics && e.lyrics.length > 0) {
                        item.lyrics = []
                        for (var l = 0; l < e.lyrics.length; l++) item.lyrics.push({ verse: e.lyrics[l].verse + 1, text: e.lyrics[l].text })
                    }
                    var symbols = []
                    for (var s = 0; s < seg.annotations.length; s++)
                        if (seg.annotations[s].type === Element.HARMONY && seg.annotations[s].track === track) symbols.push(seg.annotations[s].text)
                    if (symbols.length > 0) item.chord_symbols = symbols
                    out.push(item)
                } else if (e.type === Element.REST) {
                    out.push({ measure: index, beat: (seg.tick - start) / ticksPerQuarter, type: "rest", ticks: e.duration.ticks })
                }
            }
            m = m.nextMeasure; index++
        }
        return { events: out }
    }

    function opWrite(a) {
        if (!curScore) throw "no score open"
        var m = measureAt(a.measure)
        if (!m) throw "measure " + a.measure + " does not exist"
        var length = 0
        for (var k = 0; k < a.events.length; k++) length += fraction(a.events[k].duration, a.events[k].dots || 0).ticks
        var cap = m.timesigActual ? ticksPerQuarter * 4 * m.timesigActual.numerator / m.timesigActual.denominator : -1
        if (cap > 0 && length > cap) throw "events last " + length / ticksPerQuarter + " quarters, the measure only " + cap / ticksPerQuarter
        var cursor = curScore.newCursor()
        cursor.staffIdx = (a.staff || 1) - 1
        cursor.voice = (a.voice || 1) - 1
        cursor.rewindToTick(m.firstSegment.tick)
        curScore.startCmd()
        try {
            for (var i = 0; i < a.events.length; i++) {
                var ev = a.events[i], f = fraction(ev.duration, ev.dots || 0)
                cursor.setDuration(f.n, f.d)
                if (ev.rest || !ev.pitches || ev.pitches.length === 0) cursor.addRest()
                else {
                    cursor.addNote(ev.pitches[0], false)
                    // addNote advances the cursor; chord notes need the cursor back on the same tick
                    for (var p = 1; p < ev.pitches.length; p++) { cursor.prev(); cursor.addNote(ev.pitches[p], true) }
                }
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { written: a.events.length, ticks: length }
    }

    function measureRange(index) {
        var m = measureAt(index)
        if (!m) throw "measure " + index + " does not exist"
        return { m: m, start: m.firstSegment.tick, end: m.nextMeasure ? m.nextMeasure.firstSegment.tick : 2147483647 }
    }

    function opLyrics(a) {
        if (!curScore) throw "no score open"
        var r = measureRange(a.measure)
        var cursor = curScore.newCursor()
        cursor.staffIdx = (a.staff || 1) - 1
        cursor.voice = (a.voice || 1) - 1
        cursor.rewindToTick(r.start)
        var used = 0, i = 0
        curScore.startCmd()
        try {
            while (cursor.segment && cursor.tick < r.end && i < a.syllables.length) {
                if (cursor.element && cursor.element.type === Element.CHORD) {
                    var s = a.syllables[i++]
                    if (s !== "") {
                        var lyric = newElement(Element.LYRICS)
                        lyric.text = s
                        lyric.verse = (a.verse || 1) - 1
                        cursor.add(lyric)
                        used++
                    }
                }
                cursor.next()
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { set: used, unused_syllables: a.syllables.length - i }
    }

    function opChords(a) {
        if (!curScore) throw "no score open"
        var r = measureRange(a.measure)
        var cursor = curScore.newCursor()
        cursor.staffIdx = (a.staff || 1) - 1
        cursor.voice = 0
        curScore.startCmd()
        try {
            for (var i = 0; i < a.symbols.length; i++) {
                var want = r.start + Math.round(a.symbols[i].beat * ticksPerQuarter)
                cursor.rewindToTick(want)
                // rewindToTick snaps to the next segment when nothing starts at 'want': require an exact hit
                if (!cursor.segment || cursor.tick !== want || cursor.tick >= r.end) throw "no note or rest starts at beat " + a.symbols[i].beat
                var h = newElement(Element.HARMONY)
                // Order matters: setting the text BEFORE cursor.add() crashed MuseScore 4.6.5; add first, then set the text.
                cursor.add(h)
                h.text = a.symbols[i].text
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { set: a.symbols.length }
    }

    function opKey(a) {
        if (!curScore) throw "no score open"
        var r = measureRange(a.measure)
        var cursor = curScore.newCursor()
        cursor.staffIdx = 0
        cursor.rewindToTick(r.start)
        curScore.startCmd()
        try {
            var k = newElement(Element.KEYSIG)
            k.key = a.fifths
            cursor.add(k)
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { fifths: a.fifths, measure: a.measure }
    }

    // Free-form script (toolset 'script' only: the server never sends this operation otherwise).
    // The code is the BODY of a function; it can use curScore, cmd(), Element, ... and may return a JSON-serializable value.
    // Changes must be wrapped in curScore.startCmd() ... curScore.endCmd() by the script itself.
    function runScript(scriptSource) {
        var value = (new Function("curScore", "cmd", "Element", "mscoreVersion", "newElement", scriptSource))(curScore, cmd, Element, mscoreVersion, newElement)
        return { value: value === undefined ? null : value }
    }

    function run(op, args) {
        if (op === "info") return opInfo()
        if (op === "read") return opRead(args)
        if (op === "write") return opWrite(args)
        if (op === "lyrics") return opLyrics(args)
        if (op === "chords") return opChords(args)
        if (op === "key") return opKey(args)
        if (op === "script") return runScript(args.code)
        if (op === "undo") { cmd("undo"); return { undone: true } }
        throw "unknown operation " + op
    }

    Timer {
        interval: 500; running: true; repeat: true
        onTriggered: {
            polls++
            var raw = http("POST", "/poll", JSON.stringify({ api: mscoreVersion, score: curScore ? curScore.scoreName : null, polls: polls }))
            if (raw === null) { status = "server not reachable"; interval = 5000; return }
            interval = 500
            status = "connected"
            if (raw === "" || raw === "{}") return
            var command = JSON.parse(raw), reply
            try { reply = { id: command.id, ok: true, data: run(command.op, command.args || {}) } }
            catch (e) { reply = { id: command.id, ok: false, error: String(e) } }
            http("POST", "/result", JSON.stringify(reply))
        }
    }

    Rectangle { width: 200; height: 40; color: "#335"; Text { anchors.centerIn: parent; color: "white"; text: "MCP: " + status } }
}
