import http.server, time, urllib.parse
log = open(r"C:/Users/jakob/AppData/Local/Temp/poll_srv.log", "a", encoding="utf-8")
queue = []
start = time.time()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        log.write(f"{time.time()-start:7.1f} {p.path} {urllib.parse.unquote(p.query)}\n"); log.flush()
        body = b""
        if p.path == "/poll":
            try: body = open(r"C:/Users/jakob/AppData/Local/Temp/poll_cmd.txt").read().strip().encode(); open(r"C:/Users/jakob/AppData/Local/Temp/poll_cmd.txt","w").close()
            except Exception: pass
        self.send_response(200); self.send_header("Access-Control-Allow-Origin","*"); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", 8766), H).serve_forever()
