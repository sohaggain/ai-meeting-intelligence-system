# Deployment

## Docker (recommended for MVP)
```bash
docker compose up --build -d
```
`docker-compose.yml` provisions PostgreSQL and the API, runs `scripts/init_db.py` on container start, and exposes port 8000. A `HEALTHCHECK` is defined in the Dockerfile.

## Manual (bare metal / VM)
```bash
pip install -r requirements.txt
python -m scripts.init_db
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 2
```
Put a reverse proxy (nginx / Caddy) in front for TLS termination — Zoom and Slack both require HTTPS webhook endpoints.

## Suggested cloud architecture (when moving beyond MVP)

```mermaid
flowchart LR
    Zoom -->|HTTPS webhook| ALB[Load Balancer / API Gateway]
    Slack -->|HTTPS webhook| ALB
    ALB --> ECS[ECS/Fargate or equivalent - FastAPI containers]
    ECS --> RDS[(RDS PostgreSQL)]
    ECS --> CW[CloudWatch Logs]
    ECS -->|outbound| Anthropic[Anthropic API]
    ECS -->|outbound| NotionAPI[Notion API]
    ECS -->|outbound| SlackAPI[Slack API]
    ECS -->|outbound| PMTool[Jira/Asana API]
```

This architecture is a recommendation, not something deployed as part of this repository — no live AWS resources are provisioned by this codebase.

## Environment-specific notes
- Set `APP_ENV=production` and review `LOG_LEVEL`.
- Rotate `INTERNAL_API_KEY`, Zoom/Slack secrets, and all API keys through a secrets manager rather than plain `.env` files in production.
- Run `python -m scripts.init_db` once per environment; introduce Alembic before making further schema changes in a live environment (see Limitations in README).
