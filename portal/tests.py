import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Application, Job, Notification, Profile, User

TEMP_MEDIA = tempfile.mkdtemp()
PASSWORD = "Str0ng-Pass-123"


@override_settings(MEDIA_ROOT=TEMP_MEDIA, ANTHROPIC_API_KEY="")
class PortalTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.hr = User.objects.create_user("hr1", password=PASSWORD, role=User.Role.HR)
        self.seeker = User.objects.create_user("user1", password=PASSWORD)
        self.job = Job.objects.create(
            posted_by=self.hr, title="Python Developer", company="Acme",
            location="Remote", description="Build Django apps",
        )

    def resume(self, name="cv.pdf"):
        return SimpleUploadedFile(name, b"%PDF-1.4 test")

    def apply(self, name="cv.pdf"):
        return self.client.post(reverse("apply_job", args=[self.job.pk]), {"resume": self.resume(name)})

    def register_data(self, **extra):
        data = {"username": "newperson", "email": "n@example.com",
                "password1": PASSWORD, "password2": PASSWORD}
        data.update(extra)
        return data

    def test_public_pages_load(self):
        for url in [reverse("job_list"), reverse("job_detail", args=[self.job.pk]),
                    reverse("login"), reverse("hr_login"),
                    reverse("register"), reverse("hr_register")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_user_registration(self):
        self.client.post(reverse("register"), self.register_data())
        self.assertEqual(User.objects.get(username="newperson").role, User.Role.USER)

    def test_hr_registration_needs_no_code(self):
        self.assertNotContains(self.client.get(reverse("hr_register")), "signup code")
        response = self.client.post(
            reverse("hr_register"), self.register_data(company_name="Acme Ltd"))
        self.assertRedirects(response, reverse("hr_dashboard"))
        self.assertEqual(User.objects.get(username="newperson").role, User.Role.HR)

    def test_hr_dashboard_shows_smarthire_intro(self):
        self.client.force_login(self.hr)
        self.assertContains(self.client.get(reverse("hr_dashboard")), "SmartHire")

    def test_profile_shows_progress(self):
        self.client.force_login(self.seeker)
        self.assertContains(self.client.get(reverse("profile")), "Profile strength")

    def test_logins_are_separate(self):
        response = self.client.post(reverse("login"), {"username": "hr1", "password": PASSWORD})
        self.assertContains(response, "Please use HR Login")
        response = self.client.post(reverse("hr_login"), {"username": "user1", "password": PASSWORD})
        self.assertContains(response, "not an HR account")
        response = self.client.post(reverse("hr_login"), {"username": "hr1", "password": PASSWORD})
        self.assertRedirects(response, reverse("hr_dashboard"))

    def test_hr_can_post_job(self):
        self.client.force_login(self.hr)
        self.client.post(reverse("job_create"), {
            "title": "Tester", "company": "Acme", "location": "Pune",
            "job_type": "full_time", "description": "Test things", "is_active": "on",
            "min_experience": "0",
        })
        self.assertTrue(Job.objects.filter(title="Tester", posted_by=self.hr).exists())
        self.assertContains(self.client.get(reverse("hr_dashboard")), "Tester")

    def test_user_cannot_use_hr_pages(self):
        self.client.force_login(self.seeker)
        self.assertEqual(self.client.get(reverse("job_create")).status_code, 403)

    def test_user_can_apply_only_once(self):
        self.client.force_login(self.seeker)
        self.apply()
        self.apply()
        self.assertEqual(Application.objects.count(), 1)
        self.assertContains(self.client.get(reverse("my_applications")), "Python Developer")

    def test_wrong_file_type_rejected(self):
        self.client.force_login(self.seeker)
        self.apply("virus.exe")
        self.assertEqual(Application.objects.count(), 0)

    def test_closed_job_cannot_be_applied(self):
        self.job.is_active = False
        self.job.save()
        self.client.force_login(self.seeker)
        self.assertEqual(self.apply().status_code, 404)

    def test_hr_reviews_application(self):
        self.client.force_login(self.seeker)
        self.apply()
        application = Application.objects.get()
        self.client.force_login(self.hr)
        self.assertContains(self.client.get(reverse("applicants", args=[self.job.pk])), "user1")
        self.client.post(reverse("update_status", args=[application.pk]), {"status": "shortlisted"})
        application.refresh_from_db()
        self.assertEqual(application.status, "shortlisted")
        response = self.client.get(reverse("download_resume", args=[application.pk]))
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_other_hr_has_no_access(self):
        self.client.force_login(self.seeker)
        self.apply()
        application = Application.objects.get()
        other = User.objects.create_user("hr2", password=PASSWORD, role=User.Role.HR)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("job_edit", args=[self.job.pk])).status_code, 404)
        self.assertEqual(
            self.client.get(reverse("download_resume", args=[application.pk])).status_code, 403)

    def make_application(self):
        self.client.force_login(self.seeker)
        self.apply()
        return Application.objects.get()

    def test_application_is_screened_safely(self):
        application = self.make_application()  # the fake PDF has no readable text
        self.assertIsNotNone(application.screened_at)
        self.assertIsNone(application.ai_score)
        self.assertEqual(application.history.count(), 1)
        self.assertTrue(Notification.objects.filter(user=self.hr).exists())

    def test_new_pages_load(self):
        application = self.make_application()
        for name in ["job_list", "profile", "recommended_jobs", "saved_jobs",
                     "my_applications", "notifications"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.client.force_login(self.hr)
        for name, pk in [("applicants", self.job.pk), ("recommended_candidates", self.job.pk),
                         ("application_detail", application.pk), ("job_edit", self.job.pk),
                         ("job_delete", self.job.pk)]:
            self.assertEqual(self.client.get(reverse(name, args=[pk])).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("hr_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("notifications")).status_code, 200)

    def test_recommendations_need_opt_in(self):
        self.job.skills = "Python, Django"
        self.job.save()
        profile = Profile.objects.create(user=self.seeker, skills="Python, Django")
        self.client.force_login(self.seeker)
        self.assertContains(self.client.get(reverse("recommended_jobs")), "Python Developer")
        self.client.force_login(self.hr)
        url = reverse("recommended_candidates", args=[self.job.pk])
        self.assertNotContains(self.client.get(url), "user1")
        profile.is_discoverable = True
        profile.save()
        self.assertContains(self.client.get(url), "user1")
        invite = reverse("invite_candidate", args=[self.job.pk, self.seeker.pk])
        self.client.post(invite)
        self.client.post(invite)
        self.assertEqual(Notification.objects.filter(user=self.seeker).count(), 1)

    def test_interview_scheduling(self):
        application = self.make_application()
        self.client.force_login(self.hr)
        url = reverse("schedule_interview", args=[application.pk])
        self.client.post(url, {"interview_at": "2000-01-01T10:00"})
        application.refresh_from_db()
        self.assertIsNone(application.interview_at)
        self.client.post(url, {"interview_at": "2099-01-01T10:00", "interview_details": "Room 1"})
        application.refresh_from_db()
        self.assertEqual(application.status, "interview")
        self.assertTrue(Notification.objects.filter(user=self.seeker).exists())

    def test_bulk_status_and_export(self):
        application = self.make_application()
        self.client.force_login(self.hr)
        self.client.post(reverse("bulk_status", args=[self.job.pk]),
                         {"ids": [application.pk], "status": "offer"})
        application.refresh_from_db()
        self.assertEqual(application.status, "offer")
        response = self.client.get(reverse("export_applicants", args=[self.job.pk]))
        self.assertContains(response, "user1")

    def test_save_and_withdraw(self):
        application = self.make_application()
        self.client.post(reverse("toggle_save", args=[self.job.pk]))
        self.assertEqual(self.seeker.saved_jobs.count(), 1)
        self.client.post(reverse("toggle_save", args=[self.job.pk]))
        self.assertEqual(self.seeker.saved_jobs.count(), 0)
        self.client.post(reverse("withdraw", args=[application.pk]))
        self.assertEqual(Application.objects.count(), 0)

    def test_profile_save(self):
        self.client.force_login(self.seeker)
        self.client.post(reverse("profile"), {
            "skills": "Python", "experience_years": "1", "resume": self.resume(),
        })
        self.assertEqual(Profile.objects.get(user=self.seeker).skills, "Python")


@override_settings(MEDIA_ROOT=TEMP_MEDIA, ANTHROPIC_API_KEY="")
class ResumeAnalyserTests(TestCase):
    TEXT = ("Experience\nBuilt Django apps in Python with SQL.\nEducation\nB.Sc. in Computer Science\n"
            "Skills\nPython, Django, SQL, Git\nme@example.com")

    def setUp(self):
        from .test_screening import docx

        self.make_docx = lambda: SimpleUploadedFile("cv.docx", docx(self.TEXT).read())
        self.hr = User.objects.create_user("hr2", password=PASSWORD, role=User.Role.HR)
        self.seeker = User.objects.create_user("user2", password=PASSWORD)
        self.job = Job.objects.create(
            posted_by=self.hr, title="Python Developer", company="Acme", location="Remote",
            description="Build Django apps", skills="Python, Django, Docker",
        )

    def test_analyser_is_for_job_seekers_only(self):
        self.assertEqual(self.client.get(reverse("resume_analyser")).status_code, 302)
        self.client.login(username="hr2", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("resume_analyser")).status_code, 403)

    def test_analyse_resume_with_job(self):
        self.client.login(username="user2", password=PASSWORD)
        response = self.client.post(reverse("resume_analyser"),
                                    {"resume": self.make_docx(), "job": self.job.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Skills detected")
        self.assertContains(response, "docker")  # the missing skill is reported
        self.assertEqual(Application.objects.count(), 0)  # nothing is stored or applied

    def test_application_stores_analysis_for_hr(self):
        self.client.login(username="user2", password=PASSWORD)
        self.client.post(reverse("apply_job", args=[self.job.pk]), {"resume": self.make_docx()})
        application = Application.objects.get()
        self.assertIsNotNone(application.analysis)
        self.assertIn("python", application.analysis["skills"])
        self.client.logout()
        self.client.login(username="hr2", password=PASSWORD)
        response = self.client.get(reverse("application_detail", args=[application.pk]))
        self.assertContains(response, "Resume details (NLP)")
