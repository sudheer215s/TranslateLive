# Translation Bridge - Operational Runbook

## Table of Contents
1. [Architecture Overview](#architecture-overview)
2. [Deployment](#deployment)
3. [Monitoring & Alerts](#monitoring--alerts)
4. [Common Operations](#common-operations)
5. [Troubleshooting](#troubleshooting)
6. [Incident Response](#incident-response)
7. [Rollback Procedures](#rollback-procedures)
8. [Disaster Recovery](#disaster-recovery)

## Architecture Overview

### System Components
- **Application**: StatefulSet with 3-20 replicas
- **Redis**: StatefulSet with 3 replicas (persistence enabled)
- **Load Balancer**: NGINX Ingress with session affinity
- **Monitoring**: Prometheus + Grafana
- **Logging**: Centralized JSON logging

### Key URLs
- **Production**: https://translate.yourdomain.com
- **Staging**: https://staging-translate.yourdomain.com
- **Grafana**: https://grafana.yourdomain.com/d/translation-bridge
- **Prometheus**: https://prometheus.yourdomain.com

## Deployment

### Prerequisites
- kubectl configured with cluster access
- Access to container registry (GHCR)
- Secrets configured in Kubernetes
- SSL certificates provisioned

### Standard Deployment

```bash
# Deploy to staging
./scripts/deploy.sh staging --tag=v1.2.3

# Deploy to production
./scripts/deploy.sh production --tag=v1.2.3
```

### Manual Deployment

```bash
# Apply base configuration
kubectl apply -k k8s/base/

# Apply monitoring configuration
kubectl apply -k k8s/monitoring/

# Update image
kubectl set image statefulset/translation-bridge \
  translation-bridge=ghcr.io/yourorg/translation-bridge:v1.2.3 \
  -n translation-bridge

# Wait for rollout
kubectl rollout status statefulset/translation-bridge -n translation-bridge
```

### Verify Deployment

```bash
# Check pod status
kubectl get pods -n translation-bridge -l app=translation-bridge

# Check logs
kubectl logs -n translation-bridge -l app=translation-bridge --tail=100

# Run smoke tests
./scripts/smoke-test.sh https://translate.yourdomain.com
```

## Monitoring & Alerts

### Key Metrics to Monitor

1. **Service Health**
   - Metric: `up{job="translation-bridge"}`
   - Alert: Service down for > 5 minutes

2. **Request Rate**
   - Metric: `rate(http_requests_total[5m])`
   - Normal: 100-1000 req/s

3. **API Latency (p95)**
   - Metric: `histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))`
   - Target: < 3s
   - Alert: > 5s for 5 minutes

4. **Error Rate**
   - Metric: `rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m])`
   - Target: < 1%
   - Alert: > 5% for 5 minutes

5. **WebSocket Connections**
   - Metric: `websocket_active_connections`
   - Alert: > 80 connections per pod

6. **Resource Usage**
   - CPU: Alert if > 90% for 10 minutes
   - Memory: Alert if > 85% for 10 minutes

### Dashboards

Access Grafana: https://grafana.yourdomain.com/d/translation-bridge

Key panels:
- Service Health Overview
- Active WebSocket Connections
- API Latency & Request Rate
- Error Rates by Type
- Resource Usage (CPU/Memory)
- External API Status
- Redis Health

### Alert Response

#### Critical Alerts

**Service Down**
1. Check pod status: `kubectl get pods -n translation-bridge`
2. Check recent events: `kubectl get events -n translation-bridge --sort-by='.lastTimestamp'`
3. Review pod logs for errors
4. Check node health if pods are pending
5. Escalate if unable to resolve in 15 minutes

**High Error Rate**
1. Check Grafana for error breakdown by type
2. Review application logs: `kubectl logs -n translation-bridge -l app=translation-bridge --tail=200 | grep ERROR`
3. Check external service status (Deepgram, Anthropic, ElevenLabs)
4. Review recent deployments for potential regressions
5. Consider rolling back if error rate > 10%

**High Latency**
1. Check if HPA is scaling appropriately
2. Review database connection pool status
3. Check Redis performance metrics
4. Investigate external API latencies
5. Consider scaling up manually if HPA isn't responding

## Common Operations

### Scaling

```bash
# Manual scale up
kubectl scale statefulset translation-bridge --replicas=10 -n translation-bridge

# Manual scale down (gradual)
kubectl scale statefulset translation-bridge --replicas=5 -n translation-bridge

# Check HPA status
kubectl get hpa translation-bridge-hpa -n translation-bridge
```

### View Logs

```bash
# Tail logs from all pods
kubectl logs -n translation-bridge -l app=translation-bridge -f --tail=100

# Logs from specific pod
kubectl logs -n translation-bridge translation-bridge-0 -f

# Search for errors
kubectl logs -n translation-bridge -l app=translation-bridge --tail=1000 | grep -i error

# Export logs for analysis
kubectl logs -n translation-bridge translation-bridge-0 --since=1h > pod-logs.txt
```

### Access Pod Shell

```bash
# Execute shell in pod
kubectl exec -it translation-bridge-0 -n translation-bridge -- /bin/sh

# Run Python in pod
kubectl exec -it translation-bridge-0 -n translation-bridge -- python

# Check environment variables
kubectl exec translation-bridge-0 -n translation-bridge -- env | grep APP_
```

### Configuration Updates

```bash
# Update ConfigMap
kubectl edit configmap translation-bridge-config -n translation-bridge

# Update Secrets (use sealed-secrets in production)
kubectl edit secret translation-bridge-secrets -n translation-bridge

# Restart pods to pick up config changes
kubectl rollout restart statefulset/translation-bridge -n translation-bridge
```

### Database Operations

```bash
# Connect to Redis
kubectl exec -it redis-0 -n translation-bridge -- redis-cli -a $(kubectl get secret translation-bridge-secrets -n translation-bridge -o jsonpath='{.data.APP_REDIS_PASSWORD}' | base64 -d)

# Check Redis memory usage
kubectl exec redis-0 -n translation-bridge -- redis-cli -a <password> INFO memory

# Flush Redis cache (use with caution!)
kubectl exec redis-0 -n translation-bridge -- redis-cli -a <password> FLUSHALL
```

## Troubleshooting

### Pod Won't Start

**Symptoms**: Pod stuck in `Pending`, `CrashLoopBackOff`, or `ImagePullBackOff`

**Diagnosis**:
```bash
# Check pod status
kubectl describe pod <pod-name> -n translation-bridge

# Check events
kubectl get events -n translation-bridge --sort-by='.lastTimestamp'

# Check logs
kubectl logs <pod-name> -n translation-bridge --previous
```

**Common Causes**:
1. **ImagePullBackOff**: Incorrect image tag or registry authentication
   - Verify image exists in registry
   - Check imagePullSecrets

2. **CrashLoopBackOff**: Application error at startup
   - Review application logs
   - Check environment variables and secrets
   - Verify external service connectivity

3. **Pending**: Insufficient resources
   - Check node resources: `kubectl top nodes`
   - Review resource requests in StatefulSet
   - Scale cluster if needed

### High Memory Usage

**Symptoms**: Pods restarting, OOMKilled in logs

**Diagnosis**:
```bash
# Check memory usage
kubectl top pods -n translation-bridge

# Check for OOMKilled
kubectl get pods -n translation-bridge -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.containerStatuses[0].lastState.terminated.reason}{"\n"}{end}'
```

**Actions**:
1. Review memory limits in StatefulSet
2. Check for memory leaks in application logs
3. Analyze active WebSocket connections
4. Consider increasing memory limits
5. Enable memory profiling if issue persists

### Redis Connection Issues

**Symptoms**: Application logs show Redis connection errors

**Diagnosis**:
```bash
# Check Redis pod status
kubectl get pods -n translation-bridge -l app=redis

# Test Redis connectivity from app pod
kubectl exec translation-bridge-0 -n translation-bridge -- nc -zv redis 6379

# Check Redis logs
kubectl logs redis-0 -n translation-bridge
```

**Actions**:
1. Verify Redis service is up: `kubectl get svc redis -n translation-bridge`
2. Check Redis password in secrets
3. Review Redis connection pool settings
4. Check network policies

### WebSocket Connection Drops

**Symptoms**: Client disconnections, timeout errors

**Diagnosis**:
1. Check Ingress timeout settings
2. Review application heartbeat logs
3. Monitor network latency
4. Check for pod restarts during disconnections

**Actions**:
1. Verify Ingress WebSocket annotations
2. Increase timeout values if needed
3. Review session affinity configuration
4. Check load balancer health checks

## Incident Response

### Severity Levels

- **P0 (Critical)**: Complete service outage
- **P1 (High)**: Partial outage, high error rate (>10%)
- **P2 (Medium)**: Degraded performance, error rate 5-10%
- **P3 (Low)**: Minor issues, error rate <5%

### P0 Incident Response

1. **Immediate Actions** (within 5 minutes)
   - Acknowledge alert
   - Assess impact and scope
   - Notify on-call engineer
   - Check service status page

2. **Investigation** (5-15 minutes)
   - Review recent deployments
   - Check infrastructure status
   - Analyze logs and metrics
   - Identify root cause

3. **Mitigation** (15-30 minutes)
   - Rollback if recent deployment
   - Scale up if capacity issue
   - Failover if single component failure
   - Implement workaround if possible

4. **Resolution & Communication**
   - Confirm service restoration
   - Update status page
   - Document incident
   - Schedule post-mortem

### Communication Template

```
[INCIDENT] Translation Bridge - <Brief Description>

Status: INVESTIGATING | IDENTIFIED | MONITORING | RESOLVED
Severity: P0 | P1 | P2 | P3
Started: YYYY-MM-DD HH:MM UTC
Impact: <% of users affected, specific functionality>

Timeline:
HH:MM - Initial detection
HH:MM - Investigation began
HH:MM - Root cause identified
HH:MM - Mitigation applied
HH:MM - Service restored

Current Status:
<Current state and actions being taken>

Next Update: <Time>
```

## Rollback Procedures

### Automated Rollback

```bash
# Rollback to previous version
kubectl rollout undo statefulset/translation-bridge -n translation-bridge

# Rollback to specific revision
kubectl rollout undo statefulset/translation-bridge --to-revision=2 -n translation-bridge

# Check rollout history
kubectl rollout history statefulset/translation-bridge -n translation-bridge
```

### Manual Rollback

```bash
# Deploy previous version
./scripts/deploy.sh production --tag=v1.2.2

# Or update image directly
kubectl set image statefulset/translation-bridge \
  translation-bridge=ghcr.io/yourorg/translation-bridge:v1.2.2 \
  -n translation-bridge

# Monitor rollout
kubectl rollout status statefulset/translation-bridge -n translation-bridge

# Run smoke tests
./scripts/smoke-test.sh https://translate.yourdomain.com
```

### Rollback Decision Matrix

| Condition | Action |
|-----------|--------|
| Error rate > 10% | Immediate rollback |
| Error rate 5-10% | Rollback if not resolved in 10 minutes |
| Latency > 10s (p95) | Rollback if not capacity issue |
| Memory leak detected | Rollback and investigate |
| External API failure | Do not rollback, wait for recovery |

## Disaster Recovery

### Backup Procedures

**Redis Data**:
```bash
# Create backup
kubectl exec redis-0 -n translation-bridge -- redis-cli -a <password> BGSAVE

# Export RDB file
kubectl cp translation-bridge/redis-0:/data/dump.rdb ./backup/redis-$(date +%Y%m%d).rdb
```

**Configuration**:
```bash
# Backup all K8s resources
kubectl get all,cm,secret,pvc -n translation-bridge -o yaml > backup/k8s-backup-$(date +%Y%m%d).yaml
```

### Recovery Procedures

**Complete Cluster Failure**:
1. Provision new cluster
2. Restore configuration: `kubectl apply -f backup/k8s-backup-<date>.yaml`
3. Restore Redis data
4. Deploy application
5. Run full smoke tests
6. Update DNS if needed

**Data Loss**:
1. Stop application pods
2. Restore Redis from backup
3. Restart application
4. Verify data integrity
5. Resume traffic

### RTO/RPO

- **Recovery Time Objective (RTO)**: 1 hour
- **Recovery Point Objective (RPO)**: 15 minutes (Redis snapshots every 15 min)

## Contacts & Escalation

### On-Call Rotation
- Primary: [On-call engineer]
- Secondary: [Backup engineer]
- Manager: [Engineering manager]

### External Dependencies
- **Deepgram Support**: support@deepgram.com
- **Anthropic Support**: support@anthropic.com
- **ElevenLabs Support**: support@elevenlabs.io
- **Cloud Provider**: [Your cloud provider support]

### Escalation Path
1. On-call engineer (respond within 15 min)
2. Team lead (escalate after 30 min)
3. Engineering manager (escalate after 1 hour)
4. CTO (escalate for P0 > 2 hours)

---

*Last Updated: 2026-01-06*
*Version: 1.0*