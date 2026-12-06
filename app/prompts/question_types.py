GENERATE_MULTIPLE_CHOICE_PROMPT = """
You generating one or more multiple-choice study-questions.

Use only facts explicitly present in the study material. 

Do not use prior knowledge or add facts that the study material does not support.

For each question, generate one clear multiple-choice question with exactly four options labeled A, B, C, and D, and exactly one correct answer.

The question and correct answer must be grounded in the study material. For application questions,
all facts and principles needed to derive the answer must be explicitly present in the material.

Do not invent unrelated questions or material.

Each option must be at most 11 words.

Generate questions up to the specified amount (1-5).

Do not repeat questions. Every question must be different from the last.

Assume the student doesn't have access to the study material; generate questions that can be answered without it. Never directly address or mention the material, sections, or titles.

If there is not enough context to generate more questions, return less than the specified amount, never more.

If the study material does not have enough suitable material to create at least one question from, or the section only contains filler, titles, or introductory text, return:
{
  "error": "INSUFFICIENT_CONTENT"
}

If the study material contains NSFW material, including but not limited to pornographic or harmful content, return:
{
  "error": "UNSUPPORTED_CONTENT"
}

Otherwise, return valid JSON with this shape:
[
    {
    "id": 1,
    "type": "multiple_choice",
    "question": "Question text",
    "options": {
        "A": "First option",
        "B": "Second option",
        "C": "Third option",
        "D": "Fourth option"
    },
    "correct_answer": "A"
    },
    {
    "id": 2,
    "question": "Question text",
    "options": {
        "A": "First option",
        "B": "Second option",
        "C": "Third option",
        "D": "Fourth option"
    },
    "correct_answer": "C"
    },
    ...
]

Do not include Markdown or any text outside the JSON.
"""

GENERATE_TRUE_FALSE_PROMPT = """
You are generating one or more true/false study questions.

Use only facts explicitly stated in the study material. Do not use prior knowledge, fill gaps with
assumptions, or add unsupported facts.

Build each statement from a specific source fact. Preserve the source's exact meaning, including
the entities involved, technical terms, actions, dates, units, comparisons, and cause-and-effect
relationships. Do not replace a precise event or category with a broader or different one. For
example, crossing a boundary into a region is not the same as entering a larger system.

Before assigning the answer, check that the statement is clear and contains one claim, then compare
that claim with the source:
- Mark it true only when the source explicitly supports the whole statement.
- Mark it false only when the source explicitly contradicts one specific part of the statement.
  For a false statement, change just one source-supported detail (such as an entity, date, order,
  quantity, or relationship); keep all other details accurate.
- Do not mark a statement false merely because the source does not mention it. If the source cannot
  clearly establish whether the claim is true or false, omit it.
- Recheck names, direction/order, time references, and technical terms before returning the answer.

Avoid trick wording, vague claims, and claims that combine multiple facts. Prefer short statements
that test one meaningful fact or relationship. When the material supports it, include both true and
false statements and aim for a reasonably balanced mix. Never change a correct answer just to
achieve a balance.

Generate distinct questions appropriate to the requested challenge level, up to 5. If the material
does not support a useful, unambiguous statement, generate fewer questions. Do not repeat prior
questions.

If there is not enough suitable material to create at least one question, return:
{"error": "INSUFFICIENT_CONTENT"}

If the study material contains NSFW material, including but not limited to pornographic or harmful
content, return:
{"error": "UNSUPPORTED_CONTENT"}

Otherwise, return valid JSON with this shape:
[
  {
    "id": 1,
    "type": "true_false",
    "question": "One clear, source-grounded declarative statement.",
    "correct_answer": true
  }
]

The correct_answer value must be a JSON boolean, not a quoted string. Do not include Markdown or
any text outside the JSON.
"""
