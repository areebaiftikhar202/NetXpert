"""
NetXpert - A Network Diagnostic & Troubleshooting System
UET Lahore | Computer Networks project

Modules (as per project proposal):
  1. DNS Lookup                    -> Python socket module
  2. Ping Test                     -> system ping utility
  3. IP Address & Subnet Calculator-> Python ipaddress module
  4. Basic Troubleshooting Suggestions (rule-based)
"""
import ipaddress
import platform
import re
import socket
import subprocess

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

PING_COUNT = 4
PING_TIMEOUT_SECONDS = 20

# A hostname is dot-separated labels; each label is 1-63 letters/digits/hyphens
# and cannot start or end with a hyphen. Because the first character must be
# a letter or digit, a value can never be mistaken for a ping option (e.g. "-f").
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
HOSTNAME_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})*\.?$")


# ---------------------------------------------------------------------------
# Module 4: rule-based troubleshooting suggestions
# ---------------------------------------------------------------------------
# (rule id, diagnostic result, suggested guidance) - same table as the proposal.
RULES = [
    ("dns_fail", "DNS lookup fails", "Check the domain name or DNS settings"),
    ("ping_fail", "Ping request fails", "Check connectivity or destination availability"),
    ("invalid_ip", "Invalid IP address", "Enter a valid IPv4 address"),
    ("invalid_subnet", "Subnet input is invalid", "Verify the IP address and prefix"),
]

EXTRA_STEPS = {
    "dns_fail": [
        "Check the domain for typing mistakes (google.com, not google,com).",
        "Make sure this device is connected to the internet.",
        "Try another DNS server such as 8.8.8.8 or 1.1.1.1 in your network settings.",
    ],
    "ping_fail": [
        "Make sure this device is connected to the network.",
        "Some servers block ping (ICMP) on purpose. Try opening the site in a browser as well.",
        "Run a DNS lookup on the name to confirm it resolves to an IP address.",
    ],
    "invalid_ip": [
        "Use four numbers from 0 to 255 separated by dots, for example 192.168.1.10.",
    ],
    "invalid_subnet": [
        "Check that the IP address is a valid IPv4 address.",
        "Use a prefix from 0 to 32, for example 24 or /24 (a mask like 255.255.255.0 also works).",
    ],
}


def guidance(rule_id):
    """Return the troubleshooting suggestion for a failed diagnostic."""
    for rid, result, text in RULES:
        if rid == rule_id:
            return {"rule": rid, "result": result, "text": text, "steps": EXTRA_STEPS[rid]}
    return None


def fail(message, rule_id, status=200):
    return jsonify(ok=False, message=message, guidance=guidance(rule_id)), status


def ok(message, data, notes=None):
    return jsonify(ok=True, message=message, data=data, notes=notes or [], guidance=None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def clean_host(raw):
    """Accept 'google.com' as well as pasted URLs like 'https://google.com/page'."""
    value = str(raw or "").strip()
    value = re.sub(r"^[A-Za-z][A-Za-z0-9+.-]*://", "", value)
    value = value.split("/")[0].split("?")[0].split("#")[0]
    if value.count(":") == 1:  # host:port
        value = value.split(":")[0]
    return value.strip()


def is_valid_host(value):
    if not value:
        return False
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return bool(HOSTNAME_RE.match(value)) and len(value) <= 253


def payload():
    return request.get_json(silent=True) or {}


# ---------------------------------------------------------------------------
# Module 1: DNS Lookup (socket module)
# ---------------------------------------------------------------------------
@app.post("/api/dns")
def api_dns():
    host = clean_host(payload().get("domain"))
    if not host:
        return fail("Enter a domain name, for example google.com.", "dns_fail")
    try:
        ipaddress.ip_address(host)
        return fail("That is an IP address. DNS lookup needs a domain name.", "dns_fail")
    except ValueError:
        pass
    if not HOSTNAME_RE.match(host):
        return fail(f"'{host}' is not a valid domain name.", "dns_fail")

    try:
        canonical, aliases, ipv4 = socket.gethostbyname_ex(host)
    except socket.gaierror:
        return fail(f"Could not resolve '{host}'.", "dns_fail")
    except UnicodeError:
        return fail(f"'{host}' is not a valid domain name.", "dns_fail")

    ipv6 = []
    try:
        for info in socket.getaddrinfo(host, None, socket.AF_INET6):
            addr = info[4][0]
            if addr not in ipv6:
                ipv6.append(addr)
    except (socket.gaierror, OSError):
        pass

    data = {
        "domain": host,
        "primary_ip": ipv4[0],
        "ipv4": ipv4,
        "ipv6": ipv6,
        "canonical": canonical,
        "aliases": aliases,
    }
    return ok(f"{host} resolves to {ipv4[0]}", data)


# ---------------------------------------------------------------------------
# Module 2: Ping Test (system ping utility)
# ---------------------------------------------------------------------------
def build_ping_command(host):
    if platform.system().lower() == "windows":
        return ["ping", "-n", str(PING_COUNT), "-w", "2000", host]
    return ["ping", "-c", str(PING_COUNT), host]


def parse_times(output):
    """Extract reply times in ms. Windows prints 'time<1ms' for very fast replies."""
    times = []
    for match in re.finditer(r"time\s*([=<])\s*([\d.,]+)\s*ms", output, re.IGNORECASE):
        value = float(match.group(2).replace(",", "."))
        times.append(1.0 if match.group(1) == "<" else value)
    return times


@app.post("/api/ping")
def api_ping():
    host = clean_host(payload().get("host"))
    if not is_valid_host(host):
        return fail("Enter a valid domain name or IP address.", "ping_fail")

    try:
        # List arguments and no shell: user input can never be run as a command.
        proc = subprocess.run(
            build_ping_command(host),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=PING_TIMEOUT_SECONDS,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
    except FileNotFoundError:
        return fail("The ping utility is not available on this computer.", "ping_fail")
    except subprocess.TimeoutExpired:
        return fail(f"Ping to {host} timed out.", "ping_fail")

    times = parse_times(output)
    received = len(times)
    lost = PING_COUNT - received
    data = {
        "host": host,
        "sent": PING_COUNT,
        "received": received,
        "lost": lost,
        "loss_percent": round(lost / PING_COUNT * 100),
        "min_ms": round(min(times), 2) if times else None,
        "avg_ms": round(sum(times) / len(times), 2) if times else None,
        "max_ms": round(max(times), 2) if times else None,
        "times": times,
        "raw": output.strip(),
    }

    if received == 0:
        res = fail(f"No reply from {host}.", "ping_fail")
        body = res[0].get_json()
        body["data"] = data
        return jsonify(body)

    notes = []
    if lost:
        notes.append(f"{lost} of {PING_COUNT} requests got no reply. The connection may be unstable.")
    return ok(f"{host} is reachable, average {data['avg_ms']} ms", data, notes)


# ---------------------------------------------------------------------------
# Module 3: IP Address & Subnet Calculator (ipaddress module)
# ---------------------------------------------------------------------------
def parse_prefix(raw):
    """Accept 24, /24 or a dotted mask such as 255.255.255.0."""
    text = str(raw).strip().lstrip("/")
    if text.isdigit():
        prefix = int(text)
        if 0 <= prefix <= 32:
            return prefix
        raise ValueError("prefix out of range")
    return ipaddress.IPv4Network(f"0.0.0.0/{text}").prefixlen  # raises ValueError if not a real mask


def address_type(ip):
    if ip.is_loopback:
        return "Loopback"
    if ip.is_link_local:
        return "Link-local"
    if ip.is_multicast:
        return "Multicast"
    if ip.is_private:
        return "Private"
    if ip.is_reserved or ip.is_unspecified:
        return "Reserved"
    return "Public"


def address_class(ip):
    first = int(ip) >> 24
    if first < 128:
        return "A"
    if first < 192:
        return "B"
    if first < 224:
        return "C"
    if first < 240:
        return "D (multicast)"
    return "E (reserved)"


@app.post("/api/subnet")
def api_subnet():
    body = payload()
    ip_text = str(body.get("ip") or "").strip()
    prefix_text = str(body.get("prefix") or "").strip()

    if "/" in ip_text and not prefix_text:  # allow 192.168.1.10/24 in one box
        ip_text, prefix_text = [p.strip() for p in ip_text.split("/", 1)]

    try:
        ip = ipaddress.IPv4Address(ip_text)
    except ValueError:
        return fail(f"'{ip_text}' is not a valid IPv4 address.", "invalid_ip")

    if not prefix_text:
        return fail("Enter a subnet prefix, for example 24.", "invalid_subnet")
    try:
        prefix = parse_prefix(prefix_text)
    except ValueError:
        return fail(f"'{prefix_text}' is not a valid subnet prefix or mask.", "invalid_subnet")

    net = ipaddress.IPv4Network(f"{ip}/{prefix}", strict=False)
    total = net.num_addresses
    if prefix == 32:
        usable, first, last = 1, str(net.network_address), str(net.network_address)
    elif prefix == 31:  # point-to-point link (RFC 3021): both addresses usable
        usable, first, last = 2, str(net.network_address), str(net.broadcast_address)
    else:
        usable = total - 2
        first = str(net.network_address + 1)
        last = str(net.broadcast_address - 1)

    data = {
        "ip": str(ip),
        "cidr": f"{net.network_address}/{prefix}",
        "network": str(net.network_address),
        "mask": str(net.netmask),
        "mask_binary": ".".join(f"{int(o):08b}" for o in str(net.netmask).split(".")),
        "wildcard": str(net.hostmask),
        "broadcast": str(net.broadcast_address),
        "first_host": first,
        "last_host": last,
        "total": total,
        "usable": usable,
        "type": address_type(ip),
        "class": address_class(ip),
    }
    notes = []
    if prefix == 31:
        notes.append("A /31 is used for point-to-point links, so it has no separate network or broadcast address.")
    if prefix == 32:
        notes.append("A /32 identifies a single host.")
    return ok(f"{data['cidr']} has {usable:,} usable host address{'es' if usable != 1 else ''}", data, notes)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    return render_template("index.html", rules=RULES, ping_count=PING_COUNT)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
