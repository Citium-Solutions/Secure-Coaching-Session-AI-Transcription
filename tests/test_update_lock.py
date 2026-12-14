"""The transcriber keeps its network lock while the separate update-check program gets its answer over the
network. Starts a small web server on this computer's own network address (not loopback, which the lock
allows), so run_all.py only runs it with --network: on Windows the firewall may ask about the server."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path


def local_address():
    """This computer's address on its network (no packets are sent: a UDP socket only picks a route)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


ip = local_address()
if not ip:
    print("SKIPPED: no network address other than loopback")
    sys.exit(0)
folder = Path(tempfile.mkdtemp())
rel = lambda tag, pre: {"tag_name": tag, "prerelease": pre, "draft": False, "published_at": "2026-12-20T10:00:00Z",
                        "html_url": "https://github.com/Citium-Solutions/Secure-Coaching-Session-AI-Transcription/releases/tag/" + tag}
(folder / "served.json").write_text(json.dumps([rel("v99.0.0-alpha.1", True), rel("v1.0.0", False)]))
server = subprocess.Popen([sys.executable, "-m", "http.server", "0", "--bind", ip, "--directory", str(folder)],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    line = server.stdout.readline()          # "Serving HTTP on <ip> port <n> ..."
    port = int(line.split(" port ")[1].split()[0])
    url = f"http://{ip}:{port}/served.json"
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = ip     # straight to this computer, not through a proxy

    from pct import offline
    offline.enable()
    import urllib.request
    try:
        urllib.request.urlopen(url, timeout=5)
        raise SystemExit("FAILED: the app process reached the network")
    except OSError as e:
        print("app process blocked:", type(e).__name__)

    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from pct.ui.updates import UpdateCheck
    os.environ["PCT_UPDATES_URL"] = url
    got = []
    c = UpdateCheck(); c.result.connect(got.append); c.start()
    t0 = time.time()
    while not got and time.time() - t0 < 60:
        app.processEvents(); time.sleep(0.05)
    print("separate program's answer:", got)
    assert got and got[0]["status"] == "update" and got[0]["version"] == "99.0.0-alpha.1", got
    print("LOCK TEST OK")
finally:
    server.terminate()
