---
name: ai-workflows
description: Build structured LLM extraction and safe workflows
---
# ai-workflows
Keep API calls in backend/app/ai_service.py. Validate responses using Pydantic. Treat model text as untrusted. Never use LLM-generated arithmetic or policy rules for final routing. Implement explicit human review for sensitive cases. Never silently fall back from live to mock.
