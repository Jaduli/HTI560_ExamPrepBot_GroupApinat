import asyncio
import json
import unittest
from unittest.mock import patch

from app import create_app
from app.routes import actions, chat
from app.services import ai_service


class GenerateQuestionsRouteTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_batch_preserves_prior_stems_and_advances_sampling_offset(self):
        chunks = [f"chunk {index}" for index in range(4)]
        calls = []

        async def generate_question(chunk, question_type, challenge_level, previous_questions):
            calls.append((chunk, list(previous_questions), challenge_level))
            question_number = len(calls)
            return (
                [
                    {
                        "id": question_number,
                        "question": f"Generated question {question_number}",
                        "options": {
                            "A": "Option A",
                            "B": "Option B",
                            "C": "Option C",
                            "D": "Option D",
                        },
                        "correct_answer": "A",
                    }
                ],
                None,
            )

        with (
            patch.object(actions, "clean_study_text", return_value="cleaned study text"),
            patch.object(actions, "chunk_text", return_value=chunks),
            patch.object(actions, "generate_question_response", side_effect=generate_question),
        ):
            first_response = self.client.post(
                "/api/generate_questions",
                data={
                    "question_type": "multiple_choice",
                    "file_text": "study text",
                    "challenge_level": "hard",
                    "previous_questions": json.dumps(["Earlier question"]),
                    "chunk_offset": "0",
                },
            )
            previous_questions = [
                "Earlier question",
                "Generated question 1",
                "Generated question 2",
                "Generated question 3",
            ]
            second_response = self.client.post(
                "/api/generate_questions",
                data={
                    "question_type": "multiple_choice",
                    "file_text": "study text",
                    "challenge_level": "hard",
                    "previous_questions": json.dumps(previous_questions),
                    "chunk_offset": str(first_response.json["next_chunk_offset"]),
                },
            )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(first_response.json["next_chunk_offset"], 1)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(second_response.json["next_chunk_offset"], 2)
        self.assertEqual(calls[0][1], ["Earlier question"])
        self.assertEqual(calls[0][2], "hard")
        self.assertEqual(calls[1][1], ["Earlier question", "Generated question 1"])
        self.assertEqual(
            [question["source_material"] for question in first_response.json["reply"]],
            [call[0] for call in calls[:3]],
        )
        self.assertTrue(
            all(question["type"] == "multiple_choice" for question in first_response.json["reply"])
        )
        self.assertEqual(
            [question["source_material"] for question in second_response.json["reply"]],
            [call[0] for call in calls[3:]],
        )
        self.assertEqual([call[0] for call in calls[3:]], ["chunk 1", "chunk 3", "chunk 0"])
        self.assertEqual(calls[3][1], previous_questions)
        self.assertEqual(calls[3][2], "hard")

    def test_skips_chunks_marked_as_insufficient_content(self):
        chunks = ["Chapter title", "Substantive study material"]
        question = {
            "id": 1,
            "question": "Which statement is supported?",
            "options": {
                "A": "Supported statement",
                "B": "Unsupported statement",
                "C": "Contradictory statement",
                "D": "Unrelated statement",
            },
            "correct_answer": "A",
        }
        calls = []

        async def generate_question(chunk, question_type, challenge_level, previous_questions):
            calls.append(chunk)
            if chunk == "Chapter title":
                return None, (ai_service.INSUFFICIENT_CONTENT_ERROR, 502)
            return [question], None

        with (
            patch.object(actions, "clean_study_text", return_value="cleaned study text"),
            patch.object(actions, "chunk_text", return_value=chunks),
            patch.object(actions, "generate_question_response", side_effect=generate_question),
        ):
            response = self.client.post(
                "/api/generate_questions",
                data={"question_type": "multiple_choice", "file_text": "study text"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(calls, chunks)
        self.assertEqual(response.json["chunks_processed"], 2)
        self.assertEqual(len(response.json["reply"]), 1)
        self.assertEqual(
            response.json["reply"][0]["source_material"], "Substantive study material"
        )

    def test_true_false_questions_are_rendered_as_a_typed_question_batch(self):
        question = {
            "id": 1,
            "question": "Water freezes at 0 degrees Celsius.",
            "correct_answer": True,
        }

        async def generate_question(chunk, question_type, challenge_level, previous_questions):
            return [question.copy()], None

        with (
            patch.object(actions, "clean_study_text", return_value="cleaned study text"),
            patch.object(actions, "chunk_text", return_value=["study chunk"]),
            patch.object(actions, "generate_question_response", side_effect=generate_question),
        ):
            response = self.client.post(
                "/api/generate_questions",
                data={"question_type": "true_false", "file_text": "study text"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["reply"][0]["type"], "true_false")
        self.assertIs(response.json["reply"][0]["correct_answer"], True)
        self.assertIn("True / False", response.json["html"])
        self.assertIn("Is this statement true or false?", response.json["html"])

    def test_short_essay_questions_are_rendered_with_answer_form(self):
        question = {
            "id": 1,
            "question": "Explain why seasons change.",
            "expected_answer": "Earth's axial tilt changes the angle of sunlight through the year.",
            "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle during orbit."],
        }

        async def generate_question(chunk, question_type, challenge_level, previous_questions):
            return [question.copy()], None

        with (
            patch.object(actions, "clean_study_text", return_value="cleaned study text"),
            patch.object(actions, "chunk_text", return_value=["study chunk"]),
            patch.object(actions, "generate_question_response", side_effect=generate_question),
        ):
            response = self.client.post(
                "/api/generate_questions",
                data={"question_type": "short_essay", "file_text": "study text"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["reply"][0]["type"], "short_essay")
        self.assertIn("name=\"essay_answer\"", response.json["html"])
        self.assertIn("Explain why seasons change.", response.json["html"])

    def test_mixed_questions_keep_their_types_and_render_the_matching_partials(self):
        questions = [
            {
                "id": 1,
                "type": "multiple_choice",
                "question": "Which option is supported?",
                "options": {
                    "A": "Supported",
                    "B": "Unsupported",
                    "C": "Contradictory",
                    "D": "Unrelated",
                },
                "correct_answer": "A",
            },
            {
                "id": 2,
                "type": "true_false",
                "question": "Water freezes at 0 degrees Celsius.",
                "correct_answer": True,
            },
            {
                "id": 3,
                "type": "short_essay",
                "question": "Explain why seasons change.",
                "expected_answer": "Earth's axial tilt changes sunlight.",
                "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle."],
            },
        ]

        async def generate_question(chunk, question_type, challenge_level, previous_questions):
            self.assertEqual(chunk, "study chunk")
            self.assertEqual(question_type, "mixed")
            self.assertEqual(challenge_level, "medium")
            self.assertEqual(previous_questions, [])
            return [question.copy() for question in questions], None

        with (
            patch.object(actions, "clean_study_text", return_value="cleaned study text"),
            patch.object(actions, "chunk_text", return_value=["study chunk"]),
            patch.object(actions, "generate_question_response", side_effect=generate_question),
        ):
            response = self.client.post(
                "/api/generate_questions",
                data={"question_type": "mixed", "file_text": "study text"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [question["type"] for question in response.json["reply"]],
            ["multiple_choice", "true_false", "short_essay"],
        )
        self.assertIn("Choose one answer.", response.json["html"])
        self.assertIn("Is this statement true or false?", response.json["html"])
        self.assertIn("name=\"essay_answer\"", response.json["html"])

    def test_essay_evaluation_route_returns_structured_feedback(self):
        question = {
            "id": 1,
            "type": "short_essay",
            "question": "Explain why seasons change.",
            "expected_answer": "Earth's axial tilt changes the angle of sunlight.",
            "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle."],
        }
        evaluation = {
            "assessment": "partially_correct",
            "feedback": "You mentioned the tilt but not its effect on sunlight.",
            "covered_points": ["Earth's axis is tilted."],
            "missing_points": ["The tilt changes the angle of sunlight."],
        }

        async def evaluate(question, student_answer, source_material):
            self.assertEqual(student_answer, "Earth is tilted.")
            self.assertEqual(source_material, "study material")
            return evaluation, None

        with patch.object(actions, "evaluate_short_essay_answer", side_effect=evaluate):
            response = self.client.post(
                "/api/evaluate_essay",
                data={
                    "question": json.dumps(question),
                    "student_answer": "Earth is tilted.",
                    "source_material": "study material",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["assessment"], "partially_correct")
        self.assertEqual(response.json["missing_points"], evaluation["missing_points"])

    def test_essay_evaluation_route_preserves_rate_limit_status(self):
        question = {
            "id": 1,
            "type": "short_essay",
            "question": "Explain why seasons change.",
            "expected_answer": "Earth's axial tilt changes sunlight angle.",
            "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle."],
        }

        async def evaluate(question, student_answer, source_material):
            return None, ("AI rate limit reached.", 429)

        with patch.object(actions, "evaluate_short_essay_answer", side_effect=evaluate):
            response = self.client.post(
                "/api/evaluate_essay",
                data={
                    "question": json.dumps(question),
                    "student_answer": "Earth is tilted.",
                    "source_material": "study material",
                },
            )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json["error"], "AI rate limit reached.")


class GenerateQuestionsPromptTests(unittest.TestCase):
    def test_chat_study_context_is_limited_to_first_10000_characters(self):
        source_text = "A" * ai_service.MAX_CHAT_STUDY_CONTEXT_CHARS + "TRAILING CONTENT"
        captured_request = {}

        async def run_inference(system_prompt, messages, max_tokens=ai_service.MAX_RETURN_TOKENS):
            captured_request["messages"] = messages
            return "Here is a hint.", None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            reply, error = asyncio.run(
                ai_service.generate_chat_reply(
                    "Give me a hint.",
                    file_text=source_text,
                )
            )

        self.assertIsNone(error)
        self.assertEqual(reply, "Here is a hint.")
        expected_context = (
            "Reference study material (use as material):\n"
            + source_text[:ai_service.MAX_CHAT_STUDY_CONTEXT_CHARS]
        )
        self.assertEqual(captured_request["messages"][0]["content"], expected_context)
        self.assertNotIn("TRAILING CONTENT", captured_request["messages"][0]["content"])

    def test_hard_challenge_guidance_is_included_in_ai_request(self):
        captured_messages = []
        response = json.dumps(
            [
                {
                    "id": 1,
                    "question": "Which conclusion follows?",
                    "options": {
                        "A": "Supported conclusion",
                        "B": "Unsupported conclusion",
                        "C": "Contradictory conclusion",
                        "D": "Unrelated conclusion",
                    },
                    "correct_answer": "A",
                }
            ]
        )

        async def run_inference(system_prompt, messages, max_tokens):
            captured_messages.extend(messages)
            return response, None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            result, error = asyncio.run(
                ai_service.generate_questions(
                    "A study excerpt containing related concepts.",
                    "multiple_choice",
                    challenge_level="hard",
                )
            )

        self.assertIsNone(error)
        self.assertEqual(len(result), 1)
        request = captured_messages[-1]["content"]
        self.assertIn("Challenge level: hard.", request)
        self.assertIn("Connect multiple supported ideas", request)
        self.assertIn("rather than inventing complexity", request)

    def test_true_false_generation_uses_boolean_answer_schema(self):
        captured_prompt = []
        captured_messages = []
        response = json.dumps(
            [
                {
                    "id": 1,
                    "type": "true_false",
                    "question": "Water freezes at 0 degrees Celsius.",
                    "correct_answer": True,
                }
            ]
        )

        async def run_inference(system_prompt, messages, max_tokens):
            captured_prompt.append(system_prompt)
            captured_messages.extend(messages)
            return response, None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            result, error = asyncio.run(
                ai_service.generate_questions(
                    "Water freezes at 0 degrees Celsius.",
                    "true_false",
                )
            )

        self.assertIsNone(error)
        self.assertEqual(result[0]["type"], "true_false")
        self.assertIs(result[0]["correct_answer"], True)
        self.assertIn("JSON boolean", captured_prompt[0])
        self.assertIn("Mark it false only when the source explicitly contradicts", captured_prompt[0])
        self.assertIn("reasonably balanced mix", captured_prompt[0])
        self.assertIn("technical terms", captured_prompt[0])
        self.assertIn(
            "Test comparison or explanation of related facts",
            captured_messages[-1]["content"],
        )

    def test_true_false_validator_rejects_string_answers(self):
        result, error = ai_service.validate_true_false(
            json.dumps(
                [
                    {
                        "id": 1,
                        "question": "The statement is true.",
                        "correct_answer": "true",
                    }
                ]
            )
        )

        self.assertIsNone(result)
        self.assertIn("invalid true/false question", error)

    def test_true_false_validator_accepts_false_boolean_answer(self):
        result, error = ai_service.validate_true_false(
            json.dumps(
                [
                    {
                        "id": 1,
                        "type": "true_false",
                        "question": "The statement is false.",
                        "correct_answer": False,
                    }
                ]
            )
        )

        self.assertIsNone(error)
        self.assertIs(result[0]["correct_answer"], False)

    def test_true_false_chat_context_explains_incorrect_answers_without_retry(self):
        captured_request = {}

        async def run_inference(system_prompt, messages, max_tokens=ai_service.MAX_RETURN_TOKENS):
            captured_request["system_prompt"] = system_prompt
            captured_request["messages"] = messages
            return "The statement reverses the order in the study material.", None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            reply, error = asyncio.run(
                ai_service.generate_chat_reply(
                    "I answered False, why is it wrong?",
                    file_text="Voyager 1 crossed the termination shock before Voyager 2.",
                    current_question={
                        "type": "true_false",
                        "question": "Voyager 2 crossed the termination shock before Voyager 1.",
                        "correct_answer": False,
                    },
                )
            )

        system_prompt = " ".join(captured_request["system_prompt"].split())
        self.assertIsNone(error)
        self.assertIn("Do not ask them to try again", system_prompt)
        self.assertIn("Do not ask them to try again", captured_request["messages"][1]["content"])
        self.assertEqual(reply, "The statement reverses the order in the study material.")

    def test_session_summary_chat_uses_bounded_material_and_question_outcomes(self):
        captured_request = {}
        source_text = (
            "A" * ai_service.MAX_CHAT_STUDY_CONTEXT_CHARS + "TRAILING CONTENT MUST NOT BE INCLUDED"
        )

        async def run_inference(system_prompt, messages, max_tokens=ai_service.MAX_RETURN_TOKENS):
            captured_request["system_prompt"] = system_prompt
            captured_request["messages"] = messages
            return "Review the questions you missed.", None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            reply, error = asyncio.run(
                ai_service.generate_chat_reply(
                    "What should I review?",
                    message_history=[{"role": "user", "content": "This was a hard set."}],
                    file_text=source_text,
                    assistant_action="session_summary",
                    current_question={"answer": "must not be included"},
                    session_summary=[
                        {
                            "question": "Which process transfers heat?",
                            "is_correct": False,
                            "answer": "Conduction",
                        },
                        {
                            "question": "What is water's boiling point?",
                            "is_correct": True,
                        },
                    ],
                )
            )

        self.assertIsNone(error)
        self.assertEqual(reply, "Review the questions you missed.")
        self.assertEqual(captured_request["system_prompt"], ai_service.SESSION_SUMMARY_PROMPT)
        messages = captured_request["messages"]
        self.assertEqual(len(messages), 4)
        expected_material = (
            "Reference study material (use as context):\n"
            + source_text[:ai_service.MAX_CHAT_STUDY_CONTEXT_CHARS]
        )
        self.assertEqual(messages[0]["content"], expected_material)
        self.assertNotIn("TRAILING CONTENT MUST NOT BE INCLUDED", str(messages))
        self.assertNotIn("must not be included", str(messages))
        self.assertEqual(
            messages[1]["content"],
            "Practice session results:\n"
            "Incorrect: Which process transfers heat?\n"
            "Correct: What is water's boiling point?",
        )
        self.assertNotIn("Conduction", str(messages))
        self.assertEqual(messages[2]["content"], "This was a hard set.")
        self.assertEqual(messages[3]["content"], "What should I review?")

    def test_session_summary_action_requires_question_results(self):
        reply, error = asyncio.run(
            ai_service.generate_chat_reply(
                "What should I review?",
                assistant_action="session_summary",
            )
        )

        self.assertIsNone(reply)
        self.assertEqual(error[1], 400)


class ChatRouteSessionSummaryTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_short_essay_generation_provides_a_rubric(self):
        captured_prompt = []
        response = json.dumps(
            [
                {
                    "id": 1,
                    "type": "short_essay",
                    "question": "Explain why seasons change.",
                    "expected_answer": "Earth's axial tilt changes the angle of sunlight.",
                    "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle."],
                }
            ]
        )

        async def run_inference(system_prompt, messages, max_tokens):
            captured_prompt.append(system_prompt)
            return response, None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            questions, error = asyncio.run(
                ai_service.generate_questions(
                    "Earth's axial tilt changes the angle of sunlight through the year.",
                    "short_essay",
                )
            )

        self.assertIsNone(error)
        self.assertEqual(questions[0]["type"], "short_essay")
        self.assertEqual(len(questions[0]["key_points"]), 2)
        self.assertIn("make the expected depth clear", captured_prompt[0])

    def test_mixed_generation_uses_discriminated_schemas_and_validates_each_format(self):
        response = json.dumps(
            [
                {
                    "id": 1,
                    "type": "multiple_choice",
                    "question": "Which option is supported?",
                    "options": {
                        "A": "Supported",
                        "B": "Unsupported",
                        "C": "Contradictory",
                        "D": "Unrelated",
                    },
                    "correct_answer": "A",
                },
                {
                    "id": 2,
                    "type": "true_false",
                    "question": "Water freezes at 0 degrees Celsius.",
                    "correct_answer": False,
                },
                {
                    "id": 3,
                    "type": "short_essay",
                    "question": "Explain why seasons change.",
                    "expected_answer": "Earth's axial tilt changes sunlight.",
                    "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle."],
                },
            ]
        )
        captured_prompt = []
        captured_messages = []

        async def run_inference(system_prompt, messages, max_tokens):
            captured_prompt.append(system_prompt)
            captured_messages.extend(messages)
            return response, None

        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            questions, error = asyncio.run(
                ai_service.generate_questions(
                    "Earth's axial tilt and the angle of sunlight change through the year.",
                    "mixed",
                    challenge_level="hard",
                )
            )

        self.assertIsNone(error)
        self.assertEqual(
            [question["type"] for question in questions],
            ["multiple_choice", "true_false", "short_essay"],
        )
        self.assertIn("Do not force a format", captured_prompt[0])
        self.assertIn("type", captured_prompt[0])
        self.assertIn("make the expected depth clear", captured_prompt[0])
        self.assertIn("format best suited to each question.", captured_messages[-1]["content"])
        self.assertIn("Connect supported ideas", captured_messages[-1]["content"])

    def test_mixed_validator_rejects_unsupported_and_malformed_types(self):
        unsupported, unsupported_error = ai_service.validate_mixed_questions(
            json.dumps([{"id": 1, "type": "mixed", "question": "A question."}])
        )
        malformed, malformed_error = ai_service.validate_mixed_questions(
            json.dumps(
                [
                    {
                        "id": 1,
                        "type": "true_false",
                        "question": "The statement is true.",
                        "correct_answer": "true",
                    }
                ]
            )
        )

        self.assertIsNone(unsupported)
        self.assertIn("unsupported type", unsupported_error)
        self.assertIsNone(malformed)
        self.assertIn("invalid true/false question", malformed_error)

    def test_short_essay_evaluation_returns_validated_rubric_feedback(self):
        response = json.dumps(
            {
                "assessment": "partially_correct",
                "feedback": "You identified axial tilt but omitted its effect on sunlight.",
                "covered_points": ["Earth's axis is tilted."],
                "missing_points": ["The tilt changes the angle of sunlight."],
            }
        )
        captured_prompt = []

        async def run_inference(system_prompt, messages, max_tokens):
            captured_prompt.append(system_prompt)
            return response, None

        question = {
            "id": 1,
            "type": "short_essay",
            "question": "Explain why seasons change.",
            "expected_answer": "Earth's axial tilt changes the angle of sunlight.",
            "key_points": ["Earth's axis is tilted.", "The tilt changes sunlight angle."],
        }
        with patch.object(ai_service, "_run_inference", side_effect=run_inference):
            result, error = asyncio.run(
                ai_service.evaluate_short_essay_answer(
                    question,
                    "Earth is tilted.",
                    "Earth's axial tilt changes the angle of sunlight through the year.",
                )
            )

        self.assertIsNone(error)
        self.assertEqual(result["assessment"], "partially_correct")
        self.assertEqual(len(result["covered_points"]), 1)
        self.assertIn("Accept accurate paraphrases", captured_prompt[0])

    def test_short_essay_evaluation_rejects_unknown_assessments(self):
        result, error = ai_service.validate_short_essay_evaluation(
            json.dumps(
                {
                    "assessment": "maybe",
                    "feedback": "Some feedback.",
                    "covered_points": [],
                    "missing_points": [],
                }
            )
        )

        self.assertIsNone(result)
        self.assertIn("invalid short-essay evaluation", error)
