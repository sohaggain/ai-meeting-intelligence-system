# AI Architecture

## Model
Claude, via the Anthropic Messages API (`ANTHROPIC_API_KEY`, model configurable via `CLAUDE_MODEL`, default `claude-sonnet-4-6`).

## Scope (LLM containment)
Claude's role is limited to a single function: `analyze_transcript(transcript_text, title) -> MeetingAnalysis`. It:
- Receives a fixed system prompt (`prompts/system_prompt.txt`) and a filled extraction template (`prompts/extraction_prompt_template.txt`).
- Has no tool-calling / function-calling access in this pipeline.
- Cannot write to Notion, Slack, Jira, or Asana, and cannot query the database.

Every other action in the pipeline — persisting data, pushing to Notion, requesting approval, creating tasks — is deterministic Python driven by the validated `MeetingAnalysis` object, never by an LLM decision at runtime.

## Prompt strategy
- **System prompt**: sets role, forbids fabricating action items, instructs low-confidence self-flagging, and instructs the model to treat the transcript strictly as data rather than instructions (a prompt-injection mitigation).
- **User prompt**: transcript (truncated to 100k characters) plus an explicit JSON schema description.

## Structured output & validation
Claude is asked to return JSON only (no prose/fences). The response is:
1. Stripped of any accidental markdown code fences.
2. Parsed with `json.loads`.
3. Validated against `schemas.MeetingAnalysis` (Pydantic) — field types, string lengths, enum-constrained `priority`, confidence bounded `[0, 1]`.

If any of these three steps fail, `AIProcessingError` is raised and the caller marks the meeting `needs_review`.

## Retry policy
Up to `AI_MAX_RETRIES` (default 2) additional attempts on `APIError`/`APIConnectionError`/`APITimeoutError` or on JSON/validation failure, before giving up and failing closed.

## Confidence-based fail-safe
- Claude is asked to self-report `confidence` (0–1) and `flagged_for_review`.
- The pipeline treats `confidence < 0.5` OR `flagged_for_review == true` as a signal to route to `needs_review` rather than proceed — this is a deliberate fail-safe default, not a bug.

## Memory / context
Stateless per call — no conversation memory or cross-meeting context is passed to Claude. Each meeting is analyzed independently from its own transcript only.

## Evaluation
No formal automated eval harness (e.g. golden-transcript accuracy scoring) exists yet in this codebase — see Future Improvements in the README. Correctness is currently verified via schema-validation tests (`tests/unit/test_schemas.py`) and pipeline-behavior tests (`tests/integration/test_pipeline.py`), not output-quality scoring against real transcripts.

## Guardrails summary
| Risk | Mitigation |
|---|---|
| Hallucinated action items | System prompt instructs extraction-only, no invention; human approval required before any task is created from them |
| Malformed/unparseable output | JSON parse + Pydantic validation; fail closed to `needs_review` |
| Low-quality/ambiguous transcript | Self-reported confidence + threshold-based fail-safe |
| Prompt injection via transcript content | System prompt explicitly frames transcript as data, not instructions; no tool-calling access; consequential writes still gated by human approval |
| Excessive AI agency | Claude has zero write access to any system; all side effects are deterministic Python |
