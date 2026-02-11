# Self-Healing Microservices System with Monitoring & Chaos Testing

A production-like self-healing microservices system with Prometheus metrics, Grafana dashboards, centralized logging via Loki, and advanced watchdog with circuit breaker pattern.

## 🚀 Quick Start

### Run entire system with monitoring stack:
```bash
docker-compose up --build
```

### Access the stack:
- **Grafana Dashboard**: http://localhost:3000 (admin/admin)
- **Prometheus**: http://localhost:9090
- **Loki Logs**: Query in Grafana Explore
- **Services**:
  - Auth: http://localhost:8001
  - Data: http://localhost:8002
  - Health: http://localhost:8003

## 📊 Service Endpoints

Each service exposes:
- `/health` — health check
- `/metrics` — Prometheus metrics (request_count, error_count, active_users, simulated_failures)
- `/status` — service status
- `/simulate/cpu` — CPU spike simulation
- `/simulate/memory` — memory leak simulation
- `/simulate/crash` — crash simulation

## 🧪 Chaos Testing

Run comprehensive chaos tests to verify self-healing:
```bash
python chaos_test.py
```

Tests verify:
1. ✅ Service crash detection
2. ✅ Watchdog automatic restart
3. ✅ Exponential backoff restart strategy
4. ✅ Circuit breaker logic (prevents restart storms)
5. ✅ Prometheus captures all metrics
6. ✅ Grafana shows failure spikes
7. ✅ Structured logs in watchdog
8. ✅ Alert webhooks (Slack simulation)
9. ✅ Graceful shutdown

## 🎯 Key Features

### STEP 5: Real Monitoring ✓
- **Prometheus** scrapes metrics from all services every 5s
- Custom metrics:
  - `requests_total` — total requests per endpoint
  - `errors_total` — total errors
  - `active_users` — active user gauge
  - `response_time_seconds` — histogram
  - `simulated_failures_total` — failures by type
  - `service_up` — service up status

- **Grafana Dashboard** displays:
  - Total request count timeline
  - Failure spikes detection
  - Response time trends
  - Service status

### STEP 6: Structured Logging ✓
- JSON structured logging in all services
- Centralized **Loki** log aggregation
- Watchdog logs with JSON formatting
- Query logs in Grafana Explore tab

### STEP 7: Chaos Testing ✓
Intentionally break your system and verify recovery:
- Crash services → Watchdog detects within 40s
- CPU overload → Monitored via Prometheus
- Memory leak → Tracked in metrics
- Logs captured for all incidents

### STEP 8: Production-Grade Watchdog ✓
✅ **Exponential backoff restart** — prevents restart storms
✅ **Circuit breaker logic** — stops restarting after 5 attempts for 5 minutes
✅ **Incident counter** — tracks all failures per day
✅ **Graceful shutdown** — handles SIGINT/SIGTERM
✅ **Alert webhook** — send Slack-style alerts (via WATCHDOG_ALERT_WEBHOOK env var)
✅ **Rate limiting** — configurable backoff between restarts

## 📈 Watchdog Parameters

Configure in `watchdog/watchdog.py`:
```python
CHECK_INTERVAL = 5              # Check every 5s
DOUBLE_CHECK_DELAY = 10         # Confirm failure after 10s
FAIL_WINDOW = 30                # Count failures in 30s window
FAIL_THRESHOLD = 3              # Restart after 3 failures
MAX_RESTART_ATTEMPTS = 5        # Circuit break after 5 restarts
CIRCUIT_BREAK_DURATION = 300    # 5 minutes circuit break
INITIAL_BACKOFF = 2             # Start with 2s backoff (exponential)
```

## 🔧 Architecture

```
Services (auth, data, health)
    ↓ expose /health, /metrics
Watchdog (monitors & restarts)
    ↓
Prometheus (scrapes metrics)
    ↓
Grafana (visualizes dashboards)
    ↓
Loki (aggregates logs)
```

## 📝 Example: Testing Auth Service Crash

1. **Trigger crash**:
   ```bash
   curl http://localhost:8001/simulate/crash
   ```

2. **Watch watchdog detect** (in logs):
   ```
   [14:30:22] Service auth reported unhealthy; double-checking in 10s
   [14:30:32] Confirmed unhealthy for auth
   [14:30:32] Restarting container auth_auth_1 for service auth (attempt 1)
   [14:30:33] Restarted auth_auth_1
   [14:30:38] Service auth recovered; clearing failure history
   ```

3. **Verify in Grafana**:
   - "Failure Spikes" panel shows `simulated_failures_total` counter jump
   - "Service Status" panel briefly shows down, then recovers

## 🚨 Alert Webhook Setup

Set environment variable to send alerts:
```bash
export WATCHDOG_ALERT_WEBHOOK="https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
docker-compose up
```

Alerts include:
- Service restart notifications
- Circuit breaker activation
- Max restart attempts reached

## 🧹 Cleanup

```bash
docker-compose down -v
rm watchdog.log
```

## 🎓 What Makes This Production-Grade?

1. ✅ **Not just restarting blindly** — exponential backoff prevents thrashing
2. ✅ **Not crashing forever** — circuit breaker stops restart storms
3. ✅ **Full observability** — metrics, logs, and dashboards for debugging
4. ✅ **Real chaos testing** — verifies self-healing actually works
5. ✅ **Structured logging** — traces incidents from start to resolution
6. ✅ **Graceful degradation** — doesn't overwhelm the system

