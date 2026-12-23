// SPDX-License-Identifier: MIT
// Copyright (c) 2026 JakobThiessen. MIT is GPL-compatible, so loading this plugin into MuseScore (GPL-3.0) is fine.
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

    // Asynchronous HTTP: a synchronous request would freeze MuseScore's window while the server is down or slow.
    function httpAsync(method, path, body, done) {
        var x = new XMLHttpRequest()
        x.onreadystatechange = function () {
            if (x.readyState === XMLHttpRequest.DONE) done(x.status === 200 ? x.responseText : null)
        }
        try {
            x.open(method, base + path, true)
            if (method === "POST") { x.setRequestHeader("Content-Type", "application/json"); x.send(body) } else { x.send() }
        } catch (e) { done(null) }
    }

    function durationOf(name, dots) {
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
        var parts = []
        if (curScore) for (var i = 0; i < curScore.parts.length; i++) {
            var p = curScore.parts[i], ch = p.instruments.length > 0 && p.instruments[0].channels.length > 0 ? p.instruments[0].channels[0] : null
            parts.push({ index: i + 1, name: p.partName, instrument: p.instrumentId, first_staff: Math.floor(p.startTrack / 4) + 1, show: p.show,
                         volume: ch ? ch.volume : null, pan: ch ? ch.pan : null })
        }
        return { api: mscoreVersion, score: curScore ? curScore.scoreName : null, measures: curScore ? curScore.nmeasures : 0,
                 staves: curScore ? curScore.nstaves : 0, parts: parts, concert_pitch: curScore ? curScore.style.value("concertPitch") : null }
    }

    function opRead(a) {
        if (!curScore) throw "no score open"
        var from = a.measure_from || 1, to = a.measure_to || curScore.nmeasures
        var staff = (a.staff || 1) - 1, voice = (a.voice || 1) - 1, track = staff * 4 + voice
        var out = [], structure = [], m = measureAt(from), index = from
        while (m && index <= to) {
            var st = {}
            if (m.repeatStart) st.repeat_start = true
            if (m.repeatEnd) { st.repeat_end = true; st.repeat_count = m.repeatCount }
            for (var me = 0; me < m.elements.length; me++) {
                var mt = m.elements[me]
                if (mt.type === Element.MARKER) { if (!st.markers) st.markers = []; st.markers.push(mt.label) }
                if (mt.type === Element.JUMP) { if (!st.jumps) st.jumps = []; st.jumps.push(mt.text) }
            }
            for (var sk in st) { st.measure = index; structure.push(st); break }
            var start = m.firstSegment.tick
            var end = m.nextMeasure ? m.nextMeasure.firstSegment.tick : 2147483647
            for (var seg = m.firstSegment; seg && seg.tick < end; seg = seg.next) {
                var e = seg.elementAt(track)
                if (!e) continue
                if (e.type === Element.CHORD) {
                    var pitches = []
                    for (var i = 0; i < e.notes.length; i++) pitches.push(e.notes[i].pitch)
                    var spell = []
                    for (var sn = 0; sn < e.notes.length; sn++) {
                        var line = e.notes[sn].tpc1 - 14, acc = Math.floor((line + 1) / 7), letter = "FCGDAEB".charAt(((line + 1) % 7 + 7) % 7)
                        var mark = acc > 0 ? (acc === 2 ? "x" : "#") : ""
                        if (acc < 0) mark = acc === -2 ? "bb" : "b"
                        spell.push(letter + mark)
                    }
                    var item = { measure: index, beat: (seg.tick - start) / ticksPerQuarter, type: "chord", pitches: pitches, spelling: spell,
                                 ticks: e.duration.ticks }
                    // transposing instruments: pitches are SOUNDING (concert) pitches; tpc2 is the written spelling
                    var written = [], differs = false
                    for (var wn = 0; wn < e.notes.length; wn++) {
                        var wl = e.notes[wn].tpc2 - 14, wa = Math.floor((wl + 1) / 7), wk = "FCGDAEB".charAt(((wl + 1) % 7 + 7) % 7)
                        var wm = wa > 0 ? (wa === 2 ? "x" : "#") : ""
                        if (wa < 0) wm = wa === -2 ? "bb" : "b"
                        written.push(wk + wm)
                        if (e.notes[wn].tpc2 !== e.notes[wn].tpc1) differs = true
                    }
                    if (differs) item.written_spelling = written
                    var fmt = {}
                    if (e.notes.length > 0 && ("" + e.notes[0].color) !== "#000000") fmt.color = "" + e.notes[0].color
                    if (e.notes.length > 0 && !e.notes[0].visible) fmt.visible = false
                    if (e.notes.length > 0 && e.notes[0].headGroup !== 0) fmt.head_group = e.notes[0].headGroup
                    if (e.stemDirection !== 0) fmt.stem_direction = e.stemDirection
                    for (var fk in fmt) { item.format = fmt; break }
                    var fingers = []
                    for (var fn = 0; fn < e.notes.length; fn++) {
                        var els = e.notes[fn].elements
                        for (var fe = 0; els && fe < els.length; fe++) if (els[fe].type === Element.FINGERING) fingers.push(els[fe].text)
                    }
                    if (fingers.length > 0) item.fingering = fingers
                    if (e.articulations && e.articulations.length > 0) {
                        item.articulations = e.articulations.length
                        var artNames = { staccato: [SymId.articStaccatoAbove, SymId.articStaccatoBelow], accent: [SymId.articAccentAbove, SymId.articAccentBelow],
                                         tenuto: [SymId.articTenutoAbove, SymId.articTenutoBelow], marcato: [SymId.articMarcatoAbove, SymId.articMarcatoBelow],
                                         staccatissimo: [SymId.articStaccatissimoAbove, SymId.articStaccatissimoBelow], up_bow: [SymId.stringsUpBow],
                                         down_bow: [SymId.stringsDownBow], harmonic: [SymId.stringsHarmonic] }
                        var kinds = []
                        for (var ai = 0; ai < e.articulations.length; ai++)
                            for (var an2 in artNames) if (artNames[an2].indexOf(e.articulations[ai].symbol) >= 0) kinds.push(an2)
                        if (kinds.length > 0) item.articulation_kinds = kinds
                    }
                    if (e.tuplet) item.tuplet = { actual: e.tuplet.actualNotes, normal: e.tuplet.normalNotes, start_beat: (e.tuplet.tick - start) / ticksPerQuarter }
                    if (e.lyrics && e.lyrics.length > 0) {
                        item.lyrics = []
                        for (var l = 0; l < e.lyrics.length; l++) item.lyrics.push({ verse: e.lyrics[l].verse + 1, text: e.lyrics[l].text })
                    }
                    var ties = false
                    for (var n = 0; n < e.notes.length; n++) if (e.notes[n].tieForward) ties = true
                    if (ties) item.tie_forward = true
                    var marks = []
                    for (var q = 0; q < seg.annotations.length; q++) {
                        var an = seg.annotations[q]
                        if (an.type !== Element.HARMONY && an.type !== Element.LYRICS) {
                            var mk = { kind: an.name, text: an.text }
                            if (an.type === Element.TEMPO_TEXT && an.tempo) mk.bpm = Math.round(an.tempo * 6000) / 100
                            marks.push(mk)
                        }
                    }
                    if (marks.length > 0) item.markings = marks
                    var symbols = []
                    for (var s = 0; s < seg.annotations.length; s++)
                        if (seg.annotations[s].type === Element.HARMONY && seg.annotations[s].track === track) symbols.push(seg.annotations[s].text)
                    if (symbols.length > 0) item.chord_symbols = symbols
                    out.push(item)
                } else if (e.type === Element.REST) {
                    var rest = { measure: index, beat: (seg.tick - start) / ticksPerQuarter, type: "rest", ticks: e.duration.ticks }
                    if (e.tuplet) rest.tuplet = { actual: e.tuplet.actualNotes, normal: e.tuplet.normalNotes, start_beat: (e.tuplet.tick - start) / ticksPerQuarter }
                    out.push(rest)
                }
            }
            m = m.nextMeasure; index++
        }
        return { events: out, structure: structure }
    }

    // A cursor for voice 2-4 only gets a segment when it is positioned in voice 1 first and switched afterwards
    function voiceCursor(staff, voice, tick) {
        var c = curScore.newCursor()
        c.staffIdx = (staff || 1) - 1
        c.voice = 0
        c.rewindToTick(tick)
        c.voice = (voice || 1) - 1
        return c
    }

    // Notation rules for beams and stems (choral/modern notation, Behind Bars): beams follow the meter and break at every beat group
    // (2/4 2+2, 3/4 2+2+2, 4/4 2+2+2+2 and never across the middle, 2/2 4+4, 6/8 3+3, 9/8 3+3+3, 12/8 3+3+3+3, 5/8 3+2, 7/8 3+2+2), so a lone
    // eighth after an eighth rest keeps its flag; a rest inside a group between two beamed notes lets the beam run on; two voices on one staff
    // get stems up (voice 1) and down (voice 2). Beams never cross barlines (they are per measure). Only the outer beam can run over a rest:
    // MuseScore 4.7 has no API for breaking the inner 16th beam there.
    function groupStart(sig, tick) {
        var num = sig && sig.numerator ? sig.numerator : 4, den = sig && sig.denominator ? sig.denominator : 4
        if (den === 8) {
            if (num % 3 === 0) return tick % 720 === 0
            if (num === 5) return tick === 0 || tick === 720
            if (num === 7) return tick === 0 || tick === 720 || tick === 1200   // 3+2+2 = MuseScore default; 2+2+3 cannot be forced (3 and 4 ignored, defaults cannot be joined)
            return tick % 480 === 0
        }
        if (den === 16) return tick % (num % 3 === 0 ? 360 : 240) === 0
        return tick % (1920 / den) === 0
    }

    function groupOf(sig, tick) {
        var g = tick
        while (g > 0 && !groupStart(sig, g)) g--
        return g
    }

    // voiceOnly >= 0 limits the beam changes to that voice (0-based); reset = every other chord/rest is set to automatic beaming
    function applyNotationRules(m, staffFrom, staffTo, doBeams, doStems, reset, voiceOnly) {
        var sig = m.timesigActual
        var changed = 0
        for (var s = staffFrom; s < staffTo; s++) {
            var lists = []
            for (var v = 0; v < 4; v++) {
                var items = []
                for (var seg = m.firstSegment; seg; seg = seg.nextInMeasure) {
                    var el = seg.elementAt(s * 4 + v)
                    if (el && (el.type === Element.CHORD || el.type === Element.REST)) items.push({ tick: seg.tick - m.firstSegment.tick, cr: el })
                }
                lists.push(items)
            }
            var second = false
            for (var k = 0; k < lists[1].length; k++) if (lists[1][k].cr.type === Element.CHORD) second = true
            for (v = 0; v < 4; v++) {
                var list = lists[v]
                for (var i = 0; i < list.length; i++) {
                    var cr = list[i].cr
                    if (cr.type === Element.CHORD) {
                        if (doBeams && (voiceOnly < 0 || voiceOnly === v)) {
                            // 4.7 numbering (checked live): 0 auto, 1 none, 2 begin. A beamable chord on a beat-group start begins a new beam (breaks the long default group), every other chord stays automatic.
                            var wantBeam = (cr.actualDuration.ticks < 480 && groupStart(sig, list[i].tick)) ? 2 : (reset ? 0 : cr.beamMode)
                            if (cr.beamMode !== wantBeam) { cr.beamMode = wantBeam; changed++ }
                        }
                        if (doStems && v < 2) {
                            var wantStem = second ? (v === 0 ? Direction.UP : Direction.DOWN) : Direction.AUTO
                            if (cr.stemDirection !== wantStem) { cr.stemDirection = wantStem; changed++ }
                        }
                    } else if (doBeams && (voiceOnly < 0 || voiceOnly === v)) {
                        // a rest between two beamed notes of the same group continues the beam
                        var g = groupOf(sig, list[i].tick), before = false, after = false
                        for (var b = i - 1; b >= 0 && groupOf(sig, list[b].tick) === g; b--)
                            if (list[b].cr.type === Element.CHORD) { before = list[b].cr.actualDuration.ticks < 480; break }
                        for (var f = i + 1; f < list.length && groupOf(sig, list[f].tick) === g; f++)
                            if (list[f].cr.type === Element.CHORD) { after = list[f].cr.actualDuration.ticks < 480; break }
                        var wantRest = (before && after && cr.actualDuration.ticks < 480) ? 2 : (reset ? 0 : cr.beamMode)
                        if (cr.beamMode !== wantRest) { cr.beamMode = wantRest; changed++ }
                    }
                }
            }
        }
        return changed
    }

    function opNotationRules(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to || a.measure_from)
        var staffFrom = (a.staff_from || 1) - 1, staffTo = a.staff_to || curScore.nstaves
        var changed = 0
        curScore.startCmd()
        try {
            for (var m = from.m; m; m = m.nextMeasure) {
                changed += applyNotationRules(m, staffFrom, staffTo, a.beams !== false, a.stems !== false, !!a.reset, -1)
                if (m === to.m) break
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { changed: changed, beams: a.beams !== false, stems: a.stems !== false, reset: !!a.reset }
    }

    function opWrite(a) {
        if (!curScore) throw "no score open"
        var m = measureAt(a.measure)
        if (!m) throw "measure " + a.measure + " does not exist"
        var length = 0
        for (var k = 0; k < a.events.length; k++) length += durationOf(a.events[k].duration, a.events[k].dots || 0).ticks
        var cap = m.timesigActual ? ticksPerQuarter * 4 * m.timesigActual.numerator / m.timesigActual.denominator : -1
        if (cap > 0 && length > cap) throw "events last " + length / ticksPerQuarter + " quarters, the measure only " + cap / ticksPerQuarter
        var cursor = voiceCursor(a.staff, a.voice, m.firstSegment.tick)
        curScore.startCmd()
        try {
            for (var i = 0; i < a.events.length; i++) {
                var ev = a.events[i], f = durationOf(ev.duration, ev.dots || 0)
                cursor.setDuration(f.n, f.d)
                if (ev.rest || !ev.pitches || ev.pitches.length === 0) cursor.addRest()
                else {
                    cursor.addNote(ev.pitches[0], false)
                    // addNote advances the cursor; chord notes need the cursor back on the same tick
                    for (var p = 1; p < ev.pitches.length; p++) { cursor.prev(); cursor.addNote(ev.pitches[p], true) }
                }
            }
            if (a.rules !== false) applyNotationRules(m, (a.staff || 1) - 1, (a.staff || 1), true, true, true, (a.voice || 1) - 1)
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
        var cursor = voiceCursor(a.staff, a.voice, r.start)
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
            k.concertKey = a.fifths   // without it concertKey stays invalid (-8) and notes written afterwards are spelled with double flats
            cursor.add(k)
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { fifths: a.fifths, measure: a.measure }
    }

    function exactCursor(measureIndex, beat, staff, voice) {
        var r = measureRange(measureIndex)
        var want = r.start + Math.round(beat * ticksPerQuarter)
        var cursor = voiceCursor(staff, voice, want)
        if (!cursor.segment || cursor.tick !== want || cursor.tick >= r.end) throw "no note or rest starts at measure " + measureIndex + " beat " + beat
        return cursor
    }

    function opTuplet(a) {
        if (!curScore) throw "no score open"
        var cursor = exactCursor(a.measure, a.beat, a.staff, a.voice)
        var base = durationOf(a.base, 0)
        var startTick = cursor.tick
        curScore.startCmd()
        try {
            // the group occupies `normal` notes of the base value, e.g. 3 eighths in the time of 2 (a triplet) = a quarter
            cursor.addTuplet(fraction(a.actual, a.normal), fraction(base.n * a.normal, base.d))
            cursor.rewindToTick(startTick)
            for (var i = 0; i < a.events.length; i++) {
                var ev = a.events[i]
                cursor.setDuration(base.n, base.d)
                if (ev.rest || !ev.pitches || ev.pitches.length === 0) cursor.addRest()
                else {
                    cursor.addNote(ev.pitches[0], false)
                    for (var p = 1; p < ev.pitches.length; p++) { cursor.prev(); cursor.addNote(ev.pitches[p], true) }
                }
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { tuplet: a.actual + ":" + a.normal, notes: a.events.length }
    }

    function opArticulations(a) {
        if (!curScore) throw "no score open"
        var syms = { staccato: SymId.articStaccatoAbove, accent: SymId.articAccentAbove, tenuto: SymId.articTenutoAbove,
                     marcato: SymId.articMarcatoAbove, staccatissimo: SymId.articStaccatissimoAbove, fermata: SymId.fermataAbove,
                     up_bow: SymId.stringsUpBow, down_bow: SymId.stringsDownBow, harmonic: SymId.stringsHarmonic }
        curScore.startCmd()
        try {
            for (var i = 0; i < a.items.length; i++) {
                var it = a.items[i]
                if (syms[it.kind] === undefined) throw "unknown articulation " + it.kind
                var cursor = exactCursor(a.measure, it.beat, a.staff, a.voice)
                if (it.kind === "fermata") {
                    var f = newElement(Element.FERMATA)
                    cursor.add(f)   // add first, then set the symbol
                    f.symbol = syms.fermata
                } else {
                    if (!cursor.element || cursor.element.type !== Element.CHORD) throw "no note at beat " + it.beat + " (articulations need a note)"
                    var art = newElement(Element.ARTICULATION)
                    cursor.add(art)
                    art.symbol = syms[it.kind]
                }
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { added: a.items.length }
    }

    function opClef(a) {
        if (!curScore) throw "no score open"
        var types = { treble: 0, soprano: 8, mezzo_soprano: 9, alto: 10, tenor: 11, bass: 17 }
        if (types[a.clef] === undefined) throw "unknown clef " + a.clef
        var cursor = exactCursor(a.measure, 0, a.staff, 1)
        curScore.startCmd()
        try {
            var cl = newElement(Element.CLEF)
            cursor.add(cl)
            cl.concertClefType = types[a.clef]
            cl.transposingClefType = types[a.clef]
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { measure: a.measure, clef: a.clef }
    }

    function opRespell(a) {
        if (!curScore) throw "no score open"
        var line = { C: 0, G: 1, D: 2, A: 3, E: 4, B: 5, F: -1 }, natural = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }
        var plan = []
        for (var i = 0; i < a.items.length; i++) {
            var it = a.items[i]
            var cursor = exactCursor(a.measure, it.beat, a.staff, a.voice)
            var el = cursor.element
            if (!el || el.type !== Element.CHORD) throw "no note at beat " + it.beat
            if (el.notes.length !== it.spellings.length) throw "the chord at beat " + it.beat + " has " + el.notes.length + " notes, " + it.spellings.length + " spellings given"
            for (var k = 0; k < el.notes.length; k++) {
                var sp = it.spellings[k]
                var acc = sp.length > 1 ? (sp.charAt(1) === "#" ? sp.length - 1 : (sp.charAt(1) === "x" ? 2 : -(sp.length - 1))) : 0
                var letter = sp.charAt(0)
                var pc = ((natural[letter] + acc) % 12 + 12) % 12
                if (pc !== el.notes[k].pitch % 12) throw sp + " does not match the sounding pitch of note " + (k + 1) + " at beat " + it.beat
                plan.push({ note: el.notes[k], tpc: 14 + line[letter] + 7 * acc })
            }
        }
        curScore.startCmd()
        try { for (var q = 0; q < plan.length; q++) { plan[q].note.tpc1 = plan[q].tpc; plan[q].note.tpc2 = plan[q].tpc } }
        catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { respelled: plan.length }
    }

    function opStyleGet(a) {
        if (!curScore) throw "no score open"
        var out = {}, unknown = []
        for (var i = 0; i < a.keys.length; i++) {
            var v = curScore.style.value(a.keys[i])
            if (v === undefined) unknown.push(a.keys[i]); else out[a.keys[i]] = v
        }
        if (unknown.length > 0) throw "unknown style keys: " + unknown.join(", ")
        return { values: out }
    }

    function opStyleSet(a) {
        if (!curScore) throw "no score open"
        var st = curScore.style, unknown = []
        for (var k in a.values) if (st.value(k) === undefined) unknown.push(k)
        if (unknown.length > 0) throw "unknown style keys: " + unknown.join(", ")
        var before = {}
        for (var k2 in a.values) before[k2] = st.value(k2)
        curScore.startCmd()
        try { for (var k3 in a.values) st.setValue(k3, a.values[k3]) } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        var result = {}, bad = []
        for (var k4 in a.values) {
            var now = st.value(k4)
            var same = typeof now === "number" ? Math.abs(now - a.values[k4]) < 0.0001 : now === a.values[k4]
            result[k4] = { before: before[k4], after: now }
            if (!same) bad.push(k4)
        }
        if (bad.length > 0) { cmd("undo"); throw "MuseScore did not accept the value (wrong type or range?) for: " + bad.join(", ") + "; nothing was changed" }
        return { values: result }
    }

    function opFormat(a) {
        if (!curScore) throw "no score open"
        var heads = { normal: 0, cross: 1, plus: 2, xcircle: 3, withx: 4, triangle_up: 5, triangle_down: 6, diamond: 9 }
        var stems = { auto: Direction.AUTO, up: Direction.UP, down: Direction.DOWN }
        // MuseScore 4.7 Chord.beamMode numbering (checked live 2026-12-23): 0 auto, 1 none (no beam), 2 begin (new beam); 3 and 4 are silently ignored. "end" is made by starting a new beam at the next chord
        var beams = { auto: 0, begin: 2, middle: 0, end: 0, none: 1 }
        var range = measureRange(a.measure)
        var plan = []
        for (var i = 0; i < a.items.length; i++) {
            var it = a.items[i]
            var cursor = exactCursor(a.measure, it.beat, a.staff, a.voice)
            var el = cursor.element
            if (!el || el.type !== Element.CHORD) throw "no note at beat " + it.beat
            if (it.head !== undefined && heads[it.head] === undefined) throw "unknown note head " + it.head
            var after = null
            if (it.beam === "end" || it.beam === "none") {
                var next = exactCursor(a.measure, it.beat, a.staff, a.voice)
                next.next()
                if (next.segment && next.tick < range.end && next.element && next.element.type === Element.CHORD) after = next.element
            }
            plan.push({ chord: el, it: it, after: after })
        }
        curScore.startCmd()
        try {
            for (var k = 0; k < plan.length; k++) {
                var ch = plan[k].chord, f = plan[k].it
                if (f.stem !== undefined) ch.stemDirection = stems[f.stem]
                if (f.beam !== undefined) {
                    if (beams[f.beam] === undefined) throw "unknown beam mode " + f.beam
                    ch.beamMode = beams[f.beam]
                    if (plan[k].after) plan[k].after.beamMode = 2
                }
                for (var n = 0; n < ch.notes.length; n++) {
                    if (f.color !== undefined) ch.notes[n].color = f.color
                    if (f.visible !== undefined) ch.notes[n].visible = f.visible
                    if (f.head !== undefined) ch.notes[n].headGroup = heads[f.head]
                }
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { formatted: plan.length }
    }

    function opOrnaments(a) {
        if (!curScore) throw "no score open"
        var trem = { tremolo_eighth: 0, tremolo_16th: 1, tremolo_32nd: 2, tremolo_64th: 3, tremolo_buzz: 4 }
        var arp = { arpeggio: 0, arpeggio_up: 1, arpeggio_down: 2 }
        var plan = []
        for (var i = 0; i < a.items.length; i++) {
            var it = a.items[i]
            if (trem[it.kind] === undefined && arp[it.kind] === undefined) throw "unknown ornament " + it.kind
            var cursor = exactCursor(a.measure, it.beat, a.staff, a.voice)
            if (!cursor.element || cursor.element.type !== Element.CHORD) throw "no note at beat " + it.beat
            if (arp[it.kind] !== undefined && cursor.element.notes.length < 2) throw "an arpeggio needs a chord of at least 2 notes (beat " + it.beat + ")"
            plan.push({ tick: cursor.tick, it: it })
        }
        curScore.startCmd()
        try {
            for (var k = 0; k < plan.length; k++) {
                var c2 = voiceCursor(a.staff, a.voice, plan[k].tick), kind = plan[k].it.kind
                if (trem[kind] !== undefined) { var t = newElement(Element.TREMOLO_SINGLECHORD); c2.add(t); t.tremoloType = trem[kind] }
                else { var ar = newElement(Element.ARPEGGIO); c2.add(ar); ar.arpeggioType = arp[kind] }
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { added: plan.length }
    }

    function selectChord(chord) {
        curScore.selection.clear()
        for (var i = 0; i < chord.notes.length; i++) curScore.selection.select(chord.notes[i], i > 0)
    }

    function opConnect(a) {
        if (!curScore) throw "no score open"
        var first = exactCursor(a.measure, a.beat, a.staff, a.voice)
        if (!first.element || first.element.type !== Element.CHORD) throw "no note at measure " + a.measure + " beat " + a.beat
        var chord = first.element, tick = first.tick
        if (a.kind === "tie") {
            var nxt = voiceCursor(a.staff, a.voice, tick)
            nxt.next()
            if (!nxt.element || nxt.element.type !== Element.CHORD) throw "a tie needs a following note"
            // MuseScore would otherwise change the next note to the tied pitch
            for (var q = 0; q < chord.notes.length; q++) {
                var same = false
                for (var w = 0; w < nxt.element.notes.length; w++) if (nxt.element.notes[w].pitch === chord.notes[q].pitch) same = true
                if (!same) throw "the next chord needs a note with the same pitch (" + chord.notes[q].pitch + ")"
            }
            // cmd("tie") toggles: notes that are tied already would lose their tie, so only the untied notes are selected
            var open = []
            for (var o = 0; o < chord.notes.length; o++) if (!chord.notes[o].tieForward) open.push(chord.notes[o])
            if (open.length === 0) return { kind: "tie", tied_notes: chord.notes.length, already_tied: true }
            curScore.selection.clear()
            for (var s = 0; s < open.length; s++) curScore.selection.select(open[s], s > 0)
            cmd("tie")
            curScore.selection.clear()
            var tied = 0
            for (var i = 0; i < chord.notes.length; i++) if (chord.notes[i].tieForward) tied++
            if (tied === chord.notes.length - open.length) throw "no tie was created. Known causes: the MuseScore main window was not in front (click the Score tab and a note once), note input mode is on (press Esc), or a dialog is open"
            return { kind: "tie", tied_notes: tied }
        }
        if (a.kind === "acciaccatura" || a.kind === "appoggiatura") {
            var before = chord.graceNotes.length
            selectChord(chord)
            cmd(a.kind)
            curScore.selection.clear()
            var after = voiceCursor(a.staff, a.voice, tick).element
            var count = after && after.type === Element.CHORD ? after.graceNotes.length : 0
            if (count <= before) throw "no grace note was created" + " (MuseScore commands need the main window in front: click the Score tab and a note once)"
            return { kind: a.kind, grace_notes: count }
        }
        if (a.kind === "slur") {
            var last = exactCursor(a.end_measure, a.end_beat, a.staff, a.voice)
            if (!last.element || last.element.type !== Element.CHORD) throw "no note at the slur end"
            if (last.tick <= tick) throw "the slur end must be after its start"
            curScore.selection.clear()
            curScore.selection.select(chord.notes[0])
            curScore.selection.select(last.element.notes[0], true)
            cmd("add-slur")
            curScore.selection.clear()
            return { kind: "slur", from: { measure: a.measure, beat: a.beat }, to: { measure: a.end_measure, beat: a.end_beat }, note: "not readable back through the plugin API" }
        }
        throw "unknown kind " + a.kind
    }

    function opFrame(a) {
        if (!curScore) throw "no score open"
        var names = { vbox: "insert-vbox", hbox: "insert-hbox", textframe: "insert-textframe" }
        if (!names[a.kind]) throw "unknown frame kind " + a.kind
        var r = measureRange(a.measure)
        curScore.selection.clear()
        curScore.selection.selectRange(r.start, r.m.lastSegment ? r.m.lastSegment.tick + 1 : r.start + 1, 0, 0)
        cmd(names[a.kind])
        curScore.selection.clear()
        return { kind: a.kind, before_measure: a.measure }
    }

    function opLayout(a) {
        if (!curScore) throw "no score open"
        var m = measureRange(a.measure).m
        curScore.startCmd()
        try {
            if (a.line_break !== undefined && a.line_break !== null) {
                for (var j = m.elements.length - 1; j >= 0; j--) if (m.elements[j].type === Element.LAYOUT_BREAK) m.remove(m.elements[j])
                if (a.line_break !== "none") {
                    var lb = newElement(Element.LAYOUT_BREAK)
                    lb.layoutBreakType = a.line_break === "page" ? 0 : (a.line_break === "section" ? 2 : 1)
                    var c = voiceCursor(1, 1, m.firstSegment.tick)
                    c.add(lb)
                }
            }
            if (a.stretch !== undefined && a.stretch !== null) m.userStretch = a.stretch
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        var br = "none"
        for (var k = 0; k < m.elements.length; k++) if (m.elements[k].type === Element.LAYOUT_BREAK) br = m.elements[k].layoutBreakType === 0 ? "page" : (m.elements[k].layoutBreakType === 2 ? "section" : "line")
        return { measure: a.measure, break: br, stretch: m.userStretch }
    }

    function opPart(a) {
        if (!curScore) throw "no score open"
        var p = curScore.parts[a.part - 1]
        if (!p) throw "part " + a.part + " does not exist"
        curScore.startCmd()
        try {
            if (a.show !== undefined && a.show !== null) p.show = a.show
            for (var i = 0; i < p.instruments.length; i++)
                for (var c = 0; c < p.instruments[i].channels.length; c++) {
                    var ch = p.instruments[i].channels[c]
                    if (a.volume !== undefined && a.volume !== null) ch.volume = a.volume
                    if (a.pan !== undefined && a.pan !== null) ch.pan = a.pan
                    if (a.midi_program !== undefined && a.midi_program !== null) ch.midiProgram = a.midi_program
                }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        var ch0 = p.instruments[0].channels[0]
        return { part: a.part, show: p.show, volume: ch0.volume, pan: ch0.pan, midi_program: ch0.midiProgram }
    }

    function opFingering(a) {
        if (!curScore) throw "no score open"
        var plan = []
        for (var i = 0; i < a.items.length; i++) {
            var it = a.items[i]
            var cursor = exactCursor(a.measure, it.beat, a.staff, a.voice)
            var el = cursor.element
            if (!el || el.type !== Element.CHORD) throw "no note at beat " + it.beat
            var idx = (it.note || 1) - 1
            if (idx >= el.notes.length) throw "the chord at beat " + it.beat + " has only " + el.notes.length + " notes"
            plan.push({ note: el.notes[idx], text: it.text })
        }
        curScore.startCmd()
        try {
            for (var k = 0; k < plan.length; k++) {
                var f = newElement(Element.FINGERING)
                plan[k].note.add(f)   // add first, then set the text
                f.text = plan[k].text
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { added: plan.length }
    }

    function annotationType(kind) {
        var t = { chord_symbol: Element.HARMONY, dynamic: Element.DYNAMIC, tempo: Element.TEMPO_TEXT, staff_text: Element.STAFF_TEXT,
                  system_text: Element.SYSTEM_TEXT, rehearsal_mark: Element.REHEARSAL_MARK }[kind]
        if (t === undefined) throw "unknown annotation kind " + kind
        return t
    }

    // Annotations of one measure on one staff (all voices), optionally only those at one beat.
    function findAnnotations(measureIndex, staff, kinds, beat) {
        var r = measureRange(measureIndex), out = []
        var types = []
        for (var k = 0; k < kinds.length; k++) types.push(annotationType(kinds[k]))
        var t0 = (staff - 1) * 4
        for (var seg = r.m.firstSegment; seg && seg.tick < r.end; seg = seg.next) {
            if (beat !== undefined && beat !== null && seg.tick !== r.start + Math.round(beat * ticksPerQuarter)) continue
            for (var i = 0; i < seg.annotations.length; i++) {
                var an = seg.annotations[i]
                if (types.indexOf(an.type) >= 0 && an.track >= t0 && an.track < t0 + 4)
                    out.push({ el: an, beat: (seg.tick - r.start) / ticksPerQuarter })
            }
        }
        return out
    }

    // Select one element and delete it with the delete command (outside startCmd; select+delete worked in 4.7.8)
    function deleteElement(el) {
        curScore.selection.clear()
        curScore.selection.select(el)
        cmd("delete")
        curScore.selection.clear()
    }

    function opRemoveAnnotations(a) {
        if (!curScore) throw "no score open"
        var removed = [], guard = 0
        var m = measureRange(a.measure).m
        var kinds = [], nav = []
        for (var q = 0; q < a.kinds.length; q++) {
            if (a.kinds[q] === "marker" || a.kinds[q] === "jump") nav.push(a.kinds[q]); else kinds.push(a.kinds[q])
        }
        if (kinds.length > 0) {
            while (guard++ < 200) {
                var found = findAnnotations(a.measure, a.staff, kinds, a.beat)
                if (found.length === 0) break
                removed.push({ kind: found[0].el.name, beat: found[0].beat, text: "" + found[0].el.text })
                deleteElement(found[0].el)
            }
        }
        if (nav.length > 0) {
            curScore.startCmd()
            try {
                for (var j = m.elements.length - 1; j >= 0; j--) {
                    var t = m.elements[j].type
                    if ((t === Element.MARKER && nav.indexOf("marker") >= 0) || (t === Element.JUMP && nav.indexOf("jump") >= 0)) {
                        removed.push({ kind: m.elements[j].name, text: "" + (m.elements[j].text !== undefined ? m.elements[j].text : "") })
                        m.remove(m.elements[j])
                    }
                }
            } catch (e) { curScore.endCmd(true); throw e }
            curScore.endCmd()
        }
        return { removed: removed }
    }

    function opMoveAnnotation(a) {
        if (!curScore) throw "no score open"
        var found = findAnnotations(a.measure, a.staff, [a.kind], a.beat)
        if (found.length === 0) throw "no " + a.kind + " at measure " + a.measure + " beat " + a.beat
        if (found.length > 1) throw "several " + a.kind + " marks at measure " + a.measure + " beat " + a.beat + "; remove the extra ones first"
        var old = found[0].el
        var text = "" + old.text, tempo = a.kind === "tempo" ? old.tempo : null
        exactCursor(a.to_measure, a.to_beat, a.staff, 1)   // validate the target before touching anything
        deleteElement(old)
        var cursor = exactCursor(a.to_measure, a.to_beat, a.staff, 1)
        curScore.startCmd()
        try {
            var el = newElement(annotationType(a.kind))
            cursor.add(el)   // add first, then set the text
            if (tempo !== null) el.tempo = tempo
            el.text = text
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { moved: a.kind, text: text, to_measure: a.to_measure, to_beat: a.to_beat }
    }

    function opNavigation(a) {
        if (!curScore) throw "no score open"
        var marks = { segno: 0, varsegno: 1, coda: 2, varcoda: 3, codetta: 4, fine: 5, to_coda: 6 }
        var jumps = { dc: ["D.C.", "start", "end", ""], dc_al_fine: ["D.C. al Fine", "start", "fine", ""], dc_al_coda: ["D.C. al Coda", "start", "coda", "codab"],
                      ds: ["D.S.", "segno", "end", ""], ds_al_fine: ["D.S. al Fine", "segno", "fine", ""], ds_al_coda: ["D.S. al Coda", "segno", "coda", "codab"] }
        for (var i = 0; i < a.items.length; i++) {
            var it = a.items[i]
            if (marks[it.kind] === undefined && jumps[it.kind] === undefined) throw "unknown navigation kind " + it.kind
            measureRange(it.measure)
        }
        curScore.startCmd()
        try {
            for (var k = 0; k < a.items.length; k++) {
                var item = a.items[k], c = curScore.newCursor()
                c.staffIdx = 0; c.voice = 0
                c.rewindToTick(measureRange(item.measure).start)
                if (marks[item.kind] !== undefined) {
                    var mk = newElement(Element.MARKER)
                    c.add(mk)
                    mk.markerType = marks[item.kind]
                } else {
                    var j = jumps[item.kind], jp = newElement(Element.JUMP)
                    c.add(jp)
                    jp.text = j[0]; jp.jumpTo = j[1]; jp.playUntil = j[2]; jp.continueAt = j[3]
                }
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { added: a.items.length }
    }

    // Remove everything of one voice (2-4) in a measure range: notes first (they turn into rests), then the rests
    function opClearVoice(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to)
        var end = to.end
        var removed = 0
        for (var pass = 0; pass < 2; pass++) {
            var cursor = voiceCursor(a.staff, a.voice, from.start)
            var els = []
            while (cursor.segment && cursor.tick < end) {
                var e = cursor.element
                if (e) {
                    if (pass === 0 && e.type === Element.CHORD) for (var k = 0; k < e.notes.length; k++) els.push(e.notes[k])
                    if (pass === 1 && e.type === Element.REST) els.push(e)
                }
                cursor.next()
            }
            if (els.length === 0) continue
            curScore.selection.clear()
            for (var i = 0; i < els.length; i++) curScore.selection.select(els[i], i > 0)
            cmd("delete")
            curScore.selection.clear()
            removed += els.length
        }
        return { removed: removed }
    }

    function opMeasure(a) {
        if (!curScore) throw "no score open"
        var m = measureRange(a.measure).m
        curScore.startCmd()
        try {
            if (a.number_offset !== undefined && a.number_offset !== null) m.noOffset = a.number_offset
            if (a.exclude_from_count !== undefined && a.exclude_from_count !== null) m.irregular = a.exclude_from_count
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { measure: a.measure, number_offset: m.noOffset, exclude_from_count: m.irregular }
    }

    function opStaff(a) {
        if (!curScore) throw "no score open"
        var s = curScore.staves[a.staff - 1]
        if (!s) throw "staff " + a.staff + " does not exist"
        curScore.startCmd()
        try {
            if (a.small !== undefined && a.small !== null) s.small = a.small
            if (a.color !== undefined && a.color !== null) s.color = a.color
            if (a.visible !== undefined && a.visible !== null) s.visible = a.visible
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { staff: a.staff, small: s.small, color: "" + s.color, visible: s.visible }
    }

    function opAppend(a) {
        if (!curScore) throw "no score open"
        curScore.startCmd()
        try { curScore.appendMeasures(a.count) } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { measures: curScore.nmeasures }
    }

    function opInsert(a) {
        if (!curScore) throw "no score open"
        if (a.measure > curScore.nmeasures) return opAppend({ count: a.count })
        var r = measureRange(a.measure)
        if (!r.m.nextMeasure) throw "inserting before the last measure is not supported; use live_append_measures (adds after the end)"
        // cmd() must run outside startCmd/endCmd and on a non-last measure (inside startCmd it crashed MuseScore 4.6.5)
        curScore.selection.clear()
        curScore.selection.selectRange(r.start, r.end, 0, curScore.nstaves)
        for (var i = 0; i < a.count; i++) cmd("insert-measure")
        curScore.selection.clear()
        return { measures: curScore.nmeasures }
    }

    function opRepeats(a) {
        if (!curScore) throw "no score open"
        var m = measureRange(a.measure).m
        curScore.startCmd()
        try {
            if (a.repeat_start !== undefined && a.repeat_start !== null) m.repeatStart = a.repeat_start
            if (a.repeat_end !== undefined && a.repeat_end !== null) m.repeatEnd = a.repeat_end
            if (a.count !== undefined && a.count !== null) m.repeatCount = a.count
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { measure: a.measure, repeat_start: m.repeatStart, repeat_end: m.repeatEnd, count: m.repeatCount }
    }

    function opInstrument(a) {
        if (!curScore) throw "no score open"
        curScore.startCmd()
        try { curScore.appendPart(a.instrument_id) } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        if (curScore.parts.length > 0 && !curScore.parts[curScore.parts.length - 1].instrumentId) {
            cmd("undo")   // unknown id: MuseScore added an empty part, take it back
            throw "unknown instrument id '" + a.instrument_id + "'"
        }
        var names = []
        for (var i = 0; i < curScore.parts.length; i++) names.push(curScore.parts[i].partName + "|" + curScore.parts[i].instrumentId)
        return { staves: curScore.nstaves, parts: names }
    }

    function opDelete(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to)
        var staffFrom = (a.staff_from || 1) - 1, staffTo = a.staff_to || curScore.nstaves
        curScore.startCmd()
        try { curScore.selection.selectRange(from.start, to.end === 2147483647 ? to.start + 1 : to.end, staffFrom, staffTo); cmd("delete") }
        catch (e) { curScore.endCmd(true); throw e }
        curScore.selection.clear()
        curScore.endCmd()
        return { cleared: true }
    }

    function opMarkings(a) {
        if (!curScore) throw "no score open"
        var kinds = { tempo: Element.TEMPO_TEXT, dynamic: Element.DYNAMIC, staff_text: Element.STAFF_TEXT,
                      rehearsal_mark: Element.REHEARSAL_MARK, system_text: Element.SYSTEM_TEXT }
        curScore.startCmd()
        try {
            for (var i = 0; i < a.items.length; i++) {
                var it = a.items[i]
                var cursor = exactCursor(a.measure, it.beat, a.staff, 1)
                var el = newElement(kinds[it.kind])
                cursor.add(el)   // add first, then set the text (text before add crashes MuseScore for chord symbols)
                if (it.kind === "tempo") { el.tempo = it.bpm / 60; el.text = it.text ? it.text : ("<sym>metNoteQuarterUp</sym> = " + it.bpm) }
                else el.text = it.text
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { added: a.items.length }
    }

    function opMeta(a) {
        if (!curScore) throw "no score open"
        curScore.startCmd()
        try { for (var k in a.tags) curScore.setMetaTag(k, a.tags[k]) } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        var out = {}
        for (var k2 in a.tags) out[k2] = curScore.metaTag(k2)
        return out
    }

    function opTimeSig(a) {
        if (!curScore) throw "no score open"
        var cursor = exactCursor(a.measure, 0, 1, 1)
        curScore.startCmd()
        try {
            var ts = newElement(Element.TIMESIG)
            ts.timesig = fraction(a.numerator, a.denominator)
            cursor.add(ts)
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { measure: a.measure, timesig: a.numerator + "/" + a.denominator }
    }

    function opSetPitch(a) {
        if (!curScore) throw "no score open"
        var cursor = exactCursor(a.measure, a.beat, a.staff, a.voice)
        var el = cursor.element
        if (!el || el.type !== Element.CHORD) throw "no note at that position"
        if (el.notes.length !== a.pitches.length) throw "the chord has " + el.notes.length + " notes, " + a.pitches.length + " pitches given"
        curScore.startCmd()
        try { for (var i = 0; i < a.pitches.length; i++) el.notes[i].pitch = a.pitches[i] }
        catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { changed: a.pitches.length }
    }

    function opSelection() {
        if (!curScore) throw "no score open"
        var s = curScore.selection
        var out = { range: s.isRange, elements: [] }
        if (s.isRange) {
            var m = curScore.firstMeasure, i = 1
            while (m) {
                if (s.startSegment && m.firstSegment.tick <= s.startSegment.tick && (!m.nextMeasure || s.startSegment.tick < m.nextMeasure.firstSegment.tick)) out.measure_from = i
                if (s.endSegment && m.firstSegment.tick < s.endSegment.tick && (!m.nextMeasure || s.endSegment.tick <= m.nextMeasure.firstSegment.tick)) out.measure_to = i
                m = m.nextMeasure; i++
            }
            if (!s.endSegment) out.measure_to = curScore.nmeasures
            out.staff_from = s.startStaff + 1
            out.staff_to = s.endStaff
            return out
        }
        for (var k = 0; k < s.elements.length && k < 100; k++) {
            var e = s.elements[k], item = { kind: e.name }
            if (e.type === Element.NOTE) item.pitch = e.pitch
            out.elements.push(item)
        }
        return out
    }

    // Free-form script (toolset 'script' only: the server never sends this operation otherwise).
    // The code is the BODY of a function; it can use curScore, cmd(), Element, ... and may return a JSON-serializable value.
    // Changes must be wrapped in curScore.startCmd() ... curScore.endCmd() by the script itself.
    function runScript(scriptSource) {
        var value = (new Function("curScore", "cmd", "Element", "mscoreVersion", "newElement", "fraction", "SymId", "Placement", "Direction", "NoteType", scriptSource))(
            curScore, cmd, Element, mscoreVersion, newElement, fraction,
            typeof SymId !== "undefined" ? SymId : undefined, typeof Placement !== "undefined" ? Placement : undefined,
            typeof Direction !== "undefined" ? Direction : undefined, typeof NoteType !== "undefined" ? NoteType : undefined)
        return { value: value === undefined ? null : value }
    }

    // ---- operations the 4.7 plugin API allows once the right properties/commands are used (verified in 4.7.8) ----
    property var barlineCodes: ({ normal: 1, double: 2, dashed: 16, final: 32, dotted: 128, reverse_final: 256, heavy: 512, double_heavy: 1024 })

    function opDeleteMeasures(a) {
        if (!curScore) throw "no score open"
        if (a.measure_to < a.measure_from) throw "measure_to must not be smaller than measure_from"
        var before = curScore.nmeasures, count = a.measure_to - a.measure_from + 1
        if (a.measure_to > before) throw "measure " + a.measure_to + " does not exist"
        if (count >= before) throw "a score must keep at least one measure"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to)
        var mm = curScore.style.value("createMultiMeasureRests")
        if (mm) { curScore.startCmd(); curScore.style.setValue("createMultiMeasureRests", false); curScore.endCmd() }
        curScore.selection.clear()
        curScore.selection.selectRange(from.start, to.end === 2147483647 ? curScore.lastSegment.tick + 1 : to.end, 0, curScore.nstaves)
        cmd("time-delete")   // outside startCmd; MuseScore only runs it while its main window is active
        curScore.selection.clear()
        if (mm) { curScore.startCmd(); curScore.style.setValue("createMultiMeasureRests", true); curScore.endCmd() }
        var deleted = before - curScore.nmeasures
        if (deleted !== count)
            throw "MuseScore removed " + deleted + " of " + count + " measures (the score has " + curScore.nmeasures + "). The MuseScore window must be the active window for this command; bring it to the front and try again."
        return { deleted: deleted, measures: curScore.nmeasures }
    }

    function tickOf(measure, beat) {
        var r = measureRange(measure)
        return r.start + Math.round(beat * ticksPerQuarter)
    }

    function addSpannerElement(kind, tick, ticks, staff, voice, setup) {
        var el = newElement(kind)
        el.spannerTick = fraction(tick, ticksPerQuarter * 4)
        el.spannerTicks = fraction(ticks, ticksPerQuarter * 4)
        if (setup) setup(el)
        var c = curScore.newCursor()
        c.staffIdx = staff - 1
        c.voice = voice - 1
        c.rewindToTick(tick)
        c.add(el)
        return el
    }

    function opSpanners(a) {
        if (!curScore) throw "no score open"
        var hairpins = a.hairpins || [], voltas = a.voltas || []
        var plan = []
        for (var i = 0; i < hairpins.length; i++) {
            var h = hairpins[i]
            var s = tickOf(h.measure, h.beat), e = tickOf(h.to_measure || h.measure, h.to_beat)
            if (e <= s) throw "hairpins[" + i + "]: the end must be after the start"
            plan.push({ kind: "hairpin", s: s, e: e, spec: h })
        }
        for (var j = 0; j < voltas.length; j++) {
            var v = voltas[j]
            var first = measureRange(v.measure), last = measureRange(v.to_measure || v.measure)
            plan.push({ kind: "volta", s: first.start, e: last.end === 2147483647 ? curScore.lastSegment.tick : last.end, spec: v })
        }
        curScore.startCmd()
        try {
            for (var k = 0; k < plan.length; k++) {
                var p = plan[k], sp = p.spec
                if (p.kind === "hairpin")
                    addSpannerElement(Element.HAIRPIN, p.s, p.e - p.s, sp.staff || 1, sp.voice || 1, function (el) { el.hairpinType = sp.kind === "diminuendo" ? 1 : 0 })
                else
                    addSpannerElement(Element.VOLTA, p.s, p.e - p.s, 1, 1, function (el) {
                        var endings = sp.endings && sp.endings.length ? sp.endings : [1]
                        el.beginText = sp.text || (endings.join(", ") + ".")
                        try { el.endings = endings } catch (err) { }
                    })
            }
        } catch (e2) { curScore.endCmd(true); throw e2 }
        curScore.endCmd()
        return { hairpins: hairpins.length, voltas: voltas.length }
    }

    function opBarlines(a) {
        if (!curScore) throw "no score open"
        curScore.startCmd()
        try {
            for (var i = 0; i < a.items.length; i++) {
                var it = a.items[i], code = barlineCodes[it.style]
                if (code === undefined) throw "items[" + i + "]: unknown style " + it.style
                var m = measureRange(it.measure).m, seg = m.lastSegment, done = 0
                for (var st = 0; st < curScore.nstaves; st++) {
                    var bl = seg ? seg.elementAt(st * 4) : null
                    if (bl && bl.type === Element.BAR_LINE) { bl.barlineType = code; done++ }
                }
                if (done === 0) throw "items[" + i + "]: measure " + it.measure + " has no end barline to change"
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { changed: a.items.length }
    }

    function opGhostNotes(a) {
        if (!curScore) throw "no score open"
        curScore.startCmd()
        try {
            for (var i = 0; i < a.items.length; i++) {
                var it = a.items[i]
                var c = curScore.newCursor()
                c.staffIdx = (it.staff || 1) - 1
                c.voice = (it.voice || 1) - 1
                c.rewindToTick(tickOf(it.measure, it.beat))
                var el = c.element
                if (!el || el.type !== Element.CHORD || c.tick !== tickOf(it.measure, it.beat)) throw "items[" + i + "]: no note starts at measure " + it.measure + ", beat " + it.beat
                var n = el.notes[(it.note || 1) - 1]
                if (!n) throw "items[" + i + "]: the chord has " + el.notes.length + " note(s)"
                n.ghost = it.ghost !== false
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { changed: a.items.length }
    }

    function partNames() {
        var names = []
        for (var i = 0; i < curScore.parts.length; i++) names.push(curScore.parts[i].partName + "|" + curScore.parts[i].instrumentId)
        return names
    }

    function opPartEdit(a) {
        if (!curScore) throw "no score open"
        var p = curScore.parts[a.part - 1]
        if (!p) throw "part " + a.part + " does not exist"
        if (a.action === "remove") {
            if (curScore.parts.length < 2) throw "a score must keep at least one instrument"
            // backup of the full score as MusicXML first (export only; nothing is saved to the score file)
            if (a.backup_path && !writeScore(curScore, a.backup_path, "mxl")) throw "MuseScore could not write the backup " + a.backup_path
            curScore.startCmd()
            try { curScore.removeParts([p]) } catch (e) { curScore.endCmd(true); throw e }
            curScore.endCmd()
        } else if (a.action === "rename") {
            curScore.startCmd()
            try {
                if (a.name !== undefined && a.name !== null) curScore.setInstrumentName(p, fraction(0, 1), a.name)
                if (a.abbreviation !== undefined && a.abbreviation !== null) curScore.setInstrumentAbbreviature(p, fraction(0, 1), a.abbreviation)
            } catch (e2) { curScore.endCmd(true); throw e2 }
            curScore.endCmd()
        } else if (a.action === "move") {
            var target = curScore.parts[a.to_part - 1]
            if (!target) throw "part " + a.to_part + " does not exist"
            if (target !== p) {
                curScore.startCmd()
                try { curScore.moveParts([p], target, a.to_part > a.part) } catch (e3) { curScore.endCmd(true); throw e3 }
                curScore.endCmd()
            }
        } else throw "unknown action " + a.action
        return { parts: partNames() }
    }

    function colorElement(el, color) {
        try { el.color = color; return 1 } catch (e) { return 0 }
    }

    function opColorRange(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to || a.measure_from)
        var staffFrom = (a.staff_from || 1) - 1, staffTo = a.staff_to || curScore.nstaves
        var what = a.what && a.what.length ? a.what : ["notes", "rests", "barlines"]
        var color = a.color || "#000000"   // black is the default color: clearing = coloring black
        var counts = { notes: 0, rests: 0, barlines: 0, annotations: 0 }
        curScore.startCmd()
        try {
            for (var m = from.m; m; m = m.nextMeasure) {
                for (var seg = m.firstSegment; seg; seg = seg.nextInMeasure) {
                    for (var tr = staffFrom * 4; tr < staffTo * 4; tr++) {
                        var el = seg.elementAt(tr)
                        if (!el) continue
                        if (el.type === Element.CHORD && what.indexOf("notes") >= 0) {
                            for (var n = 0; n < el.notes.length; n++) counts.notes += colorElement(el.notes[n], color)
                            if (el.stem) colorElement(el.stem, color)
                        } else if (el.type === Element.REST && what.indexOf("rests") >= 0) counts.rests += colorElement(el, color)
                        else if (el.type === Element.BAR_LINE && what.indexOf("barlines") >= 0) counts.barlines += colorElement(el, color)
                    }
                    if (what.indexOf("annotations") >= 0) {
                        var an = seg.annotations
                        for (var i = 0; i < an.length; i++) {
                            var track = an[i].track
                            if (track >= staffFrom * 4 && track < staffTo * 4) counts.annotations += colorElement(an[i], color)
                        }
                    }
                }
                if (m === to.m) break
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        counts.color = color
        return counts
    }

    function opSystems(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to)
        if (a.per_system < 0 || a.per_system > 32) throw "per_system must be 0..32 (0 removes the system locks)"
        // addRemoveSystemLocks acts on the selection made BEFORE the undo step; a range ending at the score's end must reach past it
        curScore.selection.clear()
        curScore.selection.selectRange(from.start, to.end === 2147483647 ? curScore.lastSegment.tick + 1 : to.end, 0, curScore.nstaves)
        curScore.startCmd()
        try { curScore.addRemoveSystemLocks(a.per_system, false) } catch (e) { curScore.endCmd(true); throw e }
        curScore.selection.clear()
        curScore.endCmd()
        return { measure_from: a.measure_from, measure_to: a.measure_to, per_system: a.per_system }
    }

    function opSelectMeasures(a) {
        if (!curScore) throw "no score open"
        if (a.clear) { curScore.selection.clear(); return { selected: false } }
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to || a.measure_from)
        var staffFrom = (a.staff_from || 1) - 1, staffTo = a.staff_to || curScore.nstaves
        curScore.selection.clear()
        curScore.selection.selectRange(from.start, to.end === 2147483647 ? curScore.lastSegment.tick + 1 : to.end, staffFrom, staffTo)
        return { selected: curScore.selection.isRange, measure_from: a.measure_from, measure_to: a.measure_to || a.measure_from }
    }

    // Beam over rests: a rest between two beamable notes of the same beat group continues the beam (beamMode "middle");
    // clear=true gives the rests automatic beaming back. Groups are beats (compound meters: dotted quarters).
    function opBeamRests(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to || a.measure_from)
        var staffFrom = (a.staff_from || 1) - 1, staffTo = a.staff_to || curScore.nstaves
        var changed = 0
        curScore.startCmd()
        try {
            for (var m = from.m; m; m = m.nextMeasure) {
                var sig = m.timesigActual
                var compound = sig && sig.denominator === 8 && sig.numerator > 3 && sig.numerator % 3 === 0
                var group = compound ? 720 : (sig && sig.denominator ? 1920 / sig.denominator : 480)
                for (var s = staffFrom; s < staffTo; s++) {
                    for (var v = 0; v < 4; v++) {
                        var items = []
                        for (var seg = m.firstSegment; seg; seg = seg.nextInMeasure) {
                            var el = seg.elementAt(s * 4 + v)
                            if (el && (el.type === Element.CHORD || el.type === Element.REST)) items.push({ tick: seg.tick - m.firstSegment.tick, cr: el })
                        }
                        for (var i = 0; i < items.length; i++) {
                            if (items[i].cr.type !== Element.REST) continue
                            if (a.clear) { if (items[i].cr.beamMode !== 0) { items[i].cr.beamMode = 0; changed++ } continue }
                            var g = Math.floor(items[i].tick / group), before = false, after = false
                            for (var b = i - 1; b >= 0 && Math.floor(items[b].tick / group) === g; b--)
                                if (items[b].cr.type === Element.CHORD) { before = items[b].cr.actualDuration.ticks < 480; break }
                            for (var f = i + 1; f < items.length && Math.floor(items[f].tick / group) === g; f++)
                                if (items[f].cr.type === Element.CHORD) { after = items[f].cr.actualDuration.ticks < 480; break }
                            if (before && after && items[i].cr.actualDuration.ticks < 480 && items[i].cr.beamMode !== 2) { items[i].cr.beamMode = 2; changed++ }
                        }
                    }
                }
                if (m === to.m) break
            }
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { changed_rests: changed, cleared: !!a.clear }
    }

    // Remove articulations (and fermatas) in a measure range; kinds = [] means every kind. Above/below variants count as one.
    function opRemoveArticulations(a) {
        if (!curScore) throw "no score open"
        var from = measureRange(a.measure_from), to = measureRange(a.measure_to || a.measure_from)
        var staffFrom = (a.staff_from || 1) - 1, staffTo = a.staff_to || curScore.nstaves
        var names = { staccato: [SymId.articStaccatoAbove, SymId.articStaccatoBelow], accent: [SymId.articAccentAbove, SymId.articAccentBelow],
                      tenuto: [SymId.articTenutoAbove, SymId.articTenutoBelow], marcato: [SymId.articMarcatoAbove, SymId.articMarcatoBelow],
                      staccatissimo: [SymId.articStaccatissimoAbove, SymId.articStaccatissimoBelow],
                      up_bow: [SymId.stringsUpBow], down_bow: [SymId.stringsDownBow], harmonic: [SymId.stringsHarmonic] }
        var kinds = a.kinds && a.kinds.length ? a.kinds : Object.keys(names).concat(["fermata"])
        var wanted = []
        for (var i = 0; i < kinds.length; i++) {
            if (kinds[i] === "fermata") continue
            if (!names[kinds[i]]) throw "unknown articulation " + kinds[i]
            wanted = wanted.concat(names[kinds[i]])
        }
        var wantFermata = kinds.indexOf("fermata") >= 0
        var targets = []
        for (var m = from.m; m; m = m.nextMeasure) {
            for (var seg = m.firstSegment; seg; seg = seg.nextInMeasure) {
                for (var tr = staffFrom * 4; tr < staffTo * 4; tr++) {
                    var el = seg.elementAt(tr)
                    if (!el || el.type !== Element.CHORD) continue
                    var arts = el.articulations || []
                    for (var k = 0; k < arts.length; k++) if (wanted.indexOf(arts[k].symbol) >= 0) targets.push(arts[k])
                }
                if (wantFermata) {
                    var an = seg.annotations
                    for (var q = 0; q < an.length; q++)
                        if (an[q].type === Element.FERMATA && an[q].track >= staffFrom * 4 && an[q].track < staffTo * 4) targets.push(an[q])
                }
            }
            if (m === to.m) break
        }
        curScore.startCmd()
        try { for (var t = 0; t < targets.length; t++) removeElement(targets[t]) } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { removed: targets.length }
    }

    // A boxed text (label) above the staff at a beat; coloured background and border.
    function opLabel(a) {
        if (!curScore) throw "no score open"
        var cursor = exactCursor(a.measure, a.beat || 0, a.staff || 1, 1)
        curScore.startCmd()
        try {
            var label = newElement(Element.STAFF_TEXT)
            label.text = a.text
            label.frameType = 1
            label.frameBgColor = a.background || "#FFF2A8"
            label.frameFgColor = a.border || "#000000"
            cursor.add(label)
        } catch (e) { curScore.endCmd(true); throw e }
        curScore.endCmd()
        return { measure: a.measure, beat: a.beat || 0, text: a.text }
    }

    function run(op, args) {
        if (op === "info") return opInfo()
        if (op === "read") return opRead(args)
        if (op === "write") return opWrite(args)
        if (op === "lyrics") return opLyrics(args)
        if (op === "chords") return opChords(args)
        if (op === "key") return opKey(args)
        if (op === "append") return opAppend(args)
        if (op === "tuplet") return opTuplet(args)
        if (op === "articulations") return opArticulations(args)
        if (op === "clef") return opClef(args)
        if (op === "staff") return opStaff(args)
        if (op === "fingering") return opFingering(args)
        if (op === "measure") return opMeasure(args)
        if (op === "remove_annotations") return opRemoveAnnotations(args)
        if (op === "move_annotation") return opMoveAnnotation(args)
        if (op === "navigation") return opNavigation(args)
        if (op === "clear_voice") return opClearVoice(args)
        if (op === "connect") return opConnect(args)
        if (op === "frame") return opFrame(args)
        if (op === "layout") return opLayout(args)
        if (op === "part") return opPart(args)
        if (op === "ornaments") return opOrnaments(args)
        if (op === "format") return opFormat(args)
        if (op === "style_get") return opStyleGet(args)
        if (op === "style_set") return opStyleSet(args)
        if (op === "respell") return opRespell(args)
        if (op === "delete") return opDelete(args)
        if (op === "insert") return opInsert(args)
        if (op === "repeats") return opRepeats(args)
        if (op === "instrument") return opInstrument(args)
        if (op === "markings") return opMarkings(args)
        if (op === "meta") return opMeta(args)
        if (op === "timesig") return opTimeSig(args)
        if (op === "set_pitch") return opSetPitch(args)
        if (op === "selection") return opSelection()
        if (op === "delete_measures") return opDeleteMeasures(args)
        if (op === "spanners") return opSpanners(args)
        if (op === "barlines") return opBarlines(args)
        if (op === "ghost_notes") return opGhostNotes(args)
        if (op === "part_edit") return opPartEdit(args)
        if (op === "color_range") return opColorRange(args)
        if (op === "systems") return opSystems(args)
        if (op === "beam_rests") return opBeamRests(args)
        if (op === "notation_rules") return opNotationRules(args)
        if (op === "remove_articulations") return opRemoveArticulations(args)
        if (op === "label") return opLabel(args)
        if (op === "select_measures") return opSelectMeasures(args)
        if (op === "redo") { cmd("redo"); return { redone: true } }
        if (op === "script") return runScript(args.code)
        if (op === "undo") { cmd("undo"); return { undone: true } }
        throw "unknown operation " + op
    }

    property bool polling: false
    property double pollingSince: 0

    Timer {
        id: pollTimer
        interval: 500; running: true; repeat: true
        onTriggered: {
            if (polling && Date.now() - pollingSince < 15000) return   // a request is still in flight
            polling = true
            pollingSince = Date.now()
            polls++
            httpAsync("POST", "/poll", JSON.stringify({ api: mscoreVersion, score: curScore ? curScore.scoreName : null, polls: polls }), function (raw) {
                if (raw === null) { status = "server not reachable"; pollTimer.interval = 5000; polling = false; return }
                pollTimer.interval = 500
                status = "connected"
                if (raw === "" || raw === "{}") { polling = false; return }
                var command = JSON.parse(raw), reply
                try { reply = { id: command.id, ok: true, data: run(command.op, command.args || {}) } }
                catch (e) { reply = { id: command.id, ok: false, error: String(e) } }
                httpAsync("POST", "/result", JSON.stringify(reply), function () { polling = false })
            })
        }
    }

    Rectangle { width: 200; height: 40; color: "#335"; Text { anchors.centerIn: parent; color: "white"; text: "MCP: " + status } }
}
