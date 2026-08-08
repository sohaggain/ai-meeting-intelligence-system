# Setup Guide

## Prerequisites
- Python 3.11+
- PostgreSQL 14+ (or Docker)
- Anthropic API key
- Optional: Zoom Server-to-Server OAuth app, Notion internal integration, Jira or Asana API credentials, Slack app

## 1. Clone and install
```bash
git clone <YOUR_GITHUB_URL>
cd ai-meeting-intelligence-system
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
```

## 2. Configure environment
```bash
cp .env.example .env
```
Fill in at minimum `DATABASE_URL` and `ANTHROPIC_API_KEY`. Leave integration blocks (Zoom/Notion/Jira/Asana/Slack) blank to run with those features disabled — the pipeline degrades gracefully (each integration failure is logged, not fatal, except Slack approval which is required for task creation to trigger).

## 3. Initialize the database
```bash
python -m scripts.init_db
```

## 4. Run
```bash
uvicorn src.main:app --reload
```
Visit `http://localhost:8000/docs`.

## 5. (Optional) Configure Zoom webhook
1. Create a Zoom App with the Webhook Only feature.
2. Subscribe to `recording.completed`.
3. Set the Event notification endpoint URL to `https://<your-host>/webhooks/zoom`.
4. Copy the Secret Token into `ZOOM_WEBHOOK_SECRET_TOKEN`.
5. Zoom will send an `endpoint.url_validation` event first — this service handles it automatically.

## 6. (Optional) Configure Notion
1. Create an internal integration at notion.so/my-integrations.
2. Create a database for meeting summaries; share it with the integration.
3. Set `NOTION_API_KEY` and `NOTION_DATABASE_ID`.

## 7. (Optional) Configure Jira or Asana
Set `TASK_SYSTEM=jira` or `TASK_SYSTEM=asana` and the corresponding credentials block in `.env.example`.

## 8. (Optional) Configure Slack
1. Create a Slack app, add the `chat:write` bot scope, install to your workspace.
2. Enable Interactivity, set the Request URL to `https://<your-host>/webhooks/slack/interactions`.
3. Set `SLACK_BOT_TOKEN` and `SLACK_SIGNING_SECRET`.

## Docker alternative
```bash
cp .env.example .env
docker compose up --build
```
