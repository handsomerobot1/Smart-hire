"""Training data for the resume field classifier.

No real resumes ship with this project (they are personal data). `synthetic_resumes` builds
labelled practice resumes from templates so the pipeline works out of the box. For real use,
train on a real labelled dataset with `load_csv` (see README): synthetic accuracy numbers say
little about real-world accuracy.
"""
import csv
import random

from .skills import ACTION_VERBS, FIELDS

TITLES = {
    "Software Development": ["Software Engineer", "Backend Developer", "Python Developer", "Java Developer"],
    "Web Development": ["Frontend Developer", "Full Stack Web Developer", "Web Developer", "React Developer"],
    "Mobile Development": ["Android Developer", "Mobile App Developer", "Kotlin Developer", "Flutter Developer"],
    "Data Science": ["Data Scientist", "Machine Learning Engineer", "Data Analyst", "NLP Engineer"],
    "DevOps and Cloud": ["DevOps Engineer", "Cloud Engineer", "Site Reliability Engineer", "Platform Engineer"],
    "Quality Assurance": ["QA Engineer", "Test Automation Engineer", "Software Tester", "QA Analyst"],
    "Cybersecurity": ["Security Analyst", "Penetration Tester", "SOC Analyst", "Information Security Officer"],
    "UI/UX Design": ["UI/UX Designer", "Product Designer", "UX Researcher", "Visual Designer"],
    "Human Resources": ["HR Executive", "Talent Acquisition Specialist", "HR Manager", "Recruiter"],
    "Accounting and Finance": ["Accountant", "Financial Analyst", "Accounts Officer", "Auditor"],
    "Marketing and Sales": ["Digital Marketing Executive", "Sales Manager", "Marketing Specialist", "Brand Manager"],
    "Project Management": ["Project Manager", "Scrum Master", "Program Manager", "Product Owner"],
}

DEGREES = ["B.Sc. in Computer Science", "B.Sc. in Engineering", "BBA", "B.Com", "MBA", "M.Sc.",
           "Diploma in Engineering", "B.A. in English", "Bachelor of Science"]

COMMON_SKILLS = ["communication", "teamwork", "problem solving", "time management", "ms office",
                 "english", "leadership", "critical thinking", "presentation skills"]

SUMMARIES = [
    "{title} with {years} years of experience working with {a}, {b} and {c}.",
    "Results-driven {title} skilled in {a} and {b}. Strong background in {c}.",
    "{title} focused on delivering quality work using {a}, {b}, {c} and {d}.",
    "Motivated professional with {years}+ years as {title}. Hands-on with {a} and {b}.",
]

BULLETS = [
    "{verb} solutions using {a} and {b}, which {result}.",
    "{verb} a project with {a}; collaborated with the team using {b}.",
    "{verb} processes involving {a} and {b} and {result}.",
    "Worked with {a}, {b} and {c} to {verb2} day to day work.",
]

RESULTS = ["reduced turnaround time by 30%", "improved accuracy by 18%", "served over 5000 users",
           "saved 12 hours per week", "increased quarterly output by 25%", "cut errors by 40%"]
VERBS2 = ["deliver", "improve", "maintain", "support", "scale"]


def _resume(field, rng):
    own = FIELDS[field]
    # About one resume in four also lists skills from a neighbouring field (real resumes overlap).
    other_field = rng.choice([name for name in FIELDS if name != field])
    extra = rng.sample(FIELDS[other_field], rng.randint(2, 4)) if rng.random() < 0.25 else []
    pool = rng.sample(own, rng.randint(6, 12))
    title = rng.choice(TITLES[field])
    years = rng.randint(1, 10)

    def pick(n=4):
        chosen = rng.sample(pool, n)
        return dict(zip("abcd", chosen))

    lines = ["Professional Summary", rng.choice(SUMMARIES).format(title=title, years=years, **pick()), ""]
    lines.append("Work Experience")
    for _ in range(rng.randint(2, 3)):
        lines.append(f"{rng.choice(TITLES[field])}, {rng.randint(2012, 2024)} - {rng.randint(2018, 2026)}")
        for _ in range(rng.randint(2, 4)):
            lines.append("- " + rng.choice(BULLETS).format(
                verb=rng.choice(ACTION_VERBS).capitalize(), verb2=rng.choice(VERBS2),
                result=rng.choice(RESULTS), **pick()))
    lines += ["", "Education", rng.choice(DEGREES), "", "Skills"]
    lines.append(", ".join(pool + extra + rng.sample(COMMON_SKILLS, rng.randint(2, 4))))
    return "\n".join(lines)


def synthetic_resumes(per_field=150, seed=42):
    """Return (texts, labels) with `per_field` resumes for every field."""
    rng = random.Random(seed)
    texts, labels = [], []
    for field in FIELDS:
        for _ in range(per_field):
            texts.append(_resume(field, rng))
            labels.append(field)
    return texts, labels


def load_csv(path, text_column="Resume_str", label_column="Category"):
    """Load a labelled resume CSV (for example the public Kaggle 'Resume Dataset')."""
    texts, labels = [], []
    with open(path, newline="", encoding="utf-8", errors="replace") as handle:
        for row in csv.DictReader(handle):
            text, label = (row.get(text_column) or "").strip(), (row.get(label_column) or "").strip()
            if text and label:
                texts.append(text)
                labels.append(label)
    if not texts:
        raise ValueError(f"No rows found. Check the column names {text_column!r} and {label_column!r}.")
    return texts, labels
