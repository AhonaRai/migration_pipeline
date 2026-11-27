#!/usr/bin/env bash
# Kubernetes Self-Healing Demo
# Shows: 2 migration-service pods → delete one → ReplicaSet recreates it automatically
#
# Prerequisites: cluster running, kubectl configured, namespace abap-migration deployed

set -euo pipefail

NS=abap-migration
APP=migration-service

echo "======================================================"
echo " STEP 1: Show current healthy pods"
echo "======================================================"
kubectl get pods -n "$NS" -l app="$APP"
echo ""

POD=$(kubectl get pods -n "$NS" -l app="$APP" -o jsonpath='{.items[0].metadata.name}')
echo "Will delete pod: $POD"
echo ""

echo "======================================================"
echo " STEP 2: Start watching pods in background"
echo "         (open a second terminal and run:)"
echo "         kubectl get pods -n $NS -w"
echo "======================================================"
echo "Proceeding in 5 seconds..."
sleep 5

echo "======================================================"
echo " STEP 3: Delete the pod"
echo "======================================================"
kubectl delete pod -n "$NS" "$POD"
echo ""

echo "======================================================"
echo " STEP 4: Watch replacement pod start (30s window)"
echo "======================================================"
end=$((SECONDS+30))
while [ $SECONDS -lt $end ]; do
  echo "--- $(date +%H:%M:%S) ---"
  kubectl get pods -n "$NS" -l app="$APP"
  echo ""
  sleep 3
done

echo "======================================================"
echo " STEP 5: Verify service still responds during restart"
echo "======================================================"
GATEWAY_URL=$(minikube service nginx-gateway -n "$NS" --url 2>/dev/null || echo "http://localhost:30080")
echo "Testing gateway at $GATEWAY_URL ..."
curl -s "$GATEWAY_URL/migration/health" | python3 -m json.tool || echo "(gateway not reachable from this machine; check via minikube)"

echo ""
echo "Demo complete. Explanation:"
echo "  The Deployment's ReplicaSet maintains the desired count (2)."
echo "  When a pod is deleted the ReplicaSet immediately schedules a new one."
echo "  Kubernetes liveness/readiness probes gate traffic until the pod is ready."
echo "  Requests are served by the surviving replica throughout the restart cycle."
