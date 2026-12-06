import asyncio
import json
import unittest
from unittest.mock import patch

from app import create_app
from app.routes import actions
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


class GenerateQuestionsPromptTests(unittest.TestCase):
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
