from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Application, Job, Notification, Profile, SavedJob, StatusHistory, User


@admin.register(User)
class PortalUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "company_name", "is_staff")
    list_filter = ("role", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Portal", {"fields": ("role", "company_name")}),)


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "location", "posted_by", "is_active", "created_at")
    search_fields = ("title", "company")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("applicant", "job", "status", "ai_score", "applied_at")
    list_filter = ("status",)


admin.site.register([Profile, StatusHistory, Notification, SavedJob])
