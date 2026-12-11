#!/usr/bin/env python3
"""diskview: see what takes up space on your disk, in your browser. Python stdlib only."""
import argparse
import json
import os
import shutil
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

MAX_ITEMS = 500  # shortcut: huge folders only show their 500 biggest entries; add paging if it matters


def lsize(path):
    try:
        return os.lstat(path).st_size
    except OSError:
        return 0


def _same_dev(path, dev):
    try:
        return os.lstat(path).st_dev == dev
    except OSError:
        return False


def scan(root):
    """Return {folder path: total bytes} for every folder under root, staying on root's filesystem."""
    dev = os.stat(root).st_dev
    sizes, order = {}, []
    for path, dirs, files in os.walk(root):  # unreadable folders are skipped silently
        order.append(path)
        dirs[:] = [d for d in dirs if _same_dev(os.path.join(path, d), dev)]
        sizes[path] = sum(lsize(os.path.join(path, f)) for f in files)
    for path in reversed(order[1:]):  # top-down walk: children always come after their parent
        sizes[os.path.dirname(path)] += sizes[path]
    return sizes


def listing(sizes, path):
    """Contents of a scanned folder, biggest first. Only scanned folders can be opened."""
    if path not in sizes:
        raise KeyError(path)
    items = []
    with os.scandir(path) as entries:
        for e in entries:
            is_dir = e.path in sizes
            items.append({"name": e.name, "path": e.path, "dir": is_dir,
                          "size": sizes[e.path] if is_dir else lsize(e.path)})
    items.sort(key=lambda i: i["size"], reverse=True)
    up = os.path.dirname(path)
    return {"path": path, "size": sizes[path], "parent": up if up != path and up in sizes else None,
            "items": items[:MAX_ITEMS], "hidden": max(0, len(items) - MAX_ITEMS),
            "disk": shutil.disk_usage(path)._asdict()}  # read live, so free space stays current


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024


def make_handler(sizes, root):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # Blocks DNS-rebinding pages from reading your file tree through this server.
            if self.headers.get("Host", "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
                return self.send_error(403)
            url = urlparse(self.path)
            if url.path == "/":
                return self._send(PAGE.encode(), "text/html; charset=utf-8")
            if url.path == "/api":
                try:
                    data = listing(sizes, parse_qs(url.query).get("path", [root])[0])
                except (KeyError, OSError):
                    return self.send_error(404)
                return self._send(json.dumps(data).encode(), "application/json")
            self.send_error(404)

        def _send(self, body, ctype):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description="See what takes up space on your disk.")
    ap.add_argument("path", nargs="?", default=os.path.expanduser("~"),
                    help="folder to scan (default: your home folder)")
    root = os.path.realpath(ap.parse_args().path)
    if not os.path.isdir(root):
        ap.error(f"not a folder: {root}")

    print(f"Scanning {root} ...", flush=True)
    start = time.monotonic()
    sizes = scan(root)
    print(f"{human(sizes[root])} in {len(sizes)} folders ({time.monotonic() - start:.1f}s)")

    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(sizes, root))
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Open {url}  (Ctrl+C to quit)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>diskview</title>
<style>
  :root { color-scheme: dark; --bar: #24476b; }
  body { margin: 0; font: 14px system-ui, sans-serif; background: #121212; color: #e4e4e4; }
  header { position: sticky; top: 0; display: flex; gap: 12px; align-items: center;
           padding: 12px 16px; background: #1c1c1c; border-bottom: 1px solid #2a2a2a; }
  #path { font-family: ui-monospace, monospace; word-break: break-all; flex: 1; }
  #total { font-weight: 600; white-space: nowrap; }
  #up { font-size: 16px; padding: 4px 12px; }
  #disk { padding: 8px 16px 0; color: #bbb; }
  #diskbar { height: 8px; margin-top: 6px; border-radius: 4px; background: #2a2a2a; overflow: hidden; }
  #diskbar div { height: 100%; background: #c9853a; }
  main { padding: 8px 16px; }
  .row { display: grid; grid-template-columns: 7em 4em 1fr; gap: 12px; width: 100%;
         padding: 4px 8px; margin: 2px 0; border: 0; border-radius: 4px; color: inherit;
         font: inherit; text-align: left; }
  button.row { cursor: pointer; }
  button.row:hover, button.row:focus-visible { outline: 1px solid #5a8fc4; }
  .size { text-align: right; font-variant-numeric: tabular-nums; }
  .pct { color: #999; text-align: right; }
  .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
<header>
  <button id="up" title="Parent folder" aria-label="Parent folder">&uarr;</button>
  <span id="path"></span><span id="total"></span>
</header>
<section id="disk"><span id="disktext"></span><div id="diskbar"><div></div></div></section>
<main id="list"></main>
<script>
const fmt = b => { const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0;
  while (b >= 1024 && i < 4) { b /= 1024; i++; } return b.toFixed(i ? 1 : 0) + " " + u[i]; };
const cell = (cls, text) => { const s = document.createElement("span"); s.className = cls;
  s.textContent = text; return s; };  // textContent: file names are never parsed as HTML

async function show(path) {
  const r = await fetch("/api" + (path ? "?path=" + encodeURIComponent(path) : ""));
  if (!r.ok) { document.getElementById("list").textContent = "Cannot open this folder."; return; }
  const d = await r.json();
  document.getElementById("path").textContent = d.path;
  document.getElementById("total").textContent = fmt(d.size);
  const k = d.disk, used = k.total - k.free;  // free = space you can still write (excludes reserved blocks)
  document.getElementById("disktext").textContent =
    `Disk: ${fmt(used)} used of ${fmt(k.total)} \u2014 ${fmt(k.free)} free (${(k.free / k.total * 100).toFixed(1)}%)`;
  document.querySelector("#diskbar div").style.width = (used / k.total * 100) + "%";
  const up = document.getElementById("up");
  up.disabled = !d.parent;
  up.onclick = () => show(d.parent);
  const rows = d.items.map(it => {
    const pct = d.size ? it.size / d.size * 100 : 0;
    const row = document.createElement(it.dir ? "button" : "div");
    row.className = "row";
    row.style.background = `linear-gradient(90deg, var(--bar) ${pct}%, #1a1a1a ${pct}%)`;
    row.append(cell("size", fmt(it.size)), cell("pct", pct.toFixed(1) + "%"),
               cell("name", (it.dir ? "\\u{1F4C1} " : "") + it.name));
    if (it.dir) row.onclick = () => show(it.path);
    return row;
  });
  if (d.hidden) rows.push(cell("", `... and ${d.hidden} smaller items`));
  if (!rows.length) rows.push(cell("", "Empty folder."));
  document.getElementById("list").replaceChildren(...rows);
  window.scrollTo(0, 0);
}
show();
</script>
</html>
"""

if __name__ == "__main__":
    main()
