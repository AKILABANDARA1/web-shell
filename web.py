#!/usr/bin/env python3
"""
Minimal Flask web terminal: type a command in the browser, run it on this
machine, see the output.

Setup (macOS):
    python3 -m venv venv
    source venv/bin/activate
    pip install flask
    python3 web_terminal.py

Then open the URL printed in the terminal.

WARNING: this executes arbitrary shell commands as the user running the
script. It binds to 127.0.0.1 only and requires a per-launch token. Do not
change HOST to 0.0.0.0 or put it behind a proxy unless you add real
authentication and TLS.
"""

import os
import secrets
import subprocess

from flask import Flask, abort, jsonify, render_template_string, request

HOST = "127.0.0.1"
PORT = 8080
TIMEOUT_SECONDS = 30

# Random token generated at each launch. The page sends it back in a header,
# which stops other websites open in your browser from submitting commands
# to this app (CSRF / DNS rebinding).
TOKEN = secrets.token_urlsafe(32)

app = Flask(__name__)

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Web Terminal</title>
<style>
  body { background:#111; color:#ddd; font-family: Menlo, Monaco, monospace;
         max-width: 900px; margin: 40px auto; padding: 0 16px; }
  form { display:flex; gap:8px; }
  input { flex:1; padding:10px; background:#1c1c1c; color:#eee;
          border:1px solid #444; border-radius:4px; font:inherit; }
  button { padding:10px 20px; background:#2d6cdf; color:#fff; border:0;
           border-radius:4px; font:inherit; cursor:pointer; }
  button:disabled { opacity:.5; cursor:wait; }
  pre { background:#000; padding:14px; border-radius:4px; min-height:300px;
        white-space:pre-wrap; word-break:break-word; }
  .cmd { color:#6cf; } .err { color:#f77; } .meta { color:#888; }
</style>
</head>
<body>
<h2>Web Terminal</h2>
<form id="f">
  <input id="cmd" placeholder="e.g. ls -la" autocomplete="off" autofocus>
  <button id="run" type="submit">Run</button>
</form>
<pre id="out"></pre>
<script>
const TOKEN = {{ token|tojson }};
const out = document.getElementById("out");
const cmd = document.getElementById("cmd");
const btn = document.getElementById("run");

function add(text, cls) {
  const s = document.createElement("span");
  if (cls) s.className = cls;
  s.textContent = text;
  out.appendChild(s);
  out.scrollTop = out.scrollHeight;
}

document.getElementById("f").addEventListener("submit", async (e) => {
  e.preventDefault();
  const command = cmd.value.trim();
  if (!command) return;
  btn.disabled = true;
  add("$ " + command + "\\n", "cmd");
  try {
    const r = await fetch("/run", {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-Token": TOKEN},
      body: JSON.stringify({command})
    });
    const d = await r.json();
    if (d.stdout) add(d.stdout);
    if (d.stderr) add(d.stderr, "err");
    add("[exit code: " + d.returncode + "]\\n\\n", "meta");
  } catch (err) {
    add("Request failed: " + err + "\\n\\n", "err");
  }
  btn.disabled = false;
  cmd.value = "";
  cmd.focus();
});
</script>
</body>
</html>
"""


@app.route("/")
def index():
    if not secrets.compare_digest(request.args.get("token", ""), TOKEN):
        abort(403)
    return render_template_string(PAGE, token=TOKEN)


@app.route("/run", methods=["POST"])
def run():
    if not secrets.compare_digest(request.headers.get("X-Token", ""), TOKEN):
        abort(403)

    data = request.get_json(silent=True) or {}
    command = (data.get("command") or "").strip()
    if not command:
        return jsonify(stdout="", stderr="No command given\n", returncode=1), 400

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            cwd=os.path.expanduser("~"),
        )
        return jsonify(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
        )
    except subprocess.TimeoutExpired:
        return jsonify(
            stdout="",
            stderr=f"Command timed out after {TIMEOUT_SECONDS}s\n",
            returncode=124,
        )


if __name__ == "__main__":
    print(f"\n  Open: http://{HOST}:{PORT}/?token={TOKEN}\n")
    app.run(host=HOST, port=PORT, debug=False)
