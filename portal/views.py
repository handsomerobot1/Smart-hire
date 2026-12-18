import csv
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, F, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .nlp import analyzer
from .decorators import hr_required, user_required
from .forms import (
    ApplicationForm, HRLoginForm, HRRegisterForm, InterviewForm, JobForm, NotesForm,
    ProfileForm, ResumeAnalyserForm, StatusForm, UserLoginForm, UserRegisterForm,
)
from .models import Application, Job, Notification, Profile, SavedJob, StatusHistory
from .screening import extract_text


# ---------- Accounts ----------

def _register(request, form_class, title, success_url_name, extra=None):
    if request.user.is_authenticated:
        return redirect("job_list")
    form = form_class(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        messages.success(request, "Account created.")
        return redirect(success_url_name)
    context = {"form": form, "title": title, "button": "Register"}
    context.update(extra or {})
    return render(request, "portal/form.html", context)


def register(request):
    return _register(request, UserRegisterForm, "User Registration", "job_list",
                     {"login_url_name": "login"})


def hr_register(request):
    return _register(request, HRRegisterForm, "HR Registration", "hr_dashboard",
                     {"login_url_name": "hr_login", "show_smarthire": True,
                      "note": "Create an HR account to post jobs and screen resumes."})


class UserLoginView(LoginView):
    template_name = "portal/form.html"
    authentication_form = UserLoginForm
    extra_context = {"title": "User Login", "button": "Login", "register_url_name": "register"}

    def get_default_redirect_url(self):
        return reverse("job_list")


class HRLoginView(LoginView):
    template_name = "portal/form.html"
    authentication_form = HRLoginForm
    extra_context = {"title": "HR Login", "button": "Login", "register_url_name": "hr_register",
                     "show_smarthire": True}

    def get_default_redirect_url(self):
        return reverse("hr_dashboard")


# ---------- Public job pages ----------

def job_list(request):
    jobs = services.open_jobs()
    query = request.GET.get("q", "").strip()
    location = request.GET.get("location", "").strip()
    job_type = request.GET.get("type", "")
    if query:
        jobs = jobs.filter(
            Q(title__icontains=query)
            | Q(company__icontains=query)
            | Q(skills__icontains=query)
            | Q(description__icontains=query)
        )
    if location:
        jobs = jobs.filter(location__icontains=location)
    if job_type in Job.JobType.values:
        jobs = jobs.filter(job_type=job_type)

    filters = request.GET.copy()
    filters.pop("page", None)
    recommended = []
    if request.user.is_authenticated and not request.user.is_hr and not filters:
        recommended = services.recommend_jobs(request.user, limit=3)
    return render(request, "portal/job_list.html", {
        "page": Paginator(jobs, 8).get_page(request.GET.get("page")),
        "query": query,
        "location": location,
        "job_type": job_type,
        "job_types": Job.JobType.choices,
        "filters": filters.urlencode(),
        "recommended": recommended,
    })


def job_detail(request, pk):
    job = get_object_or_404(Job, pk=pk)
    application = None
    saved = False
    if request.user.is_authenticated:
        application = job.applications.filter(applicant=request.user).first()
        saved = job.saves.filter(user=request.user).exists()
    # Closed jobs are visible only to their HR and to people who already applied.
    if not job.is_open and job.posted_by != request.user and application is None:
        raise Http404("This job is closed.")
    return render(request, "portal/job_detail.html",
                  {"job": job, "application": application, "saved": saved})


# ---------- Job seeker ----------

@user_required
def apply_job(request, pk):
    job = get_object_or_404(Job, pk=pk)
    if job.applications.filter(applicant=request.user).exists():
        messages.info(request, "You have already applied for this job.")
        return redirect("my_applications")
    if not job.is_open:
        raise Http404("This job is closed.")

    form = ApplicationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        application = form.save(commit=False)
        application.job = job
        application.applicant = request.user
        application.save()
        StatusHistory.objects.create(application=application, status=application.status)
        services.run_screening(application)
        services.notify(
            job.posted_by,
            f"New application from {request.user.username} for {job.title}.",
            reverse("application_detail", args=[application.pk]),
        )
        messages.success(request, "Application submitted.")
        return redirect("my_applications")

    note = "Your resume is screened automatically to help HR review it. A person makes the decision."
    if settings.ANTHROPIC_API_KEY:
        note += (" The resume text is sent to Anthropic's AI service for this; "
                 "email addresses and phone numbers are removed first where detected.")
    return render(request, "portal/form.html", {
        "form": form, "title": f"Apply: {job.title}", "button": "Submit Application", "note": note,
    })


@user_required
def my_applications(request):
    applications = request.user.applications.select_related("job").prefetch_related("history")
    return render(request, "portal/my_applications.html", {"applications": applications})


@user_required
@require_POST
def withdraw(request, pk):
    application = get_object_or_404(Application, pk=pk, applicant=request.user)
    if not application.can_withdraw:
        messages.error(request, "This application can no longer be withdrawn.")
        return redirect("my_applications")
    job = application.job
    application.resume.delete(save=False)
    application.delete()
    services.notify(job.posted_by, f"{request.user.username} withdrew from {job.title}.",
                    reverse("applicants", args=[job.pk]))
    messages.success(request, "Application withdrawn.")
    return redirect("my_applications")


def _profile_progress(profile):
    """How complete the profile is, and what is still missing."""
    checks = [
        ("Add a headline", bool(profile.headline)),
        ("Write a short summary about you", bool(profile.summary)),
        ("List your skills", bool(profile.skills.strip())),
        ("Add your location", bool(profile.location)),
        ("Add a phone number", bool(profile.phone)),
        ("Upload your resume", bool(profile.resume)),
    ]
    done = sum(1 for _, ok in checks if ok)
    return {"percent": round(100 * done / len(checks)),
            "todo": [text for text, ok in checks if not ok]}


@user_required
def profile(request):
    instance, _ = Profile.objects.get_or_create(user=request.user)
    progress = _profile_progress(instance)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        if "resume" in form.changed_data and saved.resume:
            with saved.resume.open("rb") as handle:
                saved.resume_text = extract_text(handle, saved.resume.name)
            saved.save(update_fields=["resume_text"])
            if not saved.resume_text:
                messages.error(request, "No text could be read from your resume.")
        messages.success(request, "Profile saved.")
        return redirect("profile")
    return render(request, "portal/profile.html",
                  {"form": form, "profile": instance, "progress": progress})


@user_required
def resume_analyser(request):
    """Free resume check for job seekers: skills found, completeness tips, optional job match."""
    form = ResumeAnalyserForm(request.POST or None, request.FILES or None, jobs=services.open_jobs())
    result = job = None
    if request.method == "POST" and form.is_valid():
        upload = form.cleaned_data["resume"]
        job = form.cleaned_data["job"]
        text = extract_text(upload, upload.name)
        result = analyzer.analyze_resume(text, services.job_data(job) if job else None)
        if not result["ok"]:
            messages.error(request, result["error"])
            result = None
    return render(request, "portal/resume_analyser.html", {"form": form, "result": result, "job": job})


@user_required
def recommended_jobs(request):
    return render(request, "portal/recommended_jobs.html",
                  {"recommended": services.recommend_jobs(request.user)})


@user_required
def saved_jobs(request):
    saved = request.user.saved_jobs.select_related("job")
    return render(request, "portal/saved_jobs.html", {"saved": saved})


@user_required
@require_POST
def toggle_save(request, pk):
    job = get_object_or_404(Job, pk=pk)
    existing = SavedJob.objects.filter(user=request.user, job=job)
    if existing.exists():
        existing.delete()
        messages.info(request, "Removed from saved jobs.")
    elif job.is_open:
        SavedJob.objects.get_or_create(user=request.user, job=job)
        messages.success(request, "Job saved.")
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect("saved_jobs")


@login_required
def notifications(request):
    items = list(Notification.objects.filter(user=request.user)[:50])
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return render(request, "portal/notifications.html", {"items": items, "unread_count": 0})


# ---------- HR ----------

@hr_required
def hr_dashboard(request):
    jobs = list(
        Job.objects.filter(posted_by=request.user)
        .annotate(total=Count("applications"))
        .order_by("-created_at")
    )
    applications = Application.objects.filter(job__posted_by=request.user)
    counts = dict(applications.order_by().values_list("status").annotate(n=Count("id")))
    total = sum(counts.values())
    avg_score = applications.aggregate(avg=Avg("ai_score"))["avg"]
    pipeline = [
        {"value": value, "label": label, "count": counts.get(value, 0),
         "percent": round(100 * counts.get(value, 0) / total) if total else 0}
        for value, label in Application.Status.choices
    ]
    return render(request, "portal/hr_dashboard.html", {
        "jobs": jobs,
        "open_count": sum(job.is_open for job in jobs),
        "total": total,
        "hired": counts.get(Application.Status.HIRED, 0),
        "avg_score": round(avg_score) if avg_score is not None else None,
        "pipeline": pipeline,
        "recent": applications.select_related("job", "applicant")[:5],
        "interviews": applications.filter(
            status=Application.Status.INTERVIEW, interview_at__gte=timezone.now()
        ).select_related("job", "applicant").order_by("interview_at")[:5],
    })


@hr_required
def job_create(request):
    form = JobForm(request.POST or None, initial={"company": request.user.company_name})
    if request.method == "POST" and form.is_valid():
        job = form.save(commit=False)
        job.posted_by = request.user
        job.save()
        messages.success(request, "Job posted. See recommended candidates from your dashboard.")
        return redirect("hr_dashboard")
    return render(request, "portal/form.html",
                  {"form": form, "title": "Post a Job", "button": "Post Job"})


@hr_required
def job_edit(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    form = JobForm(request.POST or None, instance=job)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Job updated.")
        return redirect("hr_dashboard")
    return render(request, "portal/form.html",
                  {"form": form, "title": "Edit Job", "button": "Save"})


@hr_required
def job_delete(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    if request.method == "POST":
        job.delete()
        messages.success(request, "Job deleted.")
        return redirect("hr_dashboard")
    return render(request, "portal/confirm_delete.html", {"job": job})


def _filtered_applications(request, job):
    """Applications for a job, filtered by the query string and ranked best first."""
    applications = job.applications.select_related("applicant")
    status = request.GET.get("status", "")
    min_score = request.GET.get("min_score", "")
    query = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "score")
    if status in Application.Status.values:
        applications = applications.filter(status=status)
    if min_score.isdecimal():
        applications = applications.filter(ai_score__gte=min(int(min_score), 100))
    if query:
        applications = applications.filter(
            Q(applicant__username__icontains=query)
            | Q(applicant__first_name__icontains=query)
            | Q(applicant__last_name__icontains=query)
            | Q(matched_skills__icontains=query)
        )
    if sort == "newest":
        applications = applications.order_by("-applied_at")
    else:
        applications = applications.order_by(F("ai_score").desc(nulls_last=True), "-applied_at")
    return applications, {"status": status, "min_score": min_score, "q": query, "sort": sort}


@hr_required
def applicants(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    applications, filters = _filtered_applications(request, job)
    return render(request, "portal/applicants.html", {
        "job": job,
        "applications": applications,
        "filters": filters,
        "query_string": request.GET.urlencode(),
        "statuses": Application.Status.choices,
        "unscreened": job.applications.filter(screened_at__isnull=True).count(),
    })


@hr_required
def export_applicants(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    applications, _ = _filtered_applications(request, job)

    def safe(value):
        # Stop spreadsheet programs from running applicant text as a formula.
        text = str(value)
        return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="applicants-job-{job.pk}.csv"'
    response.write("﻿")
    writer = csv.writer(response)
    writer.writerow(["Name", "Username", "Email", "Status", "Score",
                     "Matched skills", "Missing skills", "Applied on"])
    for app in applications:
        writer.writerow([safe(value) for value in (
            app.applicant.get_full_name(), app.applicant.username, app.applicant.email,
            app.get_status_display(), "" if app.ai_score is None else app.ai_score,
            app.matched_skills, app.missing_skills,
            timezone.localtime(app.applied_at).strftime("%Y-%m-%d"),
        )])
    return response


@hr_required
@require_POST
def bulk_status(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    form = StatusForm(request.POST)
    ids = [value for value in request.POST.getlist("ids") if value.isdecimal()]
    if not form.is_valid() or not ids:
        messages.error(request, "Select at least one applicant and a status.")
    else:
        changed = sum(
            services.change_status(application, form.cleaned_data["status"])
            for application in job.applications.filter(pk__in=ids)
        )
        messages.success(request, f"{changed} application(s) updated.")
    return redirect("applicants", pk=job.pk)


@hr_required
@require_POST
def screen_all(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    # A small batch per click keeps the page from timing out.
    batch = list(job.applications.filter(screened_at__isnull=True)[:10])
    for application in batch:
        services.run_screening(application)
    messages.success(request, f"{len(batch)} application(s) screened.")
    return redirect("applicants", pk=job.pk)


def _own_application(request, pk):
    return get_object_or_404(
        Application.objects.select_related("job", "applicant"),
        pk=pk, job__posted_by=request.user,
    )


def _render_application(request, application, interview_form=None):
    return render(request, "portal/application_detail.html", {
        "app": application,
        "profile": Profile.objects.filter(user=application.applicant).first(),
        "statuses": Application.Status.choices,
        "interview_form": interview_form or InterviewForm(instance=application),
        "notes_form": NotesForm(instance=application),
    })


@hr_required
def application_detail(request, pk):
    return _render_application(request, _own_application(request, pk))


@hr_required
@require_POST
def update_status(request, pk):
    application = _own_application(request, pk)
    form = StatusForm(request.POST)
    if form.is_valid():
        services.change_status(application, form.cleaned_data["status"])
        messages.success(request, "Status updated.")
    else:
        messages.error(request, "Invalid status.")
    return redirect("application_detail", pk=application.pk)


@hr_required
@require_POST
def schedule_interview(request, pk):
    application = _own_application(request, pk)
    form = InterviewForm(request.POST, instance=application)
    if not form.is_valid():
        return _render_application(request, application, form)
    form.save()
    services.change_status(application, Application.Status.INTERVIEW, send_notice=False)
    when = timezone.localtime(application.interview_at).strftime("%d %b %Y, %I:%M %p %Z")
    services.notify(
        application.applicant,
        f"Interview for {application.job.title}: {when}. {application.interview_details}",
        reverse("my_applications"),
    )
    messages.success(request, "Interview scheduled and applicant notified.")
    return redirect("application_detail", pk=application.pk)


@hr_required
@require_POST
def save_notes(request, pk):
    application = _own_application(request, pk)
    form = NotesForm(request.POST, instance=application)
    if form.is_valid():
        form.save()
        messages.success(request, "Notes saved.")
    return redirect("application_detail", pk=application.pk)


@hr_required
@require_POST
def rescreen(request, pk):
    application = _own_application(request, pk)
    services.run_screening(application)
    messages.success(request, "Resume screened again.")
    return redirect("application_detail", pk=application.pk)


@hr_required
def recommended_candidates(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    invited = set(
        Notification.objects.filter(link=reverse("job_detail", args=[job.pk]))
        .values_list("user_id", flat=True)
    )
    return render(request, "portal/candidates.html", {
        "job": job,
        "candidates": services.recommend_candidates(job),
        "invited": invited,
    })


@hr_required
@require_POST
def invite_candidate(request, pk, user_id):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user)
    candidate = get_object_or_404(
        Profile, user_id=user_id, is_discoverable=True, user__role="user", user__is_active=True
    )
    link = reverse("job_detail", args=[job.pk])
    if not job.is_open:
        messages.error(request, "This job is closed.")
    elif Notification.objects.filter(user=candidate.user, link=link).exists():
        messages.info(request, "This candidate was already invited.")
    else:
        services.notify(candidate.user, f"{job.company} invites you to apply for {job.title}.", link)
        messages.success(request, "Invitation sent.")
    return redirect("recommended_candidates", pk=job.pk)


@login_required
def download_resume(request, pk):
    application = get_object_or_404(Application.objects.select_related("job"), pk=pk)
    if request.user.pk not in (application.applicant_id, application.job.posted_by_id):
        raise PermissionDenied
    if not application.resume or not application.resume.storage.exists(application.resume.name):
        raise Http404("Resume file not found.")
    return FileResponse(
        application.resume.open("rb"),
        as_attachment=True,
        filename=os.path.basename(application.resume.name),
    )
