from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from .models import Application, Job, Profile, User

MAX_RESUME_SIZE = 5 * 1024 * 1024  # 5 MB


def _check_size(resume):
    if isinstance(resume, UploadedFile) and resume.size > MAX_RESUME_SIZE:
        raise forms.ValidationError("Resume must be 5 MB or smaller.")
    return resume


class UserRegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.USER
        if commit:
            user.save()
        return user


class HRRegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    company_name = forms.CharField(max_length=150)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "company_name")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.HR
        if commit:
            user.save()
        return user


class UserLoginForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.role != User.Role.USER:
            raise forms.ValidationError("This is an HR account. Please use HR Login.")


class HRLoginForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.role != User.Role.HR:
            raise forms.ValidationError("This is not an HR account. Please use User Login.")


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = (
            "title", "company", "location", "job_type", "salary",
            "description", "requirements", "skills", "min_experience", "last_date", "is_active",
        )
        widgets = {
            "last_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ("resume", "cover_letter")
        help_texts = {"resume": "PDF or DOCX, up to 5 MB."}

    def clean_resume(self):
        return _check_size(self.cleaned_data["resume"])


class ResumeAnalyserForm(forms.Form):
    """Analyse a resume without applying. The file is read in memory and not saved."""
    resume = forms.FileField(
        validators=[FileExtensionValidator(["pdf", "docx"])],
        help_text="PDF or DOCX, up to 5 MB. Not stored.",
    )
    job = forms.ModelChoiceField(
        queryset=Job.objects.none(), required=False, empty_label="General analysis (no job)",
        label="Compare with a job",
    )

    def __init__(self, *args, jobs=None, **kwargs):
        super().__init__(*args, **kwargs)
        if jobs is not None:
            self.fields["job"].queryset = jobs

    def clean_resume(self):
        return _check_size(self.cleaned_data["resume"])


class StatusForm(forms.Form):
    status = forms.ChoiceField(choices=Application.Status.choices)


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = (
            "headline", "summary", "skills", "experience_years",
            "location", "phone", "resume", "is_discoverable",
        )
        widgets = {"resume": forms.FileInput}
        help_texts = {"resume": "PDF or DOCX, up to 5 MB. Improves your recommendations."}

    def clean_resume(self):
        return _check_size(self.cleaned_data["resume"])


class InterviewForm(forms.ModelForm):
    interview_at = forms.DateTimeField(
        label="Interview date and time",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )

    class Meta:
        model = Application
        fields = ("interview_at", "interview_details")

    def clean_interview_at(self):
        value = self.cleaned_data["interview_at"]
        if value <= timezone.now():
            raise forms.ValidationError("Choose a time in the future.")
        return value


class NotesForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ("hr_notes",)
