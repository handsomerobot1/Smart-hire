from django.contrib.auth.models import AbstractUser
import json

from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from .screening import parse_skills


class User(AbstractUser):
    class Role(models.TextChoices):
        USER = "user", "Job Seeker"
        HR = "hr", "HR"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER)
    company_name = models.CharField(max_length=150, blank=True)

    @property
    def is_hr(self):
        return self.role == self.Role.HR


class Job(models.Model):
    class JobType(models.TextChoices):
        FULL_TIME = "full_time", "Full Time"
        PART_TIME = "part_time", "Part Time"
        INTERNSHIP = "internship", "Internship"
        CONTRACT = "contract", "Contract"
        REMOTE = "remote", "Remote"

    posted_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="jobs")
    title = models.CharField(max_length=150)
    company = models.CharField(max_length=150)
    location = models.CharField(max_length=100)
    job_type = models.CharField(max_length=20, choices=JobType.choices, default=JobType.FULL_TIME)
    salary = models.CharField(max_length=100, blank=True)
    description = models.TextField()
    requirements = models.TextField(blank=True)
    skills = models.CharField(
        "Required skills", max_length=500, blank=True,
        help_text="Separate with commas, e.g. Python, Django, SQL. Used for AI screening.",
    )
    min_experience = models.PositiveSmallIntegerField("Minimum experience (years)", default=0)
    last_date = models.DateField("Last date to apply", null=True, blank=True)
    is_active = models.BooleanField("Accepting applications", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} at {self.company}"

    @property
    def skill_list(self):
        return parse_skills(self.skills)

    @property
    def is_open(self):
        not_expired = self.last_date is None or self.last_date >= timezone.localdate()
        return self.is_active and not_expired


class Application(models.Model):
    class Status(models.TextChoices):
        APPLIED = "applied", "Applied"
        SCREENING = "screening", "Screening"
        SHORTLISTED = "shortlisted", "Shortlisted"
        INTERVIEW = "interview", "Interview"
        OFFER = "offer", "Offer"
        HIRED = "hired", "Hired"
        REJECTED = "rejected", "Rejected"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name="applications")
    resume = models.FileField(
        upload_to="resumes/",
        validators=[FileExtensionValidator(["pdf", "docx"])],
    )
    cover_letter = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPLIED)
    applied_at = models.DateTimeField(auto_now_add=True)

    # Screening result (visible to HR only)
    ai_score = models.PositiveSmallIntegerField(null=True, blank=True)
    ai_summary = models.TextField(blank=True)
    matched_skills = models.TextField(blank=True)
    missing_skills = models.TextField(blank=True)
    screened_by = models.CharField(max_length=100, blank=True)
    screened_at = models.DateTimeField(null=True, blank=True)
    # NLP resume analysis (JSON text, HR only). See portal/nlp/analyzer.py.
    resume_analysis = models.TextField(blank=True, editable=False)

    hr_notes = models.TextField("Private HR notes", blank=True)
    interview_at = models.DateTimeField("Interview date and time", null=True, blank=True)
    interview_details = models.CharField(
        "Meeting link or venue", max_length=255, blank=True,
    )

    class Meta:
        ordering = ["-applied_at"]
        constraints = [
            models.UniqueConstraint(fields=["job", "applicant"], name="one_application_per_job"),
        ]

    def __str__(self):
        return f"{self.applicant.username} -> {self.job.title}"

    @property
    def matched_list(self):
        return parse_skills(self.matched_skills)

    @property
    def missing_list(self):
        return parse_skills(self.missing_skills)

    @property
    def analysis(self):
        """The stored resume analysis as a dict, or None."""
        try:
            data = json.loads(self.resume_analysis) if self.resume_analysis else None
        except ValueError:
            return None
        return data if isinstance(data, dict) and data.get("ok") else None

    @property
    def can_withdraw(self):
        return self.status not in (self.Status.HIRED, self.Status.REJECTED)

    @property
    def progress(self):
        """Pipeline steps for the progress bar: (label, reached)."""
        steps = [value for value in self.Status if value != self.Status.REJECTED]
        current = steps.index(self.status) if self.status in steps else -1
        return [(step.label, index <= current) for index, step in enumerate(steps)]


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    headline = models.CharField(max_length=150, blank=True, help_text="e.g. Junior Python Developer")
    summary = models.TextField("About you", blank=True)
    skills = models.CharField(max_length=500, blank=True, help_text="Separate with commas.")
    experience_years = models.PositiveSmallIntegerField("Experience (years)", default=0)
    location = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    resume = models.FileField(
        upload_to="profiles/", blank=True,
        validators=[FileExtensionValidator(["pdf", "docx"])],
    )
    resume_text = models.TextField(blank=True, editable=False)
    is_discoverable = models.BooleanField(
        "Let HR find my profile", default=False,
        help_text="HR can see your name, email, headline and skills, and invite you to apply.",
    )

    def __str__(self):
        return f"Profile of {self.user.username}"

    @property
    def skill_list(self):
        return parse_skills(self.skills)


class StatusHistory(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="history")
    status = models.CharField(max_length=20, choices=Application.Status.choices)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "pk"]


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=400)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class SavedJob(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="saved_jobs")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="saves")
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-saved_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "job"], name="one_save_per_job"),
        ]
