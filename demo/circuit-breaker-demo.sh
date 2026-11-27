#!/usr/bin/env bash
# Circuit Breaker Failure Demo
# Shows: healthy system → analysis-service stopped → breaker opens (fallback) → recovery
#
# Circuit breaker config: fail_max=3 | reset_timeout=30s
# Run this AFTER: docker compose up --build

set -euo pipefail

GW="http://localhost"
SLEEP=1

check() {
  echo ""
  echo "--- Circuit Breaker State ---"
  curl -s "$GW/migration/circuit-breaker/status" | python3 -m json.tool
  echo ""
}

migrate() {
  local id=$1
  echo ">> POST /migration/migrate {object_id: $id}"
  curl -s -X POST "$GW/migration/migrate" \
    -H "Content-Type: application/json" \
    -d "{\"object_id\": $id}" | python3 -m json.tool
  echo ""
}

echo "======================================================"
echo " STEP 1: System healthy — trigger a migration"
echo "======================================================"
check
migrate 1

echo "======================================================"
echo " STEP 2: Stop the analysis-service (simulates failure)"
echo "======================================================"
docker compose stop analysis-service
echo "analysis-service stopped."
sleep 2

echo "======================================================"
echo " STEP 3: Send 4 requests — breaker opens after 3 fails"
echo "======================================================"
for i in 1 2 3 4; do
  echo "--- Request $i ---"
  migrate $i
  check
  sleep $SLEEP
done

echo "======================================================"
echo " STEP 4: Restart analysis-service — breaker recovers"
echo "======================================================"
docker compose start analysis-service
echo "Waiting 35s for analysis-service to start and breaker reset_timeout to pass..."
sleep 35

echo "======================================================"
echo " STEP 5: Send request — system recovered, fallback gone"
echo "======================================================"
migrate 2
check

echo ""
echo "Demo complete. Key observations:"
echo "  - After 3 failures: 'state': 'open', analysis_fallback: true in job response"
echo "  - After recovery:   'state': 'closed', analysis_fallback: false"
