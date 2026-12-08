"""Internal webOS Developer Mode API using Dev Manager's shared device registry."""
import hashlib
import hmac
import ipaddress
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

DESKTOP = Path.home()
PACKAGE_DIR = DESKTOP / "Downloads"
DEVICE_FILE = DESKTOP / ".webos/ose/novacom-devices.json"
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}")
TOKEN = Path("/run/secrets/api-token")
SYSTEM_INFO = """luna-send-pub -n 1 luna://com.webos.service.tv.systemproperty/getSystemInfo '{"keys":["firmwareVersion","modelName","sdkVersion","otaId"]}'"""
DEV_TOKEN = "cat /var/luna/preferences/devmode_enabled"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ApiError(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code


def registry():
    try:
        raw = DEVICE_FILE.read_bytes()
    except FileNotFoundError:
        return None, []
    entries = json.loads(raw)
    if not isinstance(entries, list) or any(not isinstance(row, dict) for row in entries):
        raise ApiError(502, "invalid_device_registry")
    return raw, entries


def devices():
    _, entries = registry()
    return [entry for entry in entries if entry.get("username") == "prisoner"
            and isinstance(entry.get("name"), str) and NAME.fullmatch(entry["name"])]


def run(program, device, *args, home=None):
    result = subprocess.run([program, "--device", device, *args], stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=90, check=False,
                            env={**os.environ, "HOME": str(home)} if home else None)
    if result.returncode:
        raise ApiError(502, "device_command_failed")
    return result.stdout.strip()


def devmode(device, extend):
    token = run("ares-shell", device, "--no-pty", "--run", DEV_TOKEN)
    if not re.fullmatch(r"[A-Za-z0-9]{1,512}", token):
        raise ApiError(409, "devmode_session_unavailable")
    method = "ResetDevModeSession" if extend else "CheckDevModeSession"
    url = f"https://developer.lge.com/secure/{method}.dev?" + urllib.parse.urlencode(
        {"sessionToken": token})
    with OPENER.open(url, timeout=10) as response:
        result = json.load(response)
    if result.get("result") != "success":
        raise ApiError(502, "lg_session_request_failed")
    return result.get("errorMsg") if not extend else None


def atomic_write(path, data, before_replace=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            if before_replace:
                before_replace()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_registry(snapshot, entries):
    def check():
        if registry()[0] != snapshot:
            raise ApiError(409, "device_registry_changed")

    atomic_write(DEVICE_FILE, json.dumps(entries, indent=2).encode() + b"\n", check)


def pair(body, replace):
    name, host, code = (body.get(field) for field in ("name", "host", "passphrase"))
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ApiError(400, "invalid_device_name")
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9]{6}", code):
        raise ApiError(400, "invalid_pairing_code")
    try:
        address = ipaddress.IPv4Address(host) if isinstance(host, str) else None
    except ValueError:
        address = None
    network = ipaddress.IPv4Network(os.environ["WEBOS_PAIR_NETWORK"])
    if address is None or address not in network or address in (
            network.network_address, network.broadcast_address):
        raise ApiError(400, "device_outside_pairing_network")
    snapshot, entries = registry()
    existing = next((row for row in entries if row.get("name") == name), None)
    if existing and (not replace or existing.get("username") != "prisoner"):
        raise ApiError(409, "device_name_exists")
    if replace and existing is None:
        raise ApiError(404, "device_not_paired")
    result = subprocess.run(["webos-pair-key", str(address)], input=code.encode(),
                            capture_output=True, timeout=25, check=False)
    if result.returncode or not 0 < len(result.stdout) <= 65536:
        raise ApiError(422, "key_server_unreachable_or_pairing_code_rejected")
    key = result.stdout
    filename = "webos_" + hashlib.sha256(key.strip()).hexdigest()
    entry = {**(existing or {}), "name": name, "profile": "tv", "username": "prisoner",
             "host": str(address), "port": 9922, "privateKey": {"openSsh": filename},
             "passphrase": code, "files": (existing or {}).get("files", "sftp")}
    entry.pop("password", None)
    with tempfile.TemporaryDirectory(prefix="webos-pair-") as root:
        home = Path(root)
        config = home / ".webos/ose"
        ssh = home / ".ssh"
        config.mkdir(parents=True)
        ssh.mkdir(mode=0o700)
        atomic_write(config / DEVICE_FILE.name, json.dumps([entry]).encode())
        atomic_write(ssh / filename, key)
        info = json.loads(run("ares-shell", name, "--no-pty", "--run", SYSTEM_INFO, home=home))
        if info.get("returnValue") is not True:
            raise ApiError(502, "device_verification_failed")
    entries = [row for row in entries if row.get("name") != name] + [entry]
    atomic_write(DESKTOP / ".ssh" / filename, key)
    write_registry(snapshot, entries)
    return {"name": name, "host": str(address), "port": 9922, "paired": True,
            "modelName": info.get("modelName"), "firmwareVersion": info.get("firmwareVersion")}


def dispatch(method, path, body):
    if method == "GET" and path == "/health":
        return {"status": "ok"}
    if method == "GET" and path == "/devices":
        return {"devices": [{key: row.get(key) for key in ("name", "host", "port")}
                            for row in devices()]}
    if method == "POST" and path in ("/devices/pair", "/devices/re-pair"):
        return pair(body, path.endswith("/re-pair"))
    match = re.fullmatch(r"/devices/([^/]+)/(info|apps|running|launch|close|install|remove|forget|devmode|extend)", path)
    if not match:
        raise ApiError(404, "route_not_found")
    device, action = match.groups()
    if method != ("GET" if action in ("info", "apps", "running", "devmode") else "POST"):
        raise ApiError(405, "method_not_allowed")
    if device not in {entry["name"] for entry in devices()}:
        raise ApiError(404, "device_not_paired")
    if action == "forget":
        snapshot, entries = registry()
        write_registry(snapshot, [row for row in entries if row.get("name") != device])
        return {"forgotten": True}
    if action == "running":
        output = run("ares-launch", device, "--running")
        return {"running": output.splitlines()}
    if action == "info":
        result = json.loads(run("ares-shell", device, "--no-pty", "--run", SYSTEM_INFO))
        if result.get("returnValue") is not True:
            raise ApiError(502, "device_info_failed")
        return {key: result.get(key) for key in ("modelName", "firmwareVersion", "sdkVersion", "otaId")}
    if action == "apps":
        output = run("ares-install", device, "--list")
        return {"apps": [line for line in output.splitlines() if NAME.fullmatch(line)]}
    if action == "devmode":
        return {"remaining": devmode(device, False)}
    if action == "extend":
        devmode(device, True)
        try:
            remaining = devmode(device, False)
        except (ApiError, OSError, ValueError, subprocess.TimeoutExpired):
            return {"extended": True, "remaining": None, "status_verified": False}
        return {"extended": True, "remaining": remaining, "status_verified": True}
    if action == "install":
        name = body.get("package")
        if not isinstance(name, str) or not NAME.fullmatch(name) or not name.endswith(".ipk"):
            raise ApiError(400, "invalid_package_name")
        package = PACKAGE_DIR / name
        if package.is_symlink() or not package.is_file():
            raise ApiError(404, "package_not_staged")
        run("ares-install", device, str(package))
    else:
        app = body.get("app")
        if not isinstance(app, str) or not NAME.fullmatch(app):
            raise ApiError(400, "invalid_app_id")
        if action == "remove":
            run("ares-install", device, "--remove", app)
        elif action == "close":
            run("ares-launch", device, "--close", app)
        else:
            run("ares-launch", device, app)
    return {"status": "ok"}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        pass

    def handle_request(self):
        code = 200
        try:
            supplied = self.headers.get("Authorization", "")
            if not hmac.compare_digest(supplied.encode(), ("Bearer " + self.server.token).encode()):
                raise ApiError(401, "unauthorized")
            body = {}
            if self.command == "POST":
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 <= size <= 4096:
                    raise ApiError(413, "body_too_large")
                body = json.loads(self.rfile.read(size)) if size else {}
                if not isinstance(body, dict):
                    raise ApiError(400, "invalid_body")
            payload = dispatch(self.command, self.path, body)
        except ApiError as error:
            code, payload = error.status, {"error": error.code}
        except subprocess.TimeoutExpired:
            code, payload = 504, {"error": "device_timeout"}
        except (OSError, ValueError, TypeError, AttributeError):
            code, payload = 502, {"error": "backend_response_failed"}
        message = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(message)))
        self.end_headers()
        self.wfile.write(message)

    do_GET = do_POST = handle_request


if __name__ == "__main__":
    access_token = TOKEN.read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{64}", access_token):
        raise SystemExit("Invalid API token file")
    server = HTTPServer(("0.0.0.0", 8080), Handler)
    server.token = access_token
    server.serve_forever()
