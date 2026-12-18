"""Tests for the NLP resume analyser. No Django needed:  python -m unittest portal.test_nlp"""
import unittest

from portal.nlp import analyzer, classifier, dataset
from portal.nlp.skills import FIELDS

ANDROID = """Summary
Android developer building camera based apps in Kotlin with Jetpack Compose and OpenCV.
Experience
Android Developer, 2023 - 2026
- Built an optical mark recognition scanner using CameraX and OpenCV, cutting grading time by 90%.
- Developed offline storage with Room and SQLite and launched on the Play Store.
Education
B.Sc. in Computer Science
Skills
Kotlin, Android Studio, Jetpack Compose, Room, MVVM, Git
Contact: dev@example.com, +880 1712 345678, github.com/someone"""

HR = ("Experience\nHandled end to end recruitment, onboarding and payroll for 120 employees. "
      "Ran interviewing rounds and performance management reviews.\nSkills\nTalent acquisition, HRIS")

JOB = {"title": "Android Developer", "description": "Build apps", "requirements": "Kotlin",
       "skills": ["kotlin", "room", "firebase"], "min_experience": 2}


class AnalyzerTests(unittest.TestCase):
    def test_empty_text(self):
        result = analyzer.analyze_resume("   ")
        self.assertFalse(result["ok"])

    def test_sections_contacts_education(self):
        result = analyzer.analyze_resume(ANDROID)
        self.assertTrue({"summary", "experience", "education", "skills"} <= set(result["sections"]))
        self.assertTrue(all(result["contacts"].values()))
        self.assertEqual(result["education"], "Bachelor's")

    def test_skill_extraction_is_whole_word(self):
        skills = analyzer.extract_skills("Experienced in JavaScript and C++.")
        self.assertIn("javascript", skills)
        self.assertIn("c++", skills)
        self.assertNotIn("java", skills)

    def test_complete_resume_scores_higher_than_bare_text(self):
        full = analyzer.analyze_resume(ANDROID)["completeness"]
        bare = analyzer.analyze_resume("I do computer things.")["completeness"]
        self.assertGreater(full, bare)
        self.assertTrue(analyzer.analyze_resume("I do computer things.")["tips"])

    def test_job_match_reports_missing_skills(self):
        result = analyzer.analyze_resume(ANDROID, JOB)
        self.assertEqual(result["job_match"]["missing"], ["firebase"])
        self.assertTrue(any("firebase" in tip for tip in result["tips"]))

    def test_name_and_demographics_do_not_change_the_result(self):
        base = analyzer.analyze_resume(ANDROID)
        other = analyzer.analyze_resume("Maria Gonzalez, female, age 52, married\n" + ANDROID)
        self.assertEqual(base["skills"], other["skills"])
        self.assertEqual(base["education"], other["education"])


class ClassifierTests(unittest.TestCase):
    """Uses hand-written resumes that do not come from the training templates."""

    @classmethod
    def setUpClass(cls):
        try:
            import sklearn  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("scikit-learn is not installed")
        texts, labels = dataset.synthetic_resumes(per_field=60, seed=7)
        cls.model, cls.metrics = classifier.train(texts, labels)

    def test_synthetic_split_is_learned(self):
        self.assertGreater(self.metrics["accuracy"], 0.9)

    def test_predicts_handwritten_resumes(self):
        cases = {"Mobile Development": ANDROID, "Human Resources": HR}
        for expected, text in cases.items():
            best = classifier.predict_field(text, top=1, model=self.model)[0][0]
            self.assertEqual(best, expected)

    def test_no_model_or_no_text_returns_empty(self):
        self.assertEqual(classifier.predict_field("", model=self.model), [])

    def test_all_fields_have_titles_and_skills(self):
        self.assertEqual(set(FIELDS), set(dataset.TITLES))


if __name__ == "__main__":
    unittest.main()
