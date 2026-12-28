# NetXpert: A Network Diagnostic & Troubleshooting System

Computer Networks project, UET Lahore. A lightweight Flask web app with four modules from the proposal:

| Module | Networking concept | Implementation |
|---|---|---|
| DNS Lookup | DNS | Python `socket` module |
| Ping Test | ICMP / connectivity | System `ping` utility (via `subprocess`, no shell) |
| IP & Subnet Calculator | IPv4 addressing, subnetting | Python `ipaddress` module |
| Troubleshooting Suggestions | Rule-based guidance | Rules table in `app.py` |

## Run it

```bash
python -m venv venv
venv\Scripts\activate          # Windows   (Linux/macOS: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## Project structure

```
netxpert/
  app.py              Flask backend + all four modules
  requirements.txt
  templates/index.html
  static/style.css
  static/app.js
```

## Test inputs (valid and invalid, as in the proposal's Testing step)

- DNS: `google.com` (works), `googl.nonexistentdomain` (fails -> suggestion)
- Ping: `8.8.8.8` (works), `10.255.255.1` (usually fails -> suggestion)
- Subnet: `192.168.1.10` + `24` (works), `300.1.1.1` + `24` (invalid IP), `192.168.1.10` + `40` (invalid prefix)

## Scope

Basic diagnosis only. No advanced monitoring, router configuration, Wi-Fi password detection, penetration testing or automated repair.
