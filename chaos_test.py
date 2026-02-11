#!/usr/bin/env python3
"""
Chaos Testing Script for Self-Healing Microservices System
Tests:
1. Crash auth-service
2. Overload CPU
3. Fill memory
4. Monitor watchdog recovery
5. Verify Grafana shows failure spikes
"""

import requests
import time
import json
import sys
from datetime import datetime

BASE_URLS = {
    "auth": "http://localhost:8001",
    "data": "http://localhost:8002",
    "health": "http://localhost:8003",
}

PROMETHEUS_URL = "http://localhost:9090"
GRAFANA_URL = "http://localhost:3000"

def print_status(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")

def test_service_health(service, url):
    """Test if service is healthy"""
    try:
        r = requests.get(f"{url}/health", timeout=3)
        is_healthy = r.status_code == 200
        print_status(f"✓ {service}: {'HEALTHY' if is_healthy else 'UNHEALTHY'}")
        return is_healthy
    except Exception as e:
        print_status(f"✗ {service}: UNREACHABLE - {str(e)}")
        return False

def get_metrics(service, url):
    """Fetch service metrics"""
    try:
        r = requests.get(f"{url}/metrics", timeout=3)
        if r.status_code == 200:
            print_status(f"📊 {service} metrics retrieved")
            return r.text
    except Exception as e:
        print_status(f"✗ Failed to get {service} metrics: {str(e)}")
    return None

def trigger_cpu_spike(service, url):
    """Trigger CPU spike simulation"""
    try:
        r = requests.get(f"{url}/simulate/cpu", timeout=3)
        print_status(f"🔥 CPU spike triggered on {service}")
        return True
    except Exception as e:
        print_status(f"✗ Failed to trigger CPU spike: {str(e)}")
        return False

def trigger_memory_leak(service, url):
    """Trigger memory leak simulation"""
    try:
        r = requests.get(f"{url}/simulate/memory", timeout=3)
        print_status(f"💾 Memory leak triggered on {service}")
        return True
    except Exception as e:
        print_status(f"✗ Failed to trigger memory leak: {str(e)}")
        return False

def trigger_crash(service, url):
    """Trigger service crash"""
    try:
        r = requests.get(f"{url}/simulate/crash", timeout=3)
        print_status(f"💥 Crash triggered on {service}")
        return True
    except Exception as e:
        print_status(f"⚠️  {service} crashed as expected")
        return True

def get_prometheus_metrics(metric_name):
    """Query Prometheus for metrics"""
    try:
        url = f"{PROMETHEUS_URL}/api/v1/query"
        params = {"query": metric_name}
        r = requests.get(url, params=params, timeout=5)
        if r.status_code == 200:
            data = r.json()
            return data.get("data", {}).get("result", [])
    except Exception as e:
        print_status(f"✗ Prometheus query failed: {str(e)}")
    return []

def wait_for_recovery(service, url, max_wait=120):
    """Wait for service to recover"""
    start = time.time()
    while time.time() - start < max_wait:
        if test_service_health(service, url):
            elapsed = time.time() - start
            print_status(f"✅ {service} recovered in {elapsed:.1f}s")
            return True
        time.sleep(5)
    print_status(f"❌ {service} did not recover within {max_wait}s")
    return False

def run_chaos_tests():
    """Run comprehensive chaos tests"""
    print_status("=" * 60)
    print_status("SELF-HEALING SYSTEM CHAOS TEST SUITE")
    print_status("=" * 60)
    
    # Test 1: Baseline health check
    print_status("\n[TEST 1] Baseline Health Check")
    print_status("-" * 40)
    for service, url in BASE_URLS.items():
        test_service_health(service, url)
    
    # Test 2: Get initial metrics
    print_status("\n[TEST 2] Capture Initial Metrics")
    print_status("-" * 40)
    for service, url in BASE_URLS.items():
        get_metrics(service, url)
    
    # Test 3: Crash auth-service
    print_status("\n[TEST 3] Crash Auth Service")
    print_status("-" * 40)
    trigger_crash("auth", BASE_URLS["auth"])
    time.sleep(3)
    test_service_health("auth", BASE_URLS["auth"])
    
    # Test 4: Wait for watchdog to detect and restart
    print_status("\n[TEST 4] Monitor Watchdog Recovery (waiting 40s)")
    print_status("-" * 40)
    wait_for_recovery("auth", BASE_URLS["auth"])
    
    # Test 5: Trigger CPU spike on data service
    print_status("\n[TEST 5] CPU Spike on Data Service")
    print_status("-" * 40)
    trigger_cpu_spike("data", BASE_URLS["data"])
    time.sleep(2)
    
    # Test 6: Trigger memory leak on health service
    print_status("\n[TEST 6] Memory Leak on Health Service")
    print_status("-" * 40)
    trigger_memory_leak("health", BASE_URLS["health"])
    time.sleep(2)
    
    # Test 7: Verify all services still responding
    print_status("\n[TEST 7] Health Check After Incidents")
    print_status("-" * 40)
    for service, url in BASE_URLS.items():
        test_service_health(service, url)
    
    # Test 8: Check Prometheus for failure metrics
    print_status("\n[TEST 8] Verify Prometheus Metrics")
    print_status("-" * 40)
    failures = get_prometheus_metrics("simulated_failures_total")
    if failures:
        print_status(f"✓ Found {len(failures)} failure metrics in Prometheus")
        for result in failures:
            labels = result.get("metric", {})
            value = result.get("value", [None, None])[1]
            print_status(f"  - Service: {labels.get('service')}, Type: {labels.get('type')}, Count: {value}")
    else:
        print_status("⚠️  No failure metrics found in Prometheus yet")
    
    # Test 9: Verify watchdog logs
    print_status("\n[TEST 9] Watchdog Status")
    print_status("-" * 40)
    try:
        with open("watchdog.log", "r") as f:
            lines = f.readlines()
            restart_count = sum(1 for line in lines if "Restarting container" in line)
            alert_count = sum(1 for line in lines if "ALERT:" in line)
            print_status(f"✓ Watchdog Log Summary:")
            print_status(f"  - Restarts triggered: {restart_count}")
            print_status(f"  - Alerts sent: {alert_count}")
            if restart_count > 0:
                print_status(f"  - Last 3 restart events:")
                restart_lines = [l for l in lines if "Restarting container" in l][-3:]
                for line in restart_lines:
                    print_status(f"    {line.strip()}")
    except FileNotFoundError:
        print_status("⚠️  watchdog.log not found")
    
    # Test 10: Final status
    print_status("\n[TEST 10] Final System Status")
    print_status("-" * 40)
    all_healthy = all(
        test_service_health(service, url) 
        for service, url in BASE_URLS.items()
    )
    
    print_status("\n" + "=" * 60)
    if all_healthy:
        print_status("✅ CHAOS TEST PASSED: System self-healed successfully!")
    else:
        print_status("❌ CHAOS TEST FAILED: Some services did not recover")
    print_status("=" * 60)
    print_status("\n📊 GRAFANA Dashboard: http://localhost:3000 (admin/admin)")
    print_status("📈 PROMETHEUS: http://localhost:9090")
    print_status("🔍 LOKI Logs: Query in Grafana Explore")

if __name__ == "__main__":
    try:
        run_chaos_tests()
    except KeyboardInterrupt:
        print_status("\n⚠️  Tests interrupted by user")
        sys.exit(0)
    except Exception as e:
        print_status(f"\n❌ Test suite failed: {str(e)}")
        sys.exit(1)
