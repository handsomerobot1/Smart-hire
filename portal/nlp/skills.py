"""Skill vocabulary grouped by career field. Used for skill extraction and for generating
training data. Add your own skills here; matching is whole-word (see screening.contains_skill)."""

FIELDS = {
    "Software Development": [
        "python", "java", "c++", "c#", "go", "rust", "git", "rest api", "microservices", "oop",
        "data structures", "algorithms", "unit testing", "design patterns", "linux", "sql",
        "django", "flask", "spring boot", "agile",
    ],
    "Web Development": [
        "html", "css", "javascript", "typescript", "react", "angular", "vue", "node.js", "express",
        "tailwind", "bootstrap", "webpack", "responsive design", "php", "laravel", "wordpress",
        "graphql", "rest api", "mongodb", "git",
    ],
    "Mobile Development": [
        "android", "kotlin", "java", "jetpack compose", "android studio", "firebase", "room",
        "retrofit", "mvvm", "coroutines", "ios", "swift", "flutter", "dart", "react native",
        "play store", "gradle", "sqlite", "opencv", "camerax",
    ],
    "Data Science": [
        "python", "machine learning", "deep learning", "nlp", "pandas", "numpy", "scikit-learn",
        "tensorflow", "pytorch", "statistics", "data visualization", "matplotlib", "jupyter",
        "feature engineering", "regression", "classification", "sql", "tableau", "power bi",
        "data analysis",
    ],
    "DevOps and Cloud": [
        "docker", "kubernetes", "aws", "azure", "gcp", "terraform", "ansible", "jenkins",
        "ci/cd", "linux", "bash", "monitoring", "prometheus", "grafana", "nginx", "git",
        "infrastructure as code", "helm", "github actions", "networking",
    ],
    "Quality Assurance": [
        "manual testing", "test cases", "selenium", "cypress", "postman", "jira", "test plan",
        "regression testing", "automation testing", "bug tracking", "junit", "testng",
        "api testing", "performance testing", "jmeter", "sql", "agile", "bdd", "appium",
        "test management",
    ],
    "Cybersecurity": [
        "network security", "penetration testing", "vulnerability assessment", "siem", "firewall",
        "incident response", "owasp", "encryption", "iso 27001", "risk assessment", "wireshark",
        "nmap", "burp suite", "malware analysis", "soc", "threat modeling", "linux", "iam",
        "compliance", "forensics",
    ],
    "UI/UX Design": [
        "figma", "adobe xd", "sketch", "wireframing", "prototyping", "user research",
        "usability testing", "design system", "typography", "photoshop", "illustrator",
        "interaction design", "information architecture", "user flows", "accessibility",
        "personas", "journey mapping", "visual design", "html", "css",
    ],
    "Human Resources": [
        "recruitment", "talent acquisition", "onboarding", "payroll", "employee relations",
        "performance management", "hris", "labor law", "training and development", "interviewing",
        "compensation and benefits", "sourcing", "succession planning", "employer branding",
        "workforce planning", "employee engagement", "hr policies", "applicant tracking system",
        "exit interviews", "conflict resolution",
    ],
    "Accounting and Finance": [
        "accounting", "bookkeeping", "financial reporting", "budgeting", "forecasting", "tally",
        "quickbooks", "accounts payable", "accounts receivable", "auditing", "taxation", "ifrs",
        "reconciliation", "financial analysis", "excel", "variance analysis", "cost accounting",
        "payroll", "sap", "vat",
    ],
    "Marketing and Sales": [
        "seo", "sem", "google analytics", "content marketing", "social media marketing",
        "email marketing", "crm", "lead generation", "copywriting", "brand management",
        "market research", "google ads", "facebook ads", "b2b sales", "negotiation",
        "customer retention", "campaign management", "salesforce", "hubspot", "sales funnel",
    ],
    "Project Management": [
        "project planning", "scrum", "agile", "kanban", "risk management", "stakeholder management",
        "pmp", "jira", "gantt chart", "budget management", "resource planning", "ms project",
        "sprint planning", "roadmap", "waterfall", "change management", "reporting", "confluence",
        "product backlog", "team leadership",
    ],
}

# Every distinct skill we can recognise in a resume.
ALL_SKILLS = sorted({skill for skills in FIELDS.values() for skill in skills})

# Resume section headings -> canonical section name.
SECTION_HEADINGS = {
    "summary": ["summary", "professional summary", "profile", "objective", "career objective", "about me"],
    "experience": ["experience", "work experience", "professional experience", "employment history",
                   "work history", "internship", "internships"],
    "education": ["education", "academic background", "academic qualifications", "qualifications"],
    "skills": ["skills", "technical skills", "key skills", "core competencies", "technologies"],
    "projects": ["projects", "personal projects", "academic projects", "key projects"],
    "certifications": ["certifications", "certificates", "courses", "training", "licenses"],
}

ACTION_VERBS = (
    "built developed designed implemented led managed created improved reduced increased delivered "
    "launched optimized automated analyzed deployed maintained migrated trained mentored coordinated "
    "negotiated established streamlined integrated architected resolved achieved"
).split()
