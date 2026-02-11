from fastapi import FastAPI, Response
import threading
import time
import logging
import json
from datetime import datetime
from prometheus_client import Counter, Gauge, Histogram, generate_latest
import sys

app = FastAPI()
service_name = "health"

# Structured logging setup
class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "service": service_name,
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
        }
        return json.dumps(log_data)

logger = logging.getLogger()
handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JSONFormatter())
logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Prometheus metrics
request_count = Counter('requests_total', 'Total requests', ['service', 'endpoint', 'method'])
error_count = Counter('errors_total', 'Total errors', ['service', 'endpoint'])
active_users = Gauge('active_users', 'Active users', ['service'])
response_time = Histogram('response_time_seconds', 'Response time in seconds', ['service', 'endpoint'])
simulated_failures = Counter('simulated_failures_total', 'Simulated failures', ['service', 'type'])
service_up = Gauge('service_up', 'Service up status', ['service'])

cpu_sim_count = 0
memory_sim_count = 0
memory_store = []
failure_count = 0

# Set service as up
service_up.labels(service=service_name).set(1)

@app.on_event("startup")
def startup():
    logger.info("Service started", extra={"action": "startup"})
    active_users.labels(service=service_name).set(0)

@app.get("/health")
def health():
    active_users.labels(service=service_name).inc()
    request_count.labels(service=service_name, endpoint="/health", method="GET").inc()
    start = time.time()
    result = {"status": "ok", "service": service_name}
    response_time.labels(service=service_name, endpoint="/health").observe(time.time() - start)
    return result

@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type="text/plain; version=0.0.4")


def _cpu_spike():
    global failure_count
    while True:
        pass

@app.get("/simulate/cpu")
def simulate_cpu():
    global cpu_sim_count, failure_count
    cpu_sim_count += 1
    failure_count += 1
    simulated_failures.labels(service=service_name, type="cpu_spike").inc()
    logger.warning("CPU spike simulation started", extra={"action": "cpu_spike", "count": cpu_sim_count})
    request_count.labels(service=service_name, endpoint="/simulate/cpu", method="GET").inc()
    t = threading.Thread(target=_cpu_spike, daemon=True)
    t.start()
    return {"action": "cpu_spike_started", "count": cpu_sim_count}

@app.get("/simulate/memory")
def simulate_memory():
    global memory_sim_count, failure_count
    memory_sim_count += 1
    failure_count += 1
    simulated_failures.labels(service=service_name, type="memory_leak").inc()
    logger.warning("Memory leak simulation started", extra={"action": "memory_leak", "count": memory_sim_count})
    request_count.labels(service=service_name, endpoint="/simulate/memory", method="GET").inc()
    def _leak():
        while True:
            memory_store.append('x' * 10**6)
            time.sleep(0.5)
    t = threading.Thread(target=_leak, daemon=True)
    t.start()
    return {"action": "memory_leak_started", "count": memory_sim_count}

@app.get("/simulate/crash")
def simulate_crash():
    global failure_count
    failure_count += 1
    simulated_failures.labels(service=service_name, type="crash").inc()
    logger.error("Crash simulation triggered", extra={"action": "crash"})
    service_up.labels(service=service_name).set(0)
    request_count.labels(service=service_name, endpoint="/simulate/crash", method="GET").inc()
    raise Exception(f"{service_name} simulated crash")

@app.get("/status")
def status():
    request_count.labels(service=service_name, endpoint="/status", method="GET").inc()
    return {
        "service": service_name,
        "failures": failure_count,
        "cpu_simulations": cpu_sim_count,
        "memory_simulations": memory_sim_count,
    }

