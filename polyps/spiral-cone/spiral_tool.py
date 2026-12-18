"""A small page for trying out spiral-cone polyp sizes. No code editing needed.

Run:  python3 spiral_tool.py     (opens your browser at http://127.0.0.1:8820/; Ctrl+C stops it)

Change a number and the flat pattern, the 3D sketch and the checks redraw in about two seconds.
You can download the SVG (true size, for the laser). Results are saved in tool-output/ next to this
script (not kept in git). It only listens on your own computer (127.0.0.1) and runs spiral_cone.py
for you, so the results match that script.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "tool-output")
PORT = int(os.environ.get("SPIRAL_TOOL_PORT", 8820))   # polyp tool 8800, skin tool 8765+; each tool has its own block
import spiral_cone as S

# (section, setting, label, unit, min, max, step)  -- all lengths in millimetres, except the fabric width (inches)
FIELDS = [
    ("Cone shape", "LENGTH", "Height (cuff line to tip)", "mm", 60, 800, 5),
    ("Cone shape", "BASE_DIAMETER", "Cuff line diameter", "mm", 50, 300, 1),
    ("Cone shape", "TIP_DIAMETER", "Flat tip diameter", "mm", 10, 150, 1),
    ("Cuff", "CUFF_HEIGHT", "Cuff height", "mm", 10, 150, 5),
    ("Cuff", "CUFF_IN_STRIP", "Separate cuff", "toggle", 0, 1, 1),
    ("Cuff", "CUFF_DIAMETER", "Open end diameter (separate cuff)", "mm", 40, 320, 1),
    ("Seams", "TWIST_ON", "Twisted seams", "toggle", 0, 1, 1),
    ("Seams", "TWIST_DEG", "Twist, cuff line to tip", "deg", -360, 360, 5),
    ("Seams", "UNDERLAP", "Underlap (holed half, inside)", "mm", 3, 30, 1),
    ("Seams", "LAP_OVER", "Fringe half past the stitch line", "mm", 1, 20, 0.5),
    ("Seams", "SEAM", "Tip and cuff seam allowance", "mm", 6, 25, 1),
    ("Seams", "FABRIC_WIDTH", "Fabric width (fit check)", "in", 20, 120, 1),
    ("Laser sheet", "LASER_BED_SHORT", "Laser bed, short side (24 in)", "mm", 100, 3000, 0.1),
    ("Laser sheet", "LASER_BED_LONG", "Laser bed, long side (36 in)", "mm", 100, 4000, 0.1),
    ("Frill", "FRILL_START", "Frill starts at (up from cuff line)", "mm", 0, 600, 5),
    ("Frill", "FRILL_END_FROM_TIP", "Frill ends at (distance from tip)", "mm", 0, 600, 5),
    ("Frill", "FRILL_LENGTH", "Fringe strand length", "mm", 15, 150, 5),
    ("Frill", "FRINGE_WIDTH", "Fringe strand width", "mm", 3, 25, 0.5),
    ("Frill", "FRILL_WAVE", "Fringe wave height (0 = straight)", "mm", 0, 10, 0.5),
    ("Frill", "FRILL_WAVE_LENGTH", "Fringe wave length", "mm", 10, 100, 5),
    ("Sacrificial strip", "SACRIFICE_STRIP_WIDTH", "Strip width (0 = none)", "mm", 0, 10, 0.5),
    ("Sacrificial strip", "SACRIFICE_CONNECTOR_WIDTH", "Bridge width", "mm", 0.5, 5, 0.5),
    ("Sacrificial strip", "SACRIFICE_CONNECTOR_LENGTH", "Bridge length", "mm", 0.5, 5, 0.5),
    ("Air holes", "AIR_HOLE_DIAMETER", "Hole diameter (0 = none)", "mm", 0, 3, 0.1),
    ("Air holes", "AIR_HOLE_SPACING", "Hole spacing", "mm", 2, 40, 0.5),
    ("Air holes", "AIR_HOLE_OFFSET", "Distance from the stitch line", "mm", 3, 40, 0.5),
    ("Tabs", "TAB_COUNT", "Tabs on the non-frill edge (0 = none)", "", 0, 12, 1),
    ("Tabs", "TAB_SIZE", "Tab width", "mm", 4, 30, 1),
    ("Tabs", "TAB_LENGTH", "Tab length", "mm", 3, 40, 1),
    ("Alignment", "PIN_HOLE_DIAMETER", "Pin hole diameter (0 = none)", "mm", 0, 4, 0.5),
    ("Alignment", "PIN_SPACING", "Pin station spacing", "mm", 15, 150, 5),
]
DEFAULTS = {k: getattr(S, k) for k in S.NAMES}
PAGE_DEFAULTS = dict(DEFAULTS, FABRIC_WIDTH=round(DEFAULTS["FABRIC_WIDTH"] / 25.4, 3))   # the page shows fabric width in inches
SNAPS = os.path.join(HERE, "snapshots")
KEEP = os.path.join(HERE, "last-settings.json")   # the settings on screen, so a refresh or reopening keeps them


def keep_settings(params):
    """Remember the settings that differ from the starting values (so a new version's new starting values still apply)."""
    try:
        keep = {}
        for _sec, name, *_ in FIELDS:
            v = float(params.get(name, PAGE_DEFAULTS[name]))
            if v == v and abs(v) <= 1e4 and v != PAGE_DEFAULTS[name]:
                keep[name] = v
        with open(KEEP + ".new", "w") as f:
            json.dump(keep, f)
        os.replace(KEEP + ".new", KEEP)
    except (OSError, ValueError, TypeError, AttributeError):
        pass                                           # never let this stop the tool


def last_settings():
    try:
        with open(KEEP) as f:
            d = json.load(f)
        return {name: float(d[name]) for _sec, name, *_ in FIELDS if name in d}
    except (OSError, ValueError, TypeError):
        return {}

LOCK = threading.Lock()


def run_pattern(params):
    """Make the pattern for these settings. Returns (folder name, result dict)."""
    clean = {}
    for _sec, name, *_ in FIELDS:
        v = float(params.get(name, PAGE_DEFAULTS[name]))
        if not (v == v) or abs(v) > 1e4:
            raise ValueError(f"{name} is not a sensible number")
        clean[name] = v * 25.4 if name == "FABRIC_WIDTH" else v     # the page gives inches, the pattern works in mm
    key = hashlib.sha1(json.dumps(clean, sort_keys=True).encode()).hexdigest()[:12]
    folder = os.path.join(OUT, key)
    with LOCK:                                   # the script keeps its settings in module variables
        for k, v in {**DEFAULTS, **clean}.items():
            setattr(S, k, v)
        info, text = S.make(folder, "spiral-cone")
    shown = text[:text.index("\nSettings:")] + "\n" + text[text.index("Results:"):]      # the settings stay in the .txt file, not on the page
    return key, {"text": shown, "warnings": info["warnings"], "seam": info["seam_total"], "turns": info["turns"], "sheets": len(info["sheets"])}


# --- asking where to save an export (the standard Mac "Save" window, started from here so it works in the app and in a browser)
SAVED = set()
LASTDIR = os.path.join(HERE, "snapshots", ".last-save-folder")


def remember_folder(d):
    try:
        os.makedirs(os.path.dirname(LASTDIR), exist_ok=True)
        open(LASTDIR, "w").write(d)
    except OSError:
        pass


def ask_save_path(default_name):
    """Show the Mac save dialog; returns the chosen path, or None if cancelled. Opens in the last folder used (first time: Downloads)."""
    folder = os.path.expanduser("~/Downloads")
    try:
        d = open(LASTDIR).read().strip()
        if os.path.isdir(d):
            folder = d
    except OSError:
        pass
    script = ('tell current application to activate\n'
              'set f to choose file name with prompt "Save the pattern as" default name (item 1 of argv) '
              'default location (POSIX file (item 2 of argv))\n'
              'return POSIX path of f')
    script = 'on run argv\n' + script + '\nend run'
    r = subprocess.run(["osascript", "-e", script, default_name, folder], capture_output=True, text=True)
    out = r.stdout.strip()
    return out if r.returncode == 0 and out else None


# --- saved snapshots (named sets of sizes, kept as small files in the snapshots/ folder)
def snap_names():
    if not os.path.isdir(SNAPS):
        return []
    files = [f for f in os.listdir(SNAPS) if f.endswith(".json")]
    files.sort(key=lambda f: os.path.getmtime(os.path.join(SNAPS, f)), reverse=True)
    return [f[:-5] for f in files]


def snap_clean(name):
    name = re.sub(r"[^A-Za-z0-9 _.()-]", "-", (name or "").strip())[:60].strip(" .")
    return name or time.strftime("snapshot %Y-%m-%d %H-%M-%S")


def snap_save(name, params):
    name = snap_clean(name)
    values = {}
    for _sec, k, *_ in FIELDS:
        values[k] = float(params.get(k, PAGE_DEFAULTS[k]))
    os.makedirs(SNAPS, exist_ok=True)
    with open(os.path.join(SNAPS, name + ".json"), "w") as f:
        json.dump({"name": name, "saved": time.strftime("%Y-%m-%d %H:%M"), "params": values}, f, indent=1)
    return name


def snap_load(name):
    name = snap_clean(name)
    path = os.path.join(SNAPS, name + ".json")
    if not os.path.isfile(path):
        return None
    return json.load(open(path))["params"]


# --- version label and Refresh (same as the skin tool's)
def git(*args, timeout=60):
    """Run a git command in THIS folder. Returns (ok, text)."""
    try:
        r = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def version():
    """Which branch and last change this copy is on (shown in the top bar)."""
    ok, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if not ok:
        return dict(git=False)
    _, line = git("log", "-1", "--format=%h|%cs|%s")
    sha, date, subject = (line.split("|", 2) + ["", "", ""])[:3]
    _, dirty = git("status", "--porcelain", "--untracked-files=no")
    return dict(git=True, branch=branch, sha=sha, date=date, subject=subject, edited=bool(dirty))


def refresh_code():
    """Pull newer changes from GitHub if that is safe, install any new libraries. The caller then restarts the
    tool so whatever is in the folder (pulled, or edited here) is what runs."""
    log = []
    ok, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if ok and branch != "HEAD":
        fetched, _ = git("fetch", "--prune", "origin", timeout=30)
        if not fetched:
            log.append("Could not reach GitHub, so I used the files already on this computer.")
        else:
            has_remote = git("rev-parse", "--verify", "--quiet", f"origin/{branch}")[0]
            _, behind = git("rev-list", "--count", f"HEAD..origin/{branch}") if has_remote else (False, "0")
            if has_remote and behind.isdigit() and int(behind) > 0:
                merged, out = git("merge", "--ff-only", f"origin/{branch}")
                log.append(f"Pulled {behind} new change(s) from GitHub." if merged else
                           "GitHub has newer changes but they would clash with changes here, so I left them. " + out[-200:])
            else:
                log.append("Nothing new on GitHub.")
    req = os.path.join(HERE, "requirements.txt")
    if os.path.exists(req):
        pip = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "-r", req], cwd=HERE, capture_output=True, text=True)
        if pip.returncode != 0:
            log.append("(The library check failed: " + pip.stderr.strip()[-200:] + ")")
    return True, " ".join(log)


def restart_soon():
    def go():
        time.sleep(1.0)
        os.execv(sys.executable, [sys.executable] + sys.argv)
    threading.Thread(target=go, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype, extra=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            meta = dict(fields=FIELDS, defaults=PAGE_DEFAULTS, last=last_settings())
            self.send(200, PAGE.replace("__META__", json.dumps(meta)), "text/html; charset=utf-8")
        elif path == "/api/version":
            self.send(200, json.dumps(version()), "application/json")
        elif path == "/api/snapshots":
            self.send(200, json.dumps(snap_names()), "application/json")
        elif path == "/api/snapshot":
            p = snap_load(parse_qs(urlparse(self.path).query).get("name", [""])[0])
            self.send(200 if p else 404, json.dumps(p or {"error": "No such snapshot."}), "application/json")
        elif path.startswith("/out/"):
            parts = path.split("/")[2:]
            ok = len(parts) == 2 and re.fullmatch(r"[0-9a-f]{12}", parts[0]) and re.fullmatch(r"spiral-cone(-detailed|-outline\d?)?\.(png|svg|dxf|pdf|txt)|spiral-cone-3d\.(png|bin)", parts[1])
            f = os.path.join(OUT, *parts) if ok else None
            if f and os.path.isfile(f):
                ext = f.rsplit(".", 1)[-1]
                ctype = {"png": "image/png", "svg": "image/svg+xml", "dxf": "application/dxf", "pdf": "application/pdf", "txt": "text/plain"}.get(ext, "application/octet-stream")
                extra = None
                if ext in ("svg", "dxf", "pdf") and "dl=1" in self.path:      # named: the saved snapshot name + _detailed or _outline + units
                    nm = snap_clean(parse_qs(urlparse(self.path).query).get("name", [""])[0]).replace(" ", "_")
                    view = "outline" if "-outline" in parts[1] else "detailed"
                    extra = {"Content-Disposition": f'attachment; filename="{nm}_{view}_mm.{ext}"'}
                self.send(200, open(f, "rb").read(), ctype, extra)
            else:
                self.send(404, "not found", "text/plain")
        else:
            self.send(404, "not found", "text/plain")

    def do_POST(self):
        path = urlparse(self.path).path
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if path == "/api/keep":
            keep_settings(body.get("params"))
            self.send(200, "{}", "application/json")
        elif path == "/api/refresh":
            if body.get("params"):
                keep_settings(body["params"])
            ok, log = refresh_code()
            self.send(200, json.dumps({"ok": ok, "log": log}), "application/json")
            if ok:
                restart_soon()
        elif path == "/api/export":                  # ask where to save (Mac save dialog), then copy the file there
            try:
                key, view, ext = str(body.get("key", "")), str(body.get("view", "")), str(body.get("ext", ""))
                if not (re.fullmatch(r"[0-9a-f]{12}", key) and view in ("detailed", "outline") and ext in ("pdf", "dxf", "svg")):
                    raise ValueError("bad request")
                sheet = int(body.get("sheet", 1))
                if not 1 <= sheet <= 9:
                    raise ValueError("bad request")
                src = os.path.join(OUT, key, f"spiral-cone-{view}{sheet if sheet > 1 else ''}.{ext}")
                more = view == "outline" and (sheet > 1 or os.path.isfile(os.path.join(OUT, key, f"spiral-cone-outline2.{ext}")))
                nm = snap_clean(body.get("name", "")).replace(" ", "_")
                dest = ask_save_path(f"{nm}_{view}{f'_sheet{sheet}' if more else ''}_mm.{ext}")
                if not dest:
                    self.send(200, json.dumps({"cancelled": True}), "application/json")
                    return
                if not dest.lower().endswith("." + ext):
                    dest += "." + ext
                shutil.copyfile(src, dest)
                SAVED.add(os.path.realpath(dest))
                remember_folder(os.path.dirname(dest))
                self.send(200, json.dumps({"ok": True, "file": os.path.basename(dest), "folder": os.path.dirname(dest), "path": dest}), "application/json")
            except (ValueError, OSError) as e:
                self.send(400, json.dumps({"error": f"Could not save the file: {e}"}), "application/json")
        elif path == "/api/reveal":                  # show a file this tool saved in Finder
            p = os.path.realpath(str(body.get("path", "")))
            if p in SAVED and os.path.isfile(p):
                subprocess.run(["open", "-R", p])
            self.send(200, json.dumps({"ok": True}), "application/json")
        elif path == "/api/snapshot":
            name = snap_save(body.get("name"), body.get("params", {}))
            self.send(200, json.dumps({"name": name, "names": snap_names()}), "application/json")
        elif path == "/api/run":
            try:
                key, res = run_pattern(body.get("params", {}))
                keep_settings(body.get("params"))
                self.send(200, json.dumps({"key": key, **res}), "application/json")
            except (ValueError, SystemExit, TypeError) as e:
                self.send(400, json.dumps({"error": str(e) or "Those settings don't make a valid cone."}), "application/json")
        else:
            self.send(404, "not found", "text/plain")


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cone Worm</title>
<style>
  :root { --bg:#f6f4f1; --card:#fff; --ink:#222; --mute:#6b665f; --line:#ddd8d0; --accent:#c4492f; --blue:#2b6cb0; }
  @media (prefers-color-scheme: dark) { :root { --bg:#1b1a19; --card:#262523; --ink:#eee; --mute:#a59f96; --line:#3a3835; --accent:#e5694e; --blue:#6aa7e8; } }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.45 system-ui, sans-serif; }
  header { padding:10px 20px; border-bottom:1px solid var(--line); display:flex; gap:12px; align-items:center; flex-wrap:wrap; }
  header button { width:auto; margin:0; padding:5px 12px; }
  header h1 { margin:0; font-size:18px; } header p { margin:2px 0 0; color:var(--mute); font-size:13px; }
  main { display:grid; grid-template-columns: 330px 1fr; gap:16px; padding:16px; max-width:1500px; margin:0 auto; }
  @media (max-width: 860px) { main { grid-template-columns: 1fr; } }
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  .card h2 { margin:0 0 8px; font-size:15px; }
  .field { margin:8px 0; } .field label { display:flex; justify-content:space-between; font-weight:600; font-size:13px; }
  .field input[type=number] { width:78px; font:inherit; padding:2px 4px; border:1px solid var(--line); border-radius:5px; background:var(--bg); color:var(--ink); }
  .field input[type=range] { width:100%; accent-color:var(--accent); }
  .field small { color:var(--mute); display:block; line-height:1.3; }
  button { font:inherit; font-weight:600; padding:8px 12px; border-radius:7px; border:1px solid var(--accent); background:var(--accent); color:#fff; cursor:pointer; width:100%; margin-top:8px; }
  button.secondary { background:transparent; color:var(--accent); }
  .results { display:grid; gap:16px; align-content:start; }
  .results img { max-width:100%; height:auto; border-radius:6px; background:#fff; display:block; margin:6px auto; }
  pre { font:12.5px/1.4 ui-monospace, monospace; white-space:pre-wrap; margin:6px 0 0; color:var(--mute); }
  .warn { background:#fff3cd; color:#5c4400; border-radius:6px; padding:6px 10px; margin:6px 0; font-size:13px; }
  .status { font-size:13px; color:var(--mute); white-space:pre-wrap; font-family:ui-monospace, monospace; max-height:150px; overflow:auto; margin-top:6px; }
  .stale img { opacity:.35; } a { color:var(--blue); } .err { color:#c0392b; }
  .reset { background:none; border:none; color:var(--mute); text-decoration:underline; font-weight:400; width:auto; padding:0; margin:8px 0 0; }
  .sticky { position:sticky; top:0; z-index:5; }
  button:disabled { opacity:.4; cursor:default; }
  .viewer3d { background:#1c1b1a; border-radius:8px; margin-top:10px; } .viewer3d canvas { display:block; width:100%; height:640px; cursor:grab; touch-action:none; } .viewer3d canvas:active { cursor:grabbing; }
  .viewer3d img { display:block; max-width:520px; width:100%; margin:0 auto; background:none; }
  #xs { width:100%; height:520px; background:#1c1b1a; border-radius:8px; touch-action:none; margin-top:6px; user-select:none; } #xs text { font:11px system-ui, sans-serif; fill:#aaa; } #xs .pt { cursor:grab; } #xs .hd { cursor:ns-resize; }
  .saved { color:#2e8b57; font-weight:600; margin:6px 0; }
  .seg { display:inline-flex; border:1px solid var(--line); border-radius:8px; overflow:hidden; margin-bottom:8px; } .seg button { width:auto; margin:0; border:0; border-radius:0; background:var(--bg); color:var(--ink); padding:6px 14px; cursor:pointer; font:inherit; } .seg button.on { background:var(--ink); color:var(--bg); }
  dialog { border:1px solid var(--line); border-radius:10px; background:var(--bg); color:var(--ink); padding:16px; max-width:380px; } dialog input[type=text] { width:100%; box-sizing:border-box; font:inherit; padding:6px; margin-top:6px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); }
  .row { display:flex; gap:6px; margin-top:8px; } .row input { flex:1; min-width:0; font:inherit; padding:4px 6px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); } .row button { width:auto; margin:0; }
  #load { width:100%; margin-top:8px; font:inherit; padding:5px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); }
  .sw { display:inline-flex; align-items:center; gap:6px; font-weight:400; } .sw input { position:absolute; opacity:0; } .sw .track { width:36px; height:20px; border-radius:10px; background:var(--line); position:relative; transition:.15s; } .sw .track::after { content:''; position:absolute; top:2px; left:2px; width:16px; height:16px; border-radius:50%; background:#fff; transition:.15s; } .sw input:checked + .track { background:var(--accent); } .sw input:checked + .track::after { left:18px; }
  .derived { font-size:13px; color:var(--mute); }
</style></head><body>
<header><h1>Cone worm</h1><span class="derived">Cone worm in two identical halves with built-in fringe. Sizes in millimetres. Type them, press Rebuild, pick Detailed or Laser cut, save the PDF for the laser.</span>
  <span id="ver" class="derived" style="margin-left:auto"></span>
  <button id="refresh-btn" title="Load the newest version of the tool (anything Claude changed or pushed)">Refresh tool</button>
  <span id="refresh-msg" class="derived"></span></header>
<main>
  <div>
    <div class="card sticky">
      <button id="rebuild" disabled>Rebuild</button>
      <button class="reset" id="reset">Reset to the starting values</button>
      <div class="row"><input type="text" id="snapname" placeholder="Snapshot name (optional)" maxlength="60"><button id="save" class="secondary">Save</button></div>
      <select id="load"><option value="">Load a snapshot...</option></select>
      <div id="snapmsg" class="derived"></div></div>
    <div id="sections"></div>
  </div>
  <div class="results">
    <div class="card"><h2>Cross-section <span class="derived">Drag the points: the tip (height and width), the cuff line (width), the cuff bottom (height, and width if the cuff is separate) and the two orange squares (where the frill starts and ends). The numbers on the left follow, and it rebuilds when you let go.</span></h2>
      <svg id="xs" viewBox="0 0 640 520" preserveAspectRatio="xMidYMid meet"></svg></div>
    <div class="card" id="card"><h2>Pattern <span id="busy" class="derived"></span></h2>
      <div id="warnings"></div>
      <div class="seg"><button id="v-detailed" class="on" type="button">Detailed</button><button id="v-outline" type="button">Laser cut</button></div>
      <img id="pic" alt="">
      <div id="pic3dbox"><div class="viewer3d"><canvas id="gl3d" title="Drag to spin, scroll to zoom, double-click to reset"></canvas><img id="pic3d" alt="" style="display:none"></div><p class="derived"><b>Drag to spin, scroll to zoom, double-click to reset.</b> The finished cone, inflated: a picture, not a simulation. Two halves lapped together, the flat tip sewn straight across, and each half's fringe blown out over the other. No motion.</p></div>
      <p id="dlhelp" class="derived"></p>
      <p><a id="pdf" href="#">Save PDF</a> &nbsp; <a id="dxf" href="#">Save DXF</a> &nbsp; <a id="svg" href="#">Save SVG</a></p>
      <div id="dlmsg" class="derived"></div>
      <dialog id="dlg"><form method="dialog" id="dlgform"><h2>Name this snapshot</h2>
        <p class="derived">Every new pattern is saved as a snapshot before its first export, so you can come back to it. The name goes at the start of the file name; later exports of the same settings reuse it.</p>
        <input type="text" id="dlgname" maxlength="60" placeholder="e.g. test cone 1" autocomplete="off">
        <div id="dlgwarn" class="derived"></div>
        <div class="row"><button type="submit" id="dlgok" disabled>Save and export</button><button type="button" id="dlgcancel" class="secondary">Cancel</button></div></form></dialog>
      <pre id="text"></pre></div>
  </div>
</main>
<script>
const META = __META__;
const $ = id => document.getElementById(id);
const vals = {...META.defaults, ...META.last};   // where you left off
let seq = 0;
const secs = {};
var XS = {W: 640, H: 520, ml: 60, mr: 40, mt: 24, mb: 40}, xsFrozen = null, xsDrag = null;
let sheets = 1, built = '', curKey = '', snapNames = [], view = 'detailed', named = null;   // named = {cfg, name}: the settings that already have a saved snapshot name

function refreshBtn() { $('rebuild').disabled = JSON.stringify(vals) === built; greyOut(); drawProfile(); }
for (const [sec, name, label, unit, lo, hi, step] of META.fields) {
  if (!secs[sec]) { const c = document.createElement('div'); c.className = 'card'; c.style.marginTop = '12px'; c.innerHTML = `<h2>${sec}</h2>`; $('sections').appendChild(c); secs[sec] = c; }
  const d = document.createElement('div'); d.className = 'field';
  if (unit === 'toggle') {          // Yes/No switch. "Separate cuff" is stored the other way round (CUFF_IN_STRIP = 0 means yes)
    const on = name === 'CUFF_IN_STRIP' ? 0 : 1;
    d.innerHTML = `<label>${label}<span class="sw"><span id="t-${name}-txt"></span><input type="checkbox" id="n-${name}"><span class="track"></span></span></label>`;
    secs[sec].appendChild(d);
    const cb = d.querySelector('input');
    const show = () => { cb.checked = vals[name] === on; $('t-' + name + '-txt').textContent = cb.checked ? 'Yes' : 'No'; };
    show();
    cb.onchange = () => { vals[name] = cb.checked ? on : 1 - on; show(); refreshBtn(); };
    continue;
  }
  d.innerHTML = `<label>${label}<span><input type="number" id="n-${name}" min="${lo}" max="${hi}" step="${step}"> ${unit}</span></label>`;
  secs[sec].appendChild(d);
  const n = d.querySelector('input');
  n.value = +(+vals[name]).toFixed(3);
  n.oninput = () => { if (n.value !== '') { vals[name] = parseFloat(n.value); refreshBtn(); } };
  n.onkeydown = e => { if (e.key === 'Enter' && !$('rebuild').disabled) run(); };
}
function sync() {
  for (const [, name, , unit] of META.fields) {
    const el = $('n-' + name);
    if (unit === 'toggle') { el.checked = vals[name] === (name === 'CUFF_IN_STRIP' ? 0 : 1); $('t-' + name + '-txt').textContent = el.checked ? 'Yes' : 'No'; }
    else el.value = +(+vals[name]).toFixed(3);
  }
  greyOut(); drawProfile();
}
function greyOut() {                 // boxes that do nothing right now are greyed out
  const grey = {TWIST_DEG: !vals.TWIST_ON, CUFF_DIAMETER: vals.CUFF_IN_STRIP === 1};
  for (const [name, off] of Object.entries(grey)) { const el = $('n-' + name); if (el) { el.disabled = off; el.closest('.field').style.opacity = off ? .4 : 1; } }
}
// ---- cross-section: drag the points to shape the cone, the cuff and where the frill runs
function xsPts(v) {
  const rTip = v.TIP_DIAMETER / 2, rBase = v.BASE_DIAMETER / 2;
  const rOpen = v.CUFF_IN_STRIP === 1 ? rBase + (rBase - rTip) * v.CUFF_HEIGHT / v.LENGTH : v.CUFF_DIAMETER / 2;
  return {open: [-v.CUFF_HEIGHT, rOpen], base: [0, rBase], tip: [v.LENGTH, rTip]};
}
function xsGeom(v) {
  if (xsFrozen) return xsFrozen;
  const P = xsPts(v), rmax = Math.max(P.open[1], P.base[1]) + 30, span = v.LENGTH + v.CUFF_HEIGHT;
  const sc = Math.min((XS.W - XS.ml - XS.mr) / (2 * rmax), (XS.H - XS.mt - XS.mb) / (span * 1.02));
  return {sc, cx: XS.ml + (XS.W - XS.ml - XS.mr) / 2, z0: XS.H - XS.mb - v.CUFF_HEIGHT * sc};
}
function drawProfile() {
  const svg = $('xs'); if (!svg) return;
  const v = vals; if (!(v.LENGTH > 0 && v.BASE_DIAMETER > 0 && v.TIP_DIAMETER >= 0 && v.CUFF_HEIGHT >= 0)) return;
  const P = xsPts(v), g = xsGeom(v), X = r => g.cx + r * g.sc, Y = z => g.z0 - z * g.sc;
  let h = '';
  const step = v.LENGTH > 400 ? 100 : 50;
  for (let z = 0; z <= v.LENGTH + 0.1; z += step) h += `<line x1="${XS.ml - 8}" x2="${XS.W - XS.mr}" y1="${Y(z)}" y2="${Y(z)}" stroke="#fff" stroke-opacity=".08"/><text x="${XS.ml - 12}" y="${Y(z) + 4}" text-anchor="end">${z}</text>`;
  h += `<line x1="${g.cx}" x2="${g.cx}" y1="${Y(P.open[0])}" y2="${Y(v.LENGTH)}" stroke="#888" stroke-dasharray="6 5"/>`;
  const side = s => `M${X(s * P.open[1])} ${Y(P.open[0])} L${X(s * P.base[1])} ${Y(0)} L${X(s * P.tip[1])} ${Y(v.LENGTH)}`;
  h += `<path d="${side(-1)}" fill="none" stroke="#6aa7e8" stroke-opacity=".55" stroke-width="2"/><path d="${side(1)}" fill="none" stroke="#6aa7e8" stroke-width="2.5"/>`;
  h += `<line x1="${X(-P.tip[1])}" x2="${X(P.tip[1])}" y1="${Y(v.LENGTH)}" y2="${Y(v.LENGTH)}" stroke="#bbb" stroke-width="2"/>`;
  h += `<line x1="${X(-P.base[1])}" x2="${X(P.base[1])}" y1="${Y(0)}" y2="${Y(0)}" stroke="#bbb" stroke-dasharray="3 3"/><text x="${X(-P.base[1]) - 8}" y="${Y(0) + 4}" text-anchor="end">cuff line</text>`;
  const rAt = z => P.base[1] + (P.tip[1] - P.base[1]) * z / v.LENGTH;
  const z1 = v.FRILL_START, z2 = v.LENGTH - v.FRILL_END_FROM_TIP;
  if (z2 > z1) h += `<line x1="${X(rAt(z1)) + 10}" y1="${Y(z1)}" x2="${X(rAt(z2)) + 10}" y2="${Y(z2)}" stroke="#e5694e" stroke-width="4" stroke-opacity=".8"/>`;
  for (const [id, z, word] of [['f1', z1, 'frill starts'], ['f2', z2, 'frill ends']])
    h += `<rect class="hd" data-id="${id}" x="${X(rAt(z)) + 4}" y="${Y(z) - 6}" width="12" height="12" fill="#e5694e" stroke="#1c1b1a"/><text x="${X(rAt(z)) + 22}" y="${Y(z) + 4}">${word} ${Math.round(z)}</text>`;
  const dot = (id, z, r, fill, label, dy) => `<circle class="pt" data-id="${id}" cx="${X(-r)}" cy="${Y(z)}" r="8" fill="${fill}" stroke="#1c1b1a" stroke-width="2"/><circle cx="${X(r)}" cy="${Y(z)}" r="4" fill="${fill}" fill-opacity=".4"/><text x="${X(-r) - 12}" y="${Y(z) + dy}" text-anchor="end" fill="#eee">${label}</text>`;
  h += dot('tip', v.LENGTH, P.tip[1], '#ff6a5c', `tip: Ø${Math.round(v.TIP_DIAMETER)}, ${Math.round(v.LENGTH)} up`, -8);
  h += dot('base', 0, P.base[1], '#ffffff', `Ø${Math.round(v.BASE_DIAMETER)}`, -10);
  h += dot('open', P.open[0], P.open[1], '#ff6a5c', `cuff: Ø${Math.round(P.open[1] * 2)}, ${Math.round(v.CUFF_HEIGHT)} tall`, 18);
  svg.innerHTML = h;
}
$('xs').addEventListener('pointerdown', e => {
  const t = e.target.closest('[data-id]'); if (!t) return;
  xsFrozen = xsGeom(vals); xsDrag = t.dataset.id; $('xs').setPointerCapture(e.pointerId);      // keep the scale still while dragging
  e.preventDefault();
});
$('xs').addEventListener('pointermove', e => {
  if (!xsDrag) return;
  const svg = $('xs'), pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
  const q = pt.matrixTransform(svg.getScreenCTM().inverse()), g = xsFrozen;
  const z = (g.z0 - q.y) / g.sc, d = Math.abs((q.x - g.cx) / g.sc) * 2;
  const clamp = (x, a, b) => Math.round(Math.min(Math.max(x, a), b));
  if (xsDrag === 'tip') { vals.LENGTH = clamp(z, 60, 800); vals.TIP_DIAMETER = clamp(d, 10, vals.BASE_DIAMETER - 5); }
  else if (xsDrag === 'base') vals.BASE_DIAMETER = clamp(d, Math.max(50, vals.TIP_DIAMETER + 5), 300);
  else if (xsDrag === 'open') { vals.CUFF_HEIGHT = clamp(-z, 10, 150); if (vals.CUFF_IN_STRIP !== 1) vals.CUFF_DIAMETER = clamp(d, 40, 320); }
  else if (xsDrag === 'f1') vals.FRILL_START = clamp(z, 0, vals.LENGTH - vals.FRILL_END_FROM_TIP - 20);
  else if (xsDrag === 'f2') vals.FRILL_END_FROM_TIP = clamp(vals.LENGTH - z, 0, vals.LENGTH - vals.FRILL_START - 20);
  sync(); refreshBtn();
});
function xsEnd() { if (!xsDrag) return; xsDrag = null; xsFrozen = null; drawProfile(); if (!$('rebuild').disabled) run(); }
$('xs').addEventListener('pointerup', xsEnd); $('xs').addEventListener('pointercancel', xsEnd);
greyOut(); drawProfile();
$('reset').onclick = () => { Object.assign(vals, META.defaults); sync(); run(); };
$('rebuild').onclick = () => run();
// remember what is typed even before Rebuild is pressed
window.addEventListener('change', () => fetch('/api/keep', {method: 'POST', body: JSON.stringify({params: vals})}).catch(() => {}));
async function loadSnaps(select) {
  const names = await fetch('/api/snapshots').then(r => r.json()).catch(() => []);
  snapNames = names;
  $('load').innerHTML = '<option value="">Load a snapshot...</option>' + names.map(n => `<option>${n.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</option>`).join('');
  if (select) $('load').value = select;
}
$('save').onclick = async () => {
  const r = await fetch('/api/snapshot', {method: 'POST', body: JSON.stringify({name: $('snapname').value, params: vals})}).then(x => x.json()).catch(() => null);
  if (!r) { $('snapmsg').textContent = 'Could not save.'; return; }
  named = {cfg: JSON.stringify(vals), name: r.name}; $('snapmsg').textContent = 'Saved "' + r.name + '".'; $('snapname').value = ''; loadSnaps(r.name);
};
$('load').onchange = async () => {
  const name = $('load').value; if (!name) return;
  const p = await fetch('/api/snapshot?name=' + encodeURIComponent(name)).then(x => x.ok ? x.json() : null).catch(() => null);
  if (!p) { $('snapmsg').textContent = 'Could not load "' + name + '".'; return; }
  Object.assign(vals, META.defaults, p); named = {cfg: JSON.stringify(vals), name}; sync(); $('snapmsg').textContent = 'Loaded "' + name + '".'; run();
};
loadSnaps();
async function run() {
  const me = ++seq, sent = JSON.stringify(vals); $('busy').textContent = 'building...'; $('rebuild').disabled = true;
  const r = await fetch('/api/run', {method: 'POST', body: JSON.stringify({params: vals})}).then(x => x.json()).catch(() => ({error: 'Lost the connection to the tool.'}));
  if (me !== seq) return;
  $('busy').textContent = '';
  if (r.error) { $('warnings').innerHTML = '<div class="warn err">' + r.error + '</div>'; refreshBtn(); return; }
  $('warnings').innerHTML = ''; $('card').classList.remove('stale');
  built = sent; refreshBtn();
  curKey = r.key; sheets = r.sheets; showView();
  $('text').textContent = r.text;
}

// Downloads: name and save a snapshot of the built pattern first (the name goes into the file name)
let wantExt = '';
const HELP = {detailed: 'Exports every line shown (cut, stitch lines, cuff line, labels), true size in mm, no scales or grid.',
              outline: 'Exports only the cut lines the laser follows (outlines, fringe gaps, air and pin holes), true size in mm, no scales or grid.'};
// ---- the spinnable 3D view (plain WebGL, nothing to install or download)
const G3 = {az: -62, el: 20, zoom: 1, n: 0, key: '', gl: null};
function init3d() {
  const gl = $('gl3d').getContext('webgl', {antialias: true}); if (!gl) return false;
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const p = gl.createProgram();
  gl.attachShader(p, sh(gl.VERTEX_SHADER, `attribute vec3 pos, nrm; attribute float grey; uniform vec3 R, U, C, mid; uniform vec3 sc; varying float v;
    void main() { vec3 q = pos - mid; vec3 L = normalize(C * .55 + U * .85 - R * .55);
      v = clamp(grey * (.5 + .5 * abs(dot(nrm, L))), 0., 1.); gl_Position = vec4(dot(q, R) * sc.x, dot(q, U) * sc.y, -dot(q, C) * sc.z, 1.); }`));
  gl.attachShader(p, sh(gl.FRAGMENT_SHADER, 'precision mediump float; varying float v; void main() { gl_FragColor = vec4(v, v, v, 1.); }'));
  gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return false;
  gl.useProgram(p);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  for (const [name, size, off] of [['pos', 3, 0], ['nrm', 3, 12], ['grey', 1, 24]]) {
    const at = gl.getAttribLocation(p, name); gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, size, gl.FLOAT, false, 28, off);
  }
  gl.enable(gl.DEPTH_TEST); G3.gl = gl; G3.u = n => gl.getUniformLocation(p, n);
  return true;
}
function paint3d() {
  const gl = G3.gl, cv = $('gl3d'); if (!gl || !G3.n || !cv.clientWidth) return;
  const d = window.devicePixelRatio || 1, w = Math.round(cv.clientWidth * d), h = Math.round(cv.clientHeight * d);
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
  gl.viewport(0, 0, w, h); gl.clearColor(28 / 255, 27 / 255, 26 / 255, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const a = G3.az * Math.PI / 180, e = G3.el * Math.PI / 180;
  const C = [Math.cos(e) * Math.cos(a), Math.cos(e) * Math.sin(a), Math.sin(e)], R = [-Math.sin(a), Math.cos(a), 0];
  const U = [C[1] * R[2] - C[2] * R[1], C[2] * R[0] - C[0] * R[2], C[0] * R[1] - C[1] * R[0]];
  const s = G3.zoom * Math.min(w, h) / (2 * G3.rad * 1.02);                 // pixels per mm
  gl.uniform3fv(G3.u('C'), C); gl.uniform3fv(G3.u('R'), R); gl.uniform3fv(G3.u('U'), U); gl.uniform3fv(G3.u('mid'), G3.mid);
  gl.uniform3f(G3.u('sc'), 2 * s / w, 2 * s / h, 1 / (G3.rad * 2));
  gl.drawArrays(gl.TRIANGLES, 0, G3.n);
}
async function load3d() {
  const key = curKey; if (G3.key === key) { paint3d(); return; }
  if (!G3.gl && !init3d()) { $('gl3d').style.display = 'none'; $('pic3d').style.display = ''; $('pic3d').src = '/out/' + key + '/spiral-cone-3d.png'; return; }
  const buf = await fetch('/out/' + key + '/spiral-cone-3d.bin').then(r => r.ok ? r.arrayBuffer() : null).catch(() => null);
  if (!buf || key !== curKey) return;
  const f = new Float32Array(buf), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  for (let i = 0; i < f.length; i += 7) for (let j = 0; j < 3; j++) { lo[j] = Math.min(lo[j], f[i + j]); hi[j] = Math.max(hi[j], f[i + j]); }
  G3.mid = lo.map((v, j) => (v + hi[j]) / 2);
  G3.rad = 0;                                                             // furthest point from the middle, so it never clips while spinning
  for (let i = 0; i < f.length; i += 7) G3.rad = Math.max(G3.rad, Math.hypot(f[i] - G3.mid[0], f[i + 1] - G3.mid[1], f[i + 2] - G3.mid[2]));
  G3.gl.bufferData(G3.gl.ARRAY_BUFFER, f, G3.gl.STATIC_DRAW);
  G3.n = f.length / 7; G3.key = key; paint3d();
}
{ const cv = $('gl3d'); let last = null;
  cv.addEventListener('pointerdown', e => { last = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); e.preventDefault(); });
  cv.addEventListener('pointermove', e => { if (!last) return; G3.az -= (e.clientX - last[0]) * .5; G3.el = Math.max(-85, Math.min(85, G3.el + (e.clientY - last[1]) * .5)); last = [e.clientX, e.clientY]; paint3d(); });
  cv.addEventListener('pointerup', () => last = null); cv.addEventListener('pointercancel', () => last = null);
  cv.addEventListener('wheel', e => { e.preventDefault(); G3.zoom = Math.max(.5, Math.min(8, G3.zoom * Math.exp(-e.deltaY * .002))); paint3d(); }, {passive: false});
  cv.addEventListener('dblclick', () => { G3.az = -62; G3.el = 20; G3.zoom = 1; paint3d(); });
  window.addEventListener('resize', paint3d); }
function showView() {
  $('v-detailed').classList.toggle('on', view === 'detailed'); $('v-outline').classList.toggle('on', view === 'outline');
  if (curKey) { $('pic').src = '/out/' + curKey + '/spiral-cone' + (view === 'outline' ? '-outline' : '') + '.png'; load3d(); }
  $('pic3dbox').style.display = view === 'detailed' ? '' : 'none';
  paint3d();
  $('dlhelp').textContent = HELP[view] + (view === 'outline' && sheets > 1 ? ' These pieces need ' + sheets + ' sheets: the save window opens once for each.' : '');
}
$('v-detailed').onclick = () => { view = 'detailed'; showView(); };
$('v-outline').onclick = () => { view = 'outline'; showView(); };
showView();
function askName(ext) {
  if (!curKey) return;
  wantExt = ext;
  if (named && named.cfg === built) { fetchFile(named.name); return; }      // already named: no question, just download $('dlgname').value = ''; $('dlgok').disabled = true; $('dlgwarn').textContent = '';
  $('dlg').showModal(); $('dlgname').focus();
}
$('pdf').onclick = e => { e.preventDefault(); askName('pdf'); };
$('dxf').onclick = e => { e.preventDefault(); askName('dxf'); };
$('svg').onclick = e => { e.preventDefault(); askName('svg'); };
$('dlgcancel').onclick = () => $('dlg').close();
$('dlgname').oninput = () => {
  const v = $('dlgname').value.trim(); $('dlgok').disabled = !v;
  $('dlgwarn').textContent = snapNames.includes(v) ? 'A snapshot with this name exists and will be replaced.' : '';
};
$('dlgform').onsubmit = async e => {
  e.preventDefault();
  const name = $('dlgname').value.trim(); if (!name) return;
  const r = await fetch('/api/snapshot', {method: 'POST', body: JSON.stringify({name, params: JSON.parse(built)})}).then(x => x.json()).catch(() => null);
  if (!r) { $('dlgwarn').textContent = 'Could not save the snapshot, so nothing was downloaded.'; return; }
  named = {cfg: built, name: r.name};
  $('dlg').close(); $('snapmsg').textContent = 'Saved "' + r.name + '".'; loadSnaps(r.name);
  fetchFile(r.name);
};
async function fetchFile(name) {
  const msg = $('dlmsg'), key = curKey, v = view, ext = wantExt, count = v === 'outline' ? sheets : 1, done = [];
  let last = null;
  for (let sheet = 1; sheet <= count; sheet++) {
    msg.className = 'derived';
    msg.textContent = 'Choose where to save ' + (count > 1 ? 'sheet ' + sheet + ' of ' + count : 'the file') + ' in the window that opened...';
    const r = await fetch('/api/export', {method: 'POST', body: JSON.stringify({key, view: v, ext, name, sheet})}).then(x => x.json()).catch(() => ({error: 'Lost the connection to the tool.'}));
    if (r.error) { msg.className = 'warn err'; msg.textContent = r.error; return; }
    if (r.cancelled) { msg.className = 'derived'; msg.textContent = done.length ? 'Cancelled. Only saved: ' + done.join(', ') + '.' : 'Not saved (you cancelled the save window).'; return; }
    done.push(r.file); last = r;
  }
  msg.className = 'saved'; msg.textContent = '';
  msg.append('Saved ' + done.join(' and ') + ' in ' + last.folder + '. ');
  const b = document.createElement('a'); b.href = '#'; b.textContent = 'Show in Finder';
  b.onclick = e => { e.preventDefault(); fetch('/api/reveal', {method: 'POST', body: JSON.stringify({path: last.path})}); };
  msg.append(b);
}
fetch('/api/version').then(r => r.json()).then(v => {
  if (v.git) $('ver').textContent = 'branch ' + v.branch + ' · ' + v.date + ' · ' + v.subject + (v.edited ? ' · (edited here, not saved to git)' : '');
}).catch(() => {});
$('refresh-btn').onclick = async () => {
  const btn = $('refresh-btn'), msg = $('refresh-msg');
  btn.disabled = true; msg.textContent = 'Refreshing...';
  const r = await fetch('/api/refresh', {method: 'POST', body: JSON.stringify({params: vals})}).then(x => x.json()).catch(() => ({ok: false, log: 'Lost the connection.'}));
  if (!r.ok) { msg.textContent = r.log; btn.disabled = false; return; }
  msg.textContent = (r.log || '') + ' Restarting...';
  await new Promise(res => setTimeout(res, 2000));
  for (let i = 0; i < 60; i++) {
    try { const v = await fetch('/api/version', {cache: 'no-store'}); if (v.ok) { location.reload(); return; } } catch (e) {}
    await new Promise(res => setTimeout(res, 500));
  }
  msg.textContent = 'The tool did not come back. Close the window and open it again.'; btn.disabled = false;
};
run();
</script></body></html>
"""


def main():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Port {PORT} is already in use, probably by another copy of this tool. Open http://127.0.0.1:{PORT}/")
        raise SystemExit(1)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Spiral-cone tool running at {url}   (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
