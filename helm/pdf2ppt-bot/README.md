# pdf2ppt-bot Helm Chart

Helm chart for deploying the Telegram PDF -> legacy PPT (`.ppt`) bot on Kubernetes.

## Prerequisites

- Kubernetes cluster
- `helm` v3
- Docker image built and pushed to a registry

## Install

### Option A: pass token directly (creates Kubernetes Secret)

```bash
helm upgrade --install pdf2ppt-bot ./helm/pdf2ppt-bot \
  --set image.repository=your-registry/pdf2ppt-bot \
  --set image.tag=latest \
  --set telegram.token=YOUR_NEW_BOT_TOKEN
```

### Option B: use an existing secret (recommended)

```bash
kubectl create secret generic pdf2ppt-bot-telegram \
  --from-literal=TELEGRAM_BOT_TOKEN=YOUR_NEW_BOT_TOKEN

helm upgrade --install pdf2ppt-bot ./helm/pdf2ppt-bot \
  --set image.repository=your-registry/pdf2ppt-bot \
  --set image.tag=latest \
  --set telegram.existingSecret=pdf2ppt-bot-telegram
```

## Notes

- This bot uses Telegram polling, so keep `replicaCount=1`.
- The chart defaults to `strategy.type=Recreate` to avoid two pods polling at the same time during updates.
- Tune `env.RENDER_DPI` and `resources` depending on PDF size and required quality.
