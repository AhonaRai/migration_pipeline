#!/usr/bin/env bash
# Deploy the full ABAP Migration Pipeline to Kubernetes.
# Prerequisites: kubectl configured, images pushed to Docker Hub (see README).
set -euo pipefail

NAMESPACE=abap-migration

echo "==> Applying namespace..."
kubectl apply -f k8s/namespace.yaml

echo "==> Applying secrets and config..."
kubectl apply -f k8s/secret.yaml
kubectl apply -f k8s/configmap.yaml

echo "==> Deploying RabbitMQ..."
kubectl apply -f k8s/rabbitmq/
kubectl rollout status deployment/rabbitmq -n "$NAMESPACE"

echo "==> Deploying databases and services..."
kubectl apply -f k8s/code-fetch/
kubectl apply -f k8s/analysis/
kubectl apply -f k8s/migration/
kubectl apply -f k8s/notification/

echo "==> Deploying API Gateway..."
kubectl apply -f k8s/nginx/

echo "==> Waiting for all rollouts..."
kubectl rollout status deployment/code-fetch-service  -n "$NAMESPACE"
kubectl rollout status deployment/analysis-service    -n "$NAMESPACE"
kubectl rollout status deployment/migration-service   -n "$NAMESPACE"
kubectl rollout status deployment/notification-service -n "$NAMESPACE"
kubectl rollout status deployment/nginx-gateway       -n "$NAMESPACE"

echo ""
echo "All deployments ready. Pods:"
kubectl get pods -n "$NAMESPACE"

echo ""
echo "To access via minikube:"
echo "  minikube service nginx-gateway -n $NAMESPACE"
