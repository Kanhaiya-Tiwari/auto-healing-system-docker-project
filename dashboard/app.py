from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
import requests
import json

app = Flask(__name__, static_folder='.')
CORS(app)

SERVICES = ['auth', 'data', 'health']

# Inside Docker, services talk to each other by service name on port 8000.
# The dashboard container should use these internal addresses, not localhost.
SERVICE_PORTS = {'auth': 8000, 'data': 8000, 'health': 8000}
SERVICE_ACTION_PATHS = {
    "health": "/health",
    "status": "/status",
    "metrics": "/metrics",
    "cpu": "/simulate/cpu",
    "memory": "/simulate/memory",
    "crash": "/simulate/crash",
}

@app.route('/')
def dashboard():
    """Serve the dashboard HTML"""
    return app.send_static_file('index.html')

@app.route('/api/status')
def get_status():
    """Get status of all services"""
    status = {}
    for service in SERVICES:
        port = SERVICE_PORTS[service]
        try:
            # Use Docker service name + container port
            response = requests.get(f'http://{service}:{port}/health', timeout=2)
            status[service] = {
                'healthy': response.status_code == 200,
                'port': port,
            }
        except Exception:
            status[service] = {'healthy': False, 'port': port}
    return jsonify(status)

@app.route('/api/metrics')
def get_metrics():
    """Get metrics from all services"""
    metrics = {}
    for service in SERVICES:
        port = SERVICE_PORTS[service]
        try:
            response = requests.get(f'http://{service}:{port}/status', timeout=2)
            if response.status_code == 200:
                metrics[service] = response.json()
            else:
                metrics[service] = {}
        except Exception:
            metrics[service] = {}
    return jsonify(metrics)


@app.route('/api/service/<service>/<action>', methods=['GET', 'POST'])
def service_action(service, action):
    """Proxy requests from the dashboard to a specific service endpoint.

    This lets the frontend call actions like /health, /status, /metrics,
    /simulate/cpu, /simulate/memory, /simulate/crash without knowing ports.
    """
    service = service.lower()
    action = action.lower()

    if service not in SERVICES:
        return jsonify({"ok": False, "error": f"Unknown service '{service}'"}), 400

    if action not in SERVICE_ACTION_PATHS:
        return jsonify({"ok": False, "error": f"Unknown action '{action}'"}), 400

    port = SERVICE_PORTS[service]
    # Talk to services over Docker network, not localhost
    target_url = f"http://{service}:{port}{SERVICE_ACTION_PATHS[action]}"

    try:
        # All backend endpoints are simple GETs; we proxy them as GET.
        resp = requests.get(target_url, timeout=5)
        content_type = resp.headers.get("Content-Type", "")

        # Try to parse JSON; otherwise return raw text.
        data = None
        if "json" in content_type:
            try:
                data = resp.json()
            except ValueError:
                data = {"raw": resp.text}
        else:
            data = {"raw": resp.text}

        return jsonify(
            {
                "ok": resp.ok,
                "status_code": resp.status_code,
                "data": data,
            }
        ), (200 if resp.ok else resp.status_code)

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 502

@app.route('/static/<path:filename>')
def send_file(filename):
    """Serve static files"""
    return app.send_static_file(filename)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
