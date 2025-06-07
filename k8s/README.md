# Kubernetes Deployment for Translation Bridge

This directory contains Kubernetes manifests for deploying Translation Bridge to production.

## Directory Structure

```
k8s/
├── base/                   # Base Kubernetes resources
│   ├── namespace.yaml      # Namespace definition
│   ├── configmap.yaml      # Application configuration
│   ├── secret.yaml         # Secrets (template only)
│   ├── statefulset.yaml    # Application StatefulSet
│   ├── service.yaml        # Application Service
│   ├── ingress.yaml        # Ingress configuration
│   ├── redis-statefulset.yaml  # Redis StatefulSet
│   ├── redis-service.yaml      # Redis Service
│   └── kustomization.yaml      # Kustomize config
├── monitoring/             # Monitoring resources
│   ├── hpa.yaml           # Horizontal Pod Autoscaler
│   ├── pdb.yaml           # Pod Disruption Budgets
│   ├── servicemonitor.yaml    # Prometheus ServiceMonitor
│   ├── prometheusrule.yaml    # Prometheus alerting rules
│   └── grafana-dashboard.json # Grafana dashboard
└── overlays/              # Environment-specific overlays (future)
    ├── staging/
    └── production/
```

## Prerequisites

- Kubernetes cluster (v1.24+)
- kubectl CLI configured
- kustomize (or use kubectl kustomize)
- NGINX Ingress Controller installed
- cert-manager installed (for TLS)
- Prometheus Operator installed (for monitoring)

## Quick Start

### 1. Update Configuration

Before deploying, update the following files:

**`base/secret.yaml`**: Add your API keys
```yaml
stringData:
  APP_DEEPGRAM_API_KEY: "your-actual-key"
  APP_ANTHROPIC_API_KEY: "your-actual-key"
  APP_ELEVENLABS_API_KEY: "your-actual-key"
  APP_REDIS_PASSWORD: "your-secure-password"
```

**`base/ingress.yaml`**: Update domain name
```yaml
spec:
  tls:
  - hosts:
    - your-domain.com  # <-- Update this
  rules:
  - host: your-domain.com  # <-- Update this
```

**`base/configmap.yaml`**: Update CORS origins and other settings
```yaml
data:
  APP_CORS_ORIGINS: "https://your-domain.com"  # <-- Update this
```

### 2. Deploy Base Resources

```bash
# Create namespace and base resources
kubectl apply -k base/

# Verify deployment
kubectl get all -n translation-bridge
```

### 3. Deploy Monitoring

```bash
# Apply monitoring resources
kubectl apply -k monitoring/

# Verify HPA and PDB
kubectl get hpa,pdb -n translation-bridge
```

### 4. Verify Deployment

```bash
# Check pods are running
kubectl get pods -n translation-bridge

# Check StatefulSet status
kubectl get statefulset -n translation-bridge

# View logs
kubectl logs -n translation-bridge -l app=translation-bridge --tail=50

# Test service
kubectl port-forward -n translation-bridge svc/translation-bridge 8000:80
# Then visit http://localhost:8000/health
```

## Configuration Details

### StatefulSet

- **Replicas**: Starts with 3, can scale to 20 via HPA
- **Resources**:
  - Requests: 500m CPU, 1Gi Memory
  - Limits: 2000m CPU, 2Gi Memory
- **Probes**:
  - Liveness: `/health/liveness` (30s initial delay)
  - Readiness: `/health/readiness` (10s initial delay)
- **Security**: Runs as non-root user (UID 1000)

### Service

- **Type**: ClusterIP
- **Session Affinity**: ClientIP (3600s timeout)
- **Ports**:
  - 80: HTTP traffic
  - 9090: Prometheus metrics

### Ingress

- **Features**:
  - Cookie-based session affinity
  - WebSocket support
  - Rate limiting (100 req/s)
  - TLS/SSL termination
  - Security headers
- **Timeouts**:
  - Read: 3600s
  - Send: 3600s
  - Connect: 60s

### Redis

- **Replicas**: 3 (StatefulSet)
- **Storage**: 10Gi persistent volume per replica
- **Memory**: 1GB with allkeys-lru eviction
- **Persistence**: AOF enabled

### HPA (Horizontal Pod Autoscaler)

Scales based on:
- CPU utilization (target: 70%)
- Memory utilization (target: 75%)
- Active WebSocket connections (target: 50 per pod)

Scaling behavior:
- **Scale Up**: Fast (up to 4 pods/30s, 100%/30s)
- **Scale Down**: Conservative (up to 2 pods/60s, 50%/60s, 5min stabilization)

### PDB (Pod Disruption Budget)

- **Translation Bridge**: Minimum 2 pods available during disruptions
- **Redis**: Minimum 2 pods available during disruptions

## Monitoring

### Metrics

Application exports Prometheus metrics on port 9090:
- HTTP request metrics (rate, latency, errors)
- WebSocket connection metrics
- External API metrics
- Circuit breaker states
- Resource usage

### Alerts

Critical alerts configured in `prometheusrule.yaml`:
- Service down > 5 minutes
- High error rate (> 5%)
- High latency (p95 > 3s)
- Resource exhaustion
- WebSocket errors
- External API failures
- Circuit breaker open

### Grafana Dashboard

Import `monitoring/grafana-dashboard.json` to Grafana for visualization:
- Service health overview
- Request rate and latency
- Active WebSocket connections
- Error rates by type
- Resource usage (CPU/Memory)
- Redis health
- External API status

## Security

### Secrets Management

⚠️ **IMPORTANT**: Never commit actual secrets to git!

Use one of these approaches in production:

1. **Sealed Secrets**:
```bash
kubeseal --format=yaml < secret.yaml > sealed-secret.yaml
kubectl apply -f sealed-secret.yaml
```

2. **External Secrets Operator**:
```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: translation-bridge-secrets
spec:
  secretStoreRef:
    name: aws-secretsmanager
  target:
    name: translation-bridge-secrets
  data:
  - secretKey: APP_DEEPGRAM_API_KEY
    remoteRef:
      key: translation-bridge/deepgram-key
```

3. **HashiCorp Vault**:
```yaml
apiVersion: secrets-store.csi.x-k8s.io/v1
kind: SecretProviderClass
metadata:
  name: vault-translation-bridge
spec:
  provider: vault
  parameters:
    vaultAddress: "https://vault.example.com"
    roleName: "translation-bridge"
```

### Network Policies

(Optional) Add network policies to restrict pod communication:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: translation-bridge-netpol
  namespace: translation-bridge
spec:
  podSelector:
    matchLabels:
      app: translation-bridge
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - namespaceSelector:
        matchLabels:
          name: ingress-nginx
    ports:
    - protocol: TCP
      port: 8000
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: redis
    ports:
    - protocol: TCP
      port: 6379
  - to:
    - namespaceSelector: {}
    ports:
    - protocol: TCP
      port: 53
    - protocol: UDP
      port: 53
  - to:
    - namespaceSelector: {}
    ports:
    - protocol: TCP
      port: 443
```

## Scaling

### Manual Scaling

```bash
# Scale application
kubectl scale statefulset translation-bridge --replicas=10 -n translation-bridge

# Verify scaling
kubectl get pods -n translation-bridge -w
```

### Auto-Scaling

HPA automatically scales based on metrics. To adjust HPA:

```bash
# Edit HPA
kubectl edit hpa translation-bridge-hpa -n translation-bridge

# Check HPA status
kubectl get hpa -n translation-bridge
kubectl describe hpa translation-bridge-hpa -n translation-bridge
```

## Troubleshooting

### Pods Not Starting

```bash
# Check pod status
kubectl get pods -n translation-bridge

# Describe pod
kubectl describe pod <pod-name> -n translation-bridge

# Check events
kubectl get events -n translation-bridge --sort-by='.lastTimestamp'

# View logs
kubectl logs <pod-name> -n translation-bridge
```

### Connection Issues

```bash
# Test service DNS
kubectl run -it --rm debug --image=busybox --restart=Never -n translation-bridge -- nslookup translation-bridge

# Test Redis connectivity
kubectl run -it --rm debug --image=redis:alpine --restart=Never -n translation-bridge -- redis-cli -h redis -p 6379 ping

# Check endpoints
kubectl get endpoints -n translation-bridge
```

### Performance Issues

```bash
# Check resource usage
kubectl top pods -n translation-bridge
kubectl top nodes

# Check HPA metrics
kubectl get hpa -n translation-bridge -o yaml

# Review logs for errors
kubectl logs -n translation-bridge -l app=translation-bridge --tail=200 | grep ERROR
```

## Updating

### Rolling Update

```bash
# Update image
kubectl set image statefulset/translation-bridge \
  translation-bridge=ghcr.io/yourorg/translation-bridge:v1.2.0 \
  -n translation-bridge

# Watch rollout
kubectl rollout status statefulset/translation-bridge -n translation-bridge

# Check rollout history
kubectl rollout history statefulset/translation-bridge -n translation-bridge
```

### Rollback

```bash
# Rollback to previous version
kubectl rollout undo statefulset/translation-bridge -n translation-bridge

# Rollback to specific revision
kubectl rollout undo statefulset/translation-bridge --to-revision=2 -n translation-bridge
```

### Configuration Update

```bash
# Edit ConfigMap
kubectl edit configmap translation-bridge-config -n translation-bridge

# Restart pods to pick up changes
kubectl rollout restart statefulset/translation-bridge -n translation-bridge
```

## Cleanup

```bash
# Delete all resources
kubectl delete -k base/
kubectl delete -k monitoring/

# Or delete namespace (removes everything)
kubectl delete namespace translation-bridge
```

## Additional Resources

- [Operational Runbook](../docs/RUNBOOK.md)
- [Deployment Scripts](../scripts/)
- [CI/CD Pipeline](../.github/workflows/ci-cd.yaml)
- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [Prometheus Operator](https://prometheus-operator.dev/)
- [NGINX Ingress Controller](https://kubernetes.github.io/ingress-nginx/)
