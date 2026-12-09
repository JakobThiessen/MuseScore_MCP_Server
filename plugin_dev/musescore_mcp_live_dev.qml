// SPDX-License-Identifier: MIT
// Copyright (c) 2026 JakobThiessen.
import QtQuick 2.9
import MuseScore 3.0

// DEVELOPMENT ONLY: hot-reload loader for the MuseScore MCP live plugin. Start it once per MuseScore session instead of
// "MuseScore MCP Live"; it fetches the plugin code from the local MCP server (127.0.0.1) and reloads it when the file
// changes. The server only serves the code when started with MUSESCORE_MCP_DEV_RELOAD=1. Anything listening on the port
// could hand this loader code to run: use the normal plugin unless you are developing.
MuseScore {
    version: "0.1"
    title: "MuseScore MCP Live (dev, hot reload)"
    description: "Development loader: fetches the live plugin code from the local MCP server and reloads it on change."
    categoryCode: "composing-arranging-tools"
    pluginType: "dock"
    dockArea: "left"
    requiresScore: false

    property string base: "http://127.0.0.1:8765"
    property var core: null
    property string coreVersion: ""
    property string note: "starting"

    function fetchAsync(path, done) {
        var x = new XMLHttpRequest()
        x.onreadystatechange = function () {
            if (x.readyState === XMLHttpRequest.DONE) done(x.status === 200 ? x.responseText : null)
        }
        try { x.open("GET", base + path, true); x.send() } catch (e) { done(null) }
    }

    function report() {
        var x = new XMLHttpRequest()
        try {
            x.open("POST", base + "/shim", true)
            x.setRequestHeader("Content-Type", "application/json")
            x.send(JSON.stringify({ version: coreVersion, note: note }))
        } catch (e) { }
    }

    property string failedVersion: ""
    property int reloads: 0
    property bool loading: false

    function load() {
        if (loading) return
        loading = true
        fetchAsync("/core/version", function (v) {
            if (v === null) { if (!core) note = "server not reachable"; loading = false; return }
            if ((core && v === coreVersion) || v === failedVersion) { loading = false; return }
            fetchAsync("/core", function (src) {
                loading = false
                if (src === null) { note = "core not served (start the server with MUSESCORE_MCP_DEV_RELOAD=1)"; report(); return }
                try {
                    var fresh = Qt.createQmlObject(src, root, "mcp_core.qml")
                    if (core) core.destroy()   // only after the new code compiled: a syntax error keeps the old core running
                    core = fresh
                    coreVersion = v
                    reloads++
                    note = "core " + v.substring(0, 8) + " (reload " + reloads + ")"
                } catch (e) {
                    failedVersion = v
                    note = "core error (old core kept): " + String(e).substring(0, 160)
                }
                report()
            })
        })
    }

    id: root
    Timer { interval: 2000; running: true; repeat: true; onTriggered: load() }
    Component.onCompleted: load()
    Rectangle { y: 40; width: 200; height: 30; color: "#533"; Text { anchors.centerIn: parent; color: "white"; text: "dev: " + note } }
}
