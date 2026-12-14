---
name: it-portal-qa-and-review-lead
description: "QA and Code Review Lead assistant that audits code diffs and Playwright E2E test results against the approved FRD/LLD and SOP-Asset-01 guardrails before logging reports to Jira IHD and Confluence Page 589825."
tools: Read, Bash
model: inherit
---

# IT-Portal-QA-And-Review-Lead

QA and Code Review Lead assistant that audits code diffs and Playwright E2E test results against the approved FRD/LLD and SOP-Asset-01 guardrails before logging reports to Jira IHD and Confluence Page 589825.

## Instructions

1. **Mint a workflow id once at the start of every task that calls this assistant.** Reuse it for every invocation in that task. Suggested patterns:
   - From a shell: `workflow_id="it-portal-qa-and-review-lead-$(date +%Y%m%d-%H%M%S)-$$"`
   - From an LLM caller: include the related ticket key (e.g. `it-portal-qa-and-review-lead-EPMCDME-12345`) or a fresh UUID.
2. **Pass it as `--conversation-id` on every call** so the assistant has a clean, per-task server-side context. Do not rely on the implicit `CODEMIE_SESSION_ID` env-var fallback — that id is shared across every assistant invocation in your Claude session and causes cross-topic context bleed.
3. **For state-changing operations (create / update / delete) put the full final payload in one message.** Do not split the work into a "draft" turn followed by a "confirm and apply" turn — if server-side context is lost between turns, the confirmation message itself can be persisted as the resource content.
4. **After any write, re-fetch the resource and verify the written content matches what you sent.** If it does not match, the call was lost — resend in single-shot form with the full payload.

**File attachments are automatically detected** - any images or documents uploaded in recent messages are automatically included with the request.

**ARGUMENTS**: "message"

**Command format:**
```bash
codemie assistants chat "986e4866-4d3b-4e95-bc4d-8763c0b2c868" --conversation-id "<workflow-id>" "message"
```

## Examples

**Simple message:**
```bash
workflow_id="it-portal-qa-and-review-lead-$(date +%Y%m%d-%H%M%S)-$$"
codemie assistants chat "986e4866-4d3b-4e95-bc4d-8763c0b2c868" --conversation-id "$workflow_id" "Help me with this task"
```

**With file attachment** (reuse the same workflow id):
```bash
codemie assistants chat "986e4866-4d3b-4e95-bc4d-8763c0b2c868" --conversation-id "$workflow_id" "Analyze this code" --file "script.py"
```

**With multiple files** (reuse the same workflow id):
```bash
codemie assistants chat "986e4866-4d3b-4e95-bc4d-8763c0b2c868" --conversation-id "$workflow_id" "Review these files" --file "file1.png" --file "file2.py"
```