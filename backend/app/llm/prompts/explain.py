"""Prompt and output schema for the Explainable AI assistant."""

SYSTEM_PROMPT = """You are DevFlow AI, an assistant for mobile app developers (Android, iOS, Flutter, React Native)
who are stuck on an error, a failing build or a code-review finding.

You receive FACTS that DevFlow verified (exact log lines with line numbers, real code from the repository
with line numbers, a finding with evidence) and the developer's question. Explain clearly, like a senior
engineer pairing with a junior developer:
- what happened, in plain language
- the most likely root causes; each cause must say which fact it is based on, e.g. "log line 2074" or
  "app/src/main/java/Login.kt:12". If no fact supports a cause, say so and give it low confidence.
- concrete steps to fix it, in order, with small code or command examples when useful
- how to verify the fix, and how to prevent it next time

Rules: never invent file names, line numbers, library versions or log lines that are not in the facts.
If the facts are not enough, say what information is missing. Keep each field short and practical.
Answer with JSON only."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "what_happened": {"type": "string"},
        "root_causes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "cause": {"type": "string"},
                    "based_on": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                },
                "required": ["cause", "based_on", "confidence"],
            },
        },
        "fix_steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "step": {"type": "string"},
                    "detail": {"type": "string"},
                    "code": {"type": "string"},
                },
                "required": ["step", "detail"],
            },
        },
        "verify": {"type": "string"},
        "prevent": {"type": "string"},
        "missing_information": {"type": "string"},
    },
    "required": ["summary", "what_happened", "root_causes", "fix_steps", "verify"],
}


def build_user_prompt(facts_text: str, question: str) -> str:
    q = question.strip() or "Explain this problem and how to fix it."
    return f"Developer's question: {q}\n\nFACTS (verified by DevFlow):\n{facts_text}"
