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
