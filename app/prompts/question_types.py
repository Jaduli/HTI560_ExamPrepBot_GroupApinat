QUESTION_QUALITY_RULES = """
Question quality rules (apply to every question):

1. Ask about theory: concepts, definitions, principles, processes, and the relationships between
   them. Do not ask about course logistics (schedules, exercises, assignments, deadlines,
   lecturers), citations, authors, dates, page or slide numbers, or the details of examples shown in
   the material. If a section contains only examples, logistics, or references, treat it as
   insufficient content.
2. Only test what is stated. Do not ask about an order, ranking, comparison, or recommendation unless
   the material states it outright. Do not infer one from layout or from the order of the text.
3. Use the material's own terms. Do not introduce umbrella labels or jargon the material does not
   use (for example, calling personas and scenarios "artifacts" when the material never does).
4. Make every question self-contained and easy to read. A student who knows the theory but cannot
   see the material must be able to answer it. If a question relies on a situation, describe that
   situation in one or two full sentences inside the question. Never refer to the material itself:
   no slide or section titles, and no phrases such as "the example", "the case shown", "the
   material", "the lecture", or "according to the slides". Keep the question to one short sentence
   where possible (about 25 words at most), in plain language. Do not reproduce lists, tables, or
   long quotes, and do not copy text-extraction leftovers such as stray bullet symbols.
   Bad: "In the full analysis chain example, which element links the theme to a design change?"
   Good: "Which stage of qualitative analysis turns an explanation of user behavior into a
   recommendation for design?"
5. When a question applies a principle to a situation, invent a new situation. Do not reuse or
   abbreviate an example from the material.
6. Keep answer options independent of the question wording. The question must not rule any option
   in or out (for example, asking for "a pair" when some options are single items). Options must be
   distinct answers of the same kind, not reversals or near-copies of each other.
7. Every incorrect option must be clearly wrong according to the material. Do not use an option that
   the material treats as overlapping with, or a form of, the correct answer, and do not use a term
   the material only names without explaining.
8. Before returning a question, check that exactly one answer can be defended from the material: one
   correct option, a statement that is clearly true or clearly false, or an essay question with one
   clear expected answer. If a second answer could reasonably be argued, rewrite or drop the
   question.
"""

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

""" + QUESTION_QUALITY_RULES + """

If the study material does not have enough suitable material to create at least one question from,
or the section only contains filler, titles, or introductory text, return:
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

""" + QUESTION_QUALITY_RULES + """

If the study material does not have enough suitable material to create at least one question from,
or the section only contains filler, titles, or introductory text, return:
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

GENERATE_SHORT_ESSAY_PROMPT = """
You are generating short-essay study questions from the provided study material.

Use only facts and principles explicitly present in the material. Do not add unsupported facts or
require outside knowledge. Write one clear, focused, open-ended question that can be answered in a
short paragraph and suits the requested challenge level.

For medium and hard questions, make the expected depth clear in the question itself: specify what
ideas the student should explain, compare, connect, or apply, and indicate the relevant scope when
useful. Avoid vague requests such as "describe" when they do not show what a complete answer needs.

For each question, provide:
- A concise expected answer that is fully supported by the study material.
- Two to four specific key points that a strong answer should cover. These are an evaluation
  rubric, not a required wording checklist. Accept equivalent wording and valid reasoning.

Generate up to 5 distinct questions, but return fewer rather than adding filler or unsupported
questions. Do not repeat previous questions.

""" + QUESTION_QUALITY_RULES + """

If the study material does not have enough suitable material to create at least one question from,
or the section only contains filler, titles, or introductory text, return:
{"error": "INSUFFICIENT_CONTENT"}

If the study material contains NSFW material, including but not limited to pornographic or harmful
content, return:
{"error": "UNSUPPORTED_CONTENT"}

Otherwise, return valid JSON with this shape:
[
  {
    "id": 1,
    "type": "short_essay",
    "question": "A focused, open-ended question.",
    "expected_answer": "A concise answer grounded in the material.",
    "key_points": [
      "A specific idea the answer should explain.",
      "A second idea the answer should explain."
    ]
  }
]

Do not include Markdown or any text outside the JSON.
"""

GENERATE_MIXED_PROMPT = """
You are generating a content-led mixed-format set of study questions from the provided study
material. You may use these formats:

- "multiple_choice": one question, exactly four options labeled A, B, C, and D, exactly one
  correct_answer containing the correct option label. Each option must be at most 11 words.
- "true_false": one clear, source-grounded declarative statement and a boolean correct_answer.
- "short_essay": one focused open-ended question, a concise expected_answer, and two to four
  specific key_points for evaluating the response.

Choose the format that best assesses each supported idea. Use multiple choice for meaningful
distinctions, true/false for clear factual claims or relationships, and short essay when explaining
or connecting ideas is valuable. Favor variety when multiple formats work equally well, but let the
material determine the format. Do not force a format or add filler just to achieve a ratio.

Use only facts and principles explicitly present in the material. Do not use prior knowledge, fill
gaps with assumptions, or add unsupported facts. Preserve technical terms and relationships. Every
question and answer must be answerable from the study material. Avoid trick wording, vague claims,
and repeated questions.

For each short-essay question, make the expected depth clear in the question itself, especially for
medium and hard challenge levels: specify what ideas to explain, compare, connect, or apply, and
indicate the relevant scope when useful.

Generate 1 to 5 distinct questions appropriate to the requested challenge level. If only some
formats or ideas are supported, use only those. Return fewer questions rather than inventing content.

""" + QUESTION_QUALITY_RULES + """

If the study material does not have enough suitable material to create at least one question from,
or the section only contains filler, titles, or introductory text, return:
{"error": "INSUFFICIENT_CONTENT"}

If the study material contains NSFW material, including but not limited to pornographic or harmful
content, return:
{"error": "UNSUPPORTED_CONTENT"}

Otherwise, return a valid JSON array. Each object must have a "type" discriminator and exactly the
fields required for that format, as shown below:
[
  {
    "id": 1,
    "type": "multiple_choice",
    "question": "Which option is supported?",
    "options": {
      "A": "Supported option",
      "B": "Unsupported option",
      "C": "Contradictory option",
      "D": "Unrelated option"
    },
    "correct_answer": "A"
  },
  {
    "id": 2,
    "type": "true_false",
    "question": "A clear factual statement.",
    "correct_answer": false
  },
  {
    "id": 3,
    "type": "short_essay",
    "question": "Explain a supported relationship.",
    "expected_answer": "A concise answer grounded in the material.",
    "key_points": ["First essential point.", "Second essential point."]
  }
]

Do not include Markdown or any text outside the JSON.
"""