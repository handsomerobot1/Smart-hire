"""Resume analysis with NLP. Plain Python (no Django), safe to call from views, services or scripts.

analyze_resume(text, job=None) returns a dict with: skills found, sections, contact checks,
education level, experience years, a predicted career field (if the model is available),
a resume completeness score with improvement tips, and an optional match against a job.

Fairness: nothing here reads or scores name, gender, age, photo, address, nationality or
similar. Scores describe how complete and job-relevant a document is, never how good a person is.
"""
import re

from .. import screening
from . import classifier
from .skills import ACTION_VERBS, ALL_SKILLS, FIELDS, SECTION_HEADINGS

MIN_CONFIDENCE = 0.35  # field predictions below this are hidden: the model is guessing

EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+")
PHONE = re.compile(r"\+?\d[\d ().\-]{8,}\d")
LINK = re.compile(r"(?:https?://)?(?:www\.)?(linkedin\.com|github\.com|gitlab\.com|behance\.net)/[\w\-./]+", re.I)
NUMBERS = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:%|k\b|m\b|x\b|users|hours|people|clients|projects|ms|seconds)|[$€£৳]\s?\d", re.I)

EDUCATION_LEVELS = [  # (rank, label, pattern), highest match wins
    (4, "Doctorate", r"\b(ph\.?d|doctorate|doctor of philosophy)\b"),
    (3, "Master's", r"\b(master'?s?|m\.?sc|m\.?tech|mba|m\.?eng|m\.?a\.)\b"),
    (2, "Bachelor's", r"\b(bachelor'?s?|b\.?sc|b\.?tech|b\.?eng|bba|b\.?com|b\.?a\.|undergraduate)\b"),
    (1, "Diploma", r"\b(diploma|hnd|associate degree|a-levels?|hsc|higher secondary)\b"),
]


def detect_sections(text):
    """Which standard sections (summary, experience, ...) have a heading line."""
    found = set()
    for line in text.splitlines():
        heading = re.sub(r"[^a-z ]", "", line.lower()).strip()
        if not heading or len(heading) > 40:
            continue
        for section, names in SECTION_HEADINGS.items():
            if heading in names:
                found.add(section)
    return found


def extract_skills(text):
    return [skill for skill in ALL_SKILLS if screening.contains_skill(text, skill)]


def education_level(text):
    lowered = text.lower()
    best = max(((rank, label) for rank, label, pattern in EDUCATION_LEVELS if re.search(pattern, lowered)),
               default=(0, ""))
    return best[1]


def strongest_fields(skills, top=3):
    """Fields ranked by how many of their skills the resume mentions (rule-based, no model)."""
    scored = [(field, len(set(skills) & set(items))) for field, items in FIELDS.items()]
    return [(field, n) for field, n in sorted(scored, key=lambda x: x[1], reverse=True)[:top] if n]


def completeness(text, skills, sections, contacts, action_count, number_count):
    """0-100 score for how complete the document is, with tips. Weights add up to 100."""
    words = len(text.split())
    tips, score = [], 0

    score += 8 * len({"experience", "education", "skills"} & sections)
    score += 3 * len({"summary", "projects", "certifications"} & sections)
    for missing in sorted({"experience", "education", "skills"} - sections):
        tips.append(f"Add a clear '{missing.title()}' heading so recruiters and software can find it.")
    if "summary" not in sections:
        tips.append("Add a 2-3 line professional summary at the top.")

    score += 5 * contacts["email"] + 5 * contacts["phone"] + 5 * contacts["links"]
    if not contacts["email"]:
        tips.append("Include an email address.")
    if not contacts["phone"]:
        tips.append("Include a phone number.")
    if not contacts["links"]:
        tips.append("Add a LinkedIn or GitHub/portfolio link if you have one.")

    if 250 <= words <= 1000:
        score += 15
    elif 120 <= words < 250 or 1000 < words <= 1500:
        score += 8
        tips.append("Aim for roughly one to two pages (about 300-800 words).")
    else:
        tips.append("The resume is very short or very long; aim for about 300-800 words.")

    score += min(len(skills), 10) * 2
    if len(skills) < 5:
        tips.append("List more of your concrete skills and tools; few recognised skills were found.")

    score += min(action_count, 6) * 2
    if action_count < 3:
        tips.append("Start bullet points with action verbs such as 'Built', 'Led' or 'Reduced'.")
    score += min(number_count, 5) * 2
    if number_count < 2:
        tips.append("Add numbers to show results (for example 'cut load time by 30%').")
    return min(score, 100), tips


def analyze_resume(text, job=None, model=None):
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "No text could be read from this resume. It may be a scanned image."}

    lowered = text.lower()
    sections = detect_sections(text)
    skills = extract_skills(text)
    contacts = {
        "email": bool(EMAIL.search(text)),
        "phone": any(sum(c.isdigit() for c in m.group()) >= 10 for m in PHONE.finditer(text)),
        "links": bool(LINK.search(text)),
    }
    action_count = sum(1 for verb in ACTION_VERBS if re.search(rf"\b{verb}\b", lowered))
    number_count = len(NUMBERS.findall(text))
    score, tips = completeness(text, skills, sections, contacts, action_count, number_count)

    result = {
        "ok": True,
        "word_count": len(text.split()),
        "skills": skills,
        "sections": sorted(sections),
        "contacts": contacts,
        "education": education_level(text),
        "experience_years": screening.find_experience_years(text),
        "predicted_fields": [pair for pair in classifier.predict_field(text, model=model)
                             if pair[1] >= MIN_CONFIDENCE],
        "rule_fields": strongest_fields(skills),
        "completeness": score,
        "tips": tips,
        "job_match": None,
    }
    if job:
        match = screening.score_resume(job, text)
        result["job_match"] = match
        if match["missing"]:
            result["tips"].append(
                "The job asks for skills not found in your resume: " + ", ".join(match["missing"])
                + ". Add them only if you really have them.")
    return result
