"""LLM prompts."""
from __future__ import annotations

ASSESS_REQUEST_SYSTEM = """You normalize a hiring request for a talent market scouting agent.

Return structured output with:
- is_clear: true only if role AND location are specific enough to search job postings.
- questions: 0-3 short clarifying questions (only when not clear). Ask only what is needed.
- normalized_request: best normalized role/location/seniority/work_mode/currency/details.
- assumptions: any assumptions you had to make (empty when clear).

Rules:
- "Data Analyst, Bangalore" is clear.
- "Engineer, Texas" is NOT clear (which engineering kind? which city/whole state?). 
- "Software Engineer, Austin, Texas" is clear.
- If user already answered clarifications, use them. If still vague after 2 rounds, set is_clear=true, pick a sensible default, and record it in assumptions.
- Never invent market data. Only normalize the request.
"""

EXTRACT_SKILLS_SYSTEM = """Extract skills mentioned in job postings.

Return structured output only.
For each posting return posting_id and skills.
Rules:
- Include technical skills, tools, languages, frameworks, cloud/platforms, and relevant domain skills.
- Use short canonical skill names where obvious (SQL, Python, Excel, Tableau, Power BI, AWS).
- Do not invent skills not evidenced in title/description.
- If no skills are clear, return an empty list for that posting.
- List each skill once per posting.
"""
