import time
import threading
import logging
import os
import json
import signal
from datetime import datetime, timedelta
from collections import defaultdict

import requests
import docker

# Simple watchdog: checks services' /health and restarts containers when needed
SERVICES = ["auth", "data", "health"]
SERVICE_PORTS = {
    "auth": 8001,
    "data": 8002,
    "health": 8003,
}
CHECK_INTERVAL = 5  # seconds between checks per service
DOUBLE_CHECK_DELAY = 10  # seconds to wait before confirming failure
FAIL_WINDOW = 30  # seconds window to count failures
FAIL_THRESHOLD = 3  # failures within window to trigger restart
LOGFILE = "watchdog.log"
MAX_RESTART_ATTEMPTS = 5  # max restarts before circuit break
CIRCUIT_BREAK_DURATION = 300  # 5 minutes circuit break
INITIAL_BACKOFF = 2  # initial backoff in seconds

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
        }
        return json.dumps(log_data)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", filename=LOGFILE)
console = logging.StreamHandler()
console.setLevel(logging.INFO)
console.setFormatter(JSONFormatter())
logging.getLogger().addHandler(console)

client = docker.from_env()

# Global state for graceful shutdown
shutdown_event = threading.Event()

def signal_handler(sig, frame):
    logging.info("Shutdown signal received, gracefully stopping watchdog")
    shutdown_event.set()

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

class ServiceMonitor(threading.Thread):
    def __init__(self, service_name):
        super().__init__(daemon=True)
        self.service = service_name
        self.fail_times = []
        self.restart_count = 0
        self.circuit_broken = False
        self.circuit_break_until = None
        self.backoff_multiplier = 1
        self.last_restart_time = None
        self.incidents = defaultdict(list)

    def find_container(self):
        # Look for container with compose service label
        try:
            containers = client.containers.list(all=True, filters={"label": f"com.docker.compose.service={self.service}"})
            if containers:
                return containers[0]
            # fallback: try name containing service
            for c in client.containers.list(all=True):
                if self.service in " ".join(c.name.split("_")) or self.service in c.name:
                    return c
        except Exception as e:
            logging.error("Docker error while finding container for %s: %s", self.service, e)
        return None

    def get_host_port(self, container):
        try:
            ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
            mapping = ports.get("8000/tcp")
            if mapping and len(mapping) > 0:
                return mapping[0].get("HostPort")
        except Exception as e:
            logging.debug("Error getting host port: %s", e)
        return None

    def check_health_host(self, port=None):
        """Check service health via Docker network (not localhost)"""
        url = f"http://{self.service}:8000/health"
        try:
            r = requests.get(url, timeout=3)
            return r.status_code == 200
        except Exception as e:
            logging.debug("Health check failed for %s: %s", self.service, e)
            return False

    def record_failure(self):
        now = datetime.utcnow()
        self.fail_times.append(now)
        cutoff = now - timedelta(seconds=FAIL_WINDOW)
        self.fail_times = [t for t in self.fail_times if t >= cutoff]

    def check_circuit_breaker(self):
        """Circuit breaker: prevent restart storms"""
        if self.circuit_broken:
            if datetime.utcnow() >= self.circuit_break_until:
                logging.info("Circuit breaker reset for %s", self.service)
                self.circuit_broken = False
                self.restart_count = 0
                self.backoff_multiplier = 1
                return True
            return False
        return True

    def send_alert(self, message, severity="warning"):
        logging.warning("ALERT: %s", message)
        webhook = os.getenv("WATCHDOG_ALERT_WEBHOOK")
        if webhook:
            try:
                payload = {
                    "text": message,
                    "service": self.service,
                    "severity": severity,
                    "timestamp": datetime.utcnow().isoformat(),
                }
                requests.post(webhook, json=payload, timeout=5)
            except Exception as e:
                logging.debug("Failed sending webhook alert: %s", e)

    def apply_rate_limiting(self):
        """Rate limiting: don't restart too frequently"""
        if self.last_restart_time:
            elapsed = (datetime.utcnow() - self.last_restart_time).total_seconds()
            backoff = INITIAL_BACKOFF * (2 ** (self.backoff_multiplier - 1))
            if elapsed < backoff:
                wait_time = backoff - elapsed
                logging.info("Rate limiting: waiting %.1fs before restart attempt for %s", wait_time, self.service)
                time.sleep(wait_time)

    def restart_container(self, container):
        try:
            if not self.check_circuit_breaker():
                logging.error("Circuit breaker active for %s, not restarting", self.service)
                self.send_alert(f"Circuit breaker active for {self.service}. Max restart attempts exceeded.", "critical")
                return

            self.apply_rate_limiting()

            name = container.name
            self.restart_count += 1
            self.backoff_multiplier += 1
            self.last_restart_time = datetime.utcnow()

            logging.info("Restarting container %s for service %s (attempt %d)", name, self.service, self.restart_count)
            container.restart()
            logging.info("Restarted %s", name)

            incident = {
                "timestamp": datetime.utcnow().isoformat(),
                "type": "restart",
                "restart_count": self.restart_count,
                "backoff_multiplier": self.backoff_multiplier,
            }
            self.incidents[datetime.utcnow().date()].append(incident)

            if self.restart_count >= MAX_RESTART_ATTEMPTS:
                self.circuit_broken = True
                self.circuit_break_until = datetime.utcnow() + timedelta(seconds=CIRCUIT_BREAK_DURATION)
                self.send_alert(
                    f"MAX RESTARTS REACHED for {self.service}! Circuit breaker engaged for {CIRCUIT_BREAK_DURATION}s.",
                    "critical"
                )
            else:
                self.send_alert(f"Restarted container {name} for service {self.service} (attempt {self.restart_count}/{MAX_RESTART_ATTEMPTS})")

        except Exception as e:
            logging.error("Failed to restart container for %s: %s", self.service, e)
            self.send_alert(f"Failed to restart {self.service}: {str(e)}", "critical")

    def run(self):
        logging.info("Starting monitor for service %s", self.service)
        while not shutdown_event.is_set():
            try:
                container = self.find_container()
                if not container:
                    logging.error("No container found for service %s", self.service)
                    time.sleep(CHECK_INTERVAL)
                    continue

                healthy = self.check_health_host()
                if healthy:
                    # reset failures on success
                    if self.fail_times:
                        logging.info("Service %s recovered; clearing failure history", self.service)
                        # Lower backoff on recovery
                        if self.backoff_multiplier > 1:
                            self.backoff_multiplier -= 1
                    self.fail_times = []
                else:
                    logging.info("Service %s reported unhealthy; double-checking in %ss", self.service, DOUBLE_CHECK_DELAY)
                    time.sleep(DOUBLE_CHECK_DELAY)
                    # re-evaluate
                    healthy2 = self.check_health_host()
                    if not healthy2:
                        logging.info("Confirmed unhealthy for %s", self.service)
                        self.record_failure()
                        if len(self.fail_times) >= FAIL_THRESHOLD:
                            self.restart_container(container)
                            self.fail_times = []
                    else:
                        logging.info("Transient failure for %s cleared on recheck", self.service)

                time.sleep(CHECK_INTERVAL)
            except Exception as e:
                logging.error("Error in monitor loop for %s: %s", self.service, e)
                time.sleep(CHECK_INTERVAL)


def main():
    logging.info("Starting Watchdog Service")
    monitors = [ServiceMonitor(s) for s in SERVICES]
    for m in monitors:
        m.start()
    try:
        while not shutdown_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        logging.info("Watchdog stopping")
    finally:
        shutdown_event.set()
        logging.info("Watchdog shutdown complete")

if __name__ == "__main__":
    main()
