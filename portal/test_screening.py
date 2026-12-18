import io
import json
import unittest
import zipfile
from unittest import mock

from portal import screening

JOB = {"title": "Python Developer", "description": "Build Django web apps",
       "requirements": "Python and SQL", "skills": ["python", "django", "sql"], "min_experience": 2}
RESUME = "Python developer with 3 years of experience building Django web apps. SQL databases."


def docx(text):
    buffer = io.BytesIO()
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    buffer.seek(0)
    return buffer


class FakeResponse(io.BytesIO):
    def __init__(self, score=88, stop_reason="end_turn"):
        answer = {"score": score, "matched_skills": ["python"], "missing_skills": [], "summary": "Good."}
        super().__init__(json.dumps({
            "stop_reason": stop_reason,
            "content": [{"type": "text", "text": json.dumps(answer)}],
        }).encode())


class ScreeningTests(unittest.TestCase):
    def test_skill_parsing(self):
        self.assertEqual(screening.parse_skills("Python, Django;python\n REST  API,"),
                         ["python", "django", "rest api"])

    def test_whole_skill_matching(self):
        self.assertFalse(screening.contains_skill("javascript", "java"))
        self.assertFalse(screening.contains_skill("c++ and c#", "c"))
        self.assertFalse(screening.contains_skill("node.js", "javascript"))
        self.assertTrue(screening.contains_skill("I know C++.", "c++"))
        self.assertTrue(screening.contains_skill("built REST APIs", "rest api"))
        self.assertTrue(screening.contains_skill("Skills: JS, HTML", "javascript"))

    def test_experience(self):
        self.assertEqual(screening.find_experience_years("5+ years of software experience"), 5)
        self.assertEqual(screening.find_experience_years("Experience: 2 yrs"), 2)
        self.assertIsNone(screening.find_experience_years("Born 25 years ago"))

    def test_better_resume_scores_higher(self):
        strong = screening.score_resume(JOB, RESUME)
        weak = screening.score_resume(JOB, "Chef who cooks Italian food.")
        self.assertGreater(strong["score"], 80)
        self.assertLess(weak["score"], 10)
        self.assertEqual(weak["missing"], JOB["skills"])

    def test_job_without_skills_or_experience(self):
        job = dict(JOB, skills=[], min_experience=0)
        self.assertGreater(screening.score_resume(job, RESUME)["score"], 0)

    def test_docx_and_bad_files(self):
        self.assertEqual(screening.extract_text(docx("Hello Python"), "cv.docx"), "Hello Python")
        self.assertEqual(screening.extract_text(io.BytesIO(b"junk"), "cv.docx"), "")
        self.assertEqual(screening.extract_text(io.BytesIO(b"junk"), "cv.pdf"), "")

    def test_unreadable_resume_is_not_scored(self):
        self.assertIsNone(screening.screen(JOB, "")["score"])

    def test_contacts_are_removed(self):
        text = screening.redact_contacts("a.b@mail.com +1 (415) 555-0100, worked 2019 - 2023")
        self.assertEqual(text, "[email] [phone], worked 2019 - 2023")

    def test_ai_result_and_score_limit(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(score=140)) as call:
            result = screening.screen(JOB, RESUME, api_key="key", model="test-model")
        self.assertEqual(result["score"], 100)
        self.assertIn("test-model", result["engine"])
        self.assertEqual(call.call_args.args[0].get_header("X-api-key"), "key")

    def test_ai_failure_falls_back(self):
        for outcome in ({"side_effect": OSError("offline")},
                        {"return_value": FakeResponse(stop_reason="refusal")}):
            with mock.patch("urllib.request.urlopen", **outcome):
                result = screening.screen(JOB, RESUME, api_key="key", model="test-model")
            self.assertEqual(result["engine"], screening.BUILT_IN)
