from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("", views.job_list, name="job_list"),
    path("jobs/<int:pk>/", views.job_detail, name="job_detail"),
    path("jobs/<int:pk>/apply/", views.apply_job, name="apply_job"),
    path("my-applications/", views.my_applications, name="my_applications"),

    path("register/", views.register, name="register"),
    path("login/", views.UserLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),

    path("hr/register/", views.hr_register, name="hr_register"),
    path("hr/login/", views.HRLoginView.as_view(), name="hr_login"),
    path("hr/dashboard/", views.hr_dashboard, name="hr_dashboard"),
    path("hr/jobs/new/", views.job_create, name="job_create"),
    path("hr/jobs/<int:pk>/edit/", views.job_edit, name="job_edit"),
    path("hr/jobs/<int:pk>/delete/", views.job_delete, name="job_delete"),
    path("hr/jobs/<int:pk>/applicants/", views.applicants, name="applicants"),
    path("hr/applications/<int:pk>/status/", views.update_status, name="update_status"),
    path("applications/<int:pk>/resume/", views.download_resume, name="download_resume"),
    path("applications/<int:pk>/withdraw/", views.withdraw, name="withdraw"),

    path("profile/", views.profile, name="profile"),
    path("recommended/", views.recommended_jobs, name="recommended_jobs"),
    path("resume-analyser/", views.resume_analyser, name="resume_analyser"),
    path("saved/", views.saved_jobs, name="saved_jobs"),
    path("jobs/<int:pk>/save/", views.toggle_save, name="toggle_save"),
    path("notifications/", views.notifications, name="notifications"),

    path("hr/jobs/<int:pk>/export/", views.export_applicants, name="export_applicants"),
    path("hr/jobs/<int:pk>/bulk-status/", views.bulk_status, name="bulk_status"),
    path("hr/jobs/<int:pk>/screen/", views.screen_all, name="screen_all"),
    path("hr/jobs/<int:pk>/candidates/", views.recommended_candidates,
         name="recommended_candidates"),
    path("hr/jobs/<int:pk>/invite/<int:user_id>/", views.invite_candidate,
         name="invite_candidate"),
    path("hr/applications/<int:pk>/", views.application_detail, name="application_detail"),
    path("hr/applications/<int:pk>/interview/", views.schedule_interview,
         name="schedule_interview"),
    path("hr/applications/<int:pk>/notes/", views.save_notes, name="save_notes"),
    path("hr/applications/<int:pk>/rescreen/", views.rescreen, name="rescreen"),
]
