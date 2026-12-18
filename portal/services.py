"""Business logic that connects the database models to the screening engine."""
import json
import logging

from django.conf import settings
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from . import screening
from .nlp import analyzer
from .models import Application, Job, Notification, Profile, StatusHistory, User

logger = logging.getLogger(__name__)

MIN_MATCH = 30  # recommendations below this score are hidden


def open_jobs():
    return Job.objects.filter(is_active=True).filter(
        Q(last_date__isnull=True) | Q(last_date__gte=timezone.localdate())
    )


def job_data(job):
    return {
        "title": job.title,
        "description": job.description,
        "requirements": job.requirements,
        "skills": job.skill_list,
        "min_experience": job.min_experience,
    }


def run_screening(application):
    try:
        with application.resume.open("rb") as handle:
            text = screening.extract_text(handle, application.resume.name)
    except OSError:
        text = ""
    profile = Profile.objects.filter(user=application.applicant).first()
    result = screening.screen(
        job_data(application.job),
        text,
        skills=profile.skill_list if profile else (),
        years=(profile.experience_years or None) if profile else None,
        api_key=settings.ANTHROPIC_API_KEY,
        model=settings.AI_MODEL,
    )
    application.ai_score = result["score"]
    application.ai_summary = result["summary"]
    application.matched_skills = ", ".join(result["matched"])
    application.missing_skills = ", ".join(result["missing"])
    application.screened_by = result["engine"][:100]
    application.screened_at = timezone.now()
    try:  # the NLP analysis is extra detail; it must never break an application
        application.resume_analysis = json.dumps(analyzer.analyze_resume(text, job_data(application.job)))
    except Exception as error:
        logger.warning("Resume analysis failed for application %s: %s", application.pk, error)
        application.resume_analysis = ""
    application.save(update_fields=[
        "ai_score", "ai_summary", "matched_skills", "missing_skills",
        "screened_by", "screened_at", "resume_analysis",
    ])


def _match(job, profile):
    """Free built-in match between a job and a profile. None if it is a poor match."""
    text = "\n".join([profile.headline, profile.summary, profile.resume_text])
    if not text.strip() and not profile.skill_list:
        return None
    result = screening.score_resume(
        job_data(job), text, profile.skill_list, profile.experience_years or None
    )
    if result["score"] < MIN_MATCH or (job.skill_list and not result["matched"]):
        return None
    return result


def recommend_jobs(user, limit=10):
    profile = Profile.objects.filter(user=user).first()
    if profile is None:
        return []
    found = []
    for job in open_jobs().exclude(applications__applicant=user):
        result = _match(job, profile)
        if result:
            found.append({"job": job, "match": result})
    found.sort(key=lambda item: item["match"]["score"], reverse=True)
    return found[:limit]


def recommend_candidates(job, limit=20):
    """Only people who opted in and have not applied yet."""
    profiles = (
        Profile.objects.filter(
            is_discoverable=True, user__is_active=True, user__role=User.Role.USER
        )
        .exclude(user__applications__job=job)
        .select_related("user")
    )
    found = []
    for profile in profiles:
        result = _match(job, profile)
        if result:
            found.append({"profile": profile, "match": result})
    found.sort(key=lambda item: item["match"]["score"], reverse=True)
    return found[:limit]


def notify(user, message, link=""):
    Notification.objects.create(user=user, message=message[:400], link=link)


def change_status(application, status, send_notice=True):
    """Move an application to a new stage, keep history and tell the applicant."""
    if status not in Application.Status.values or application.status == status:
        return False
    application.status = status
    application.save(update_fields=["status"])
    StatusHistory.objects.create(application=application, status=status)
    if send_notice:
        notify(
            application.applicant,
            f"{application.job.company}: your application for {application.job.title} "
            f"is now '{application.get_status_display()}'.",
            reverse("my_applications"),
        )
    return True
