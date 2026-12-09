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

    function fetch(path) {
        var x = new XMLHttpRequest()
        x.open("GET", base + path, false)
        try { x.send(); return x.status === 200 ? x.responseText : null } catch (e) { return null }
    }

    function report() {
        var x = new XMLHttpRequest()
        x.open("POST", base + "/shim", false)
        try { x.setRequestHeader("Content-Type", "application/json"); x.send(JSON.stringify({ version: coreVersion, note: note })) } catch (e) { }
    }

    function load() {
        var v = fetch("/core/version")
        if (v === null) { if (!core) note = "server not reachable"; return }
        if (core && v === coreVersion) return
        var src = fetch("/core")
        if (src === null) { note = "core not served (start the server with MUSESCORE_MCP_DEV_RELOAD=1)"; report(); return }
        if (core) { core.destroy(); core = null }
        try {
            core = Qt.createQmlObject(src, root, "mcp_core.qml")
            coreVersion = v
            note = "core " + v.substring(0, 8)
        } catch (e) { note = "core error: " + e }
        report()
    }

    id: root
    Timer { interval: 2000; running: true; repeat: true; onTriggered: load() }
    Component.onCompleted: load()
    Rectangle { y: 40; width: 200; height: 30; color: "#533"; Text { anchors.centerIn: parent; color: "white"; text: "dev: " + note } }
}
