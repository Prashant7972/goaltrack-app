from django.contrib import admin
from .models import JoinRequest, Membership, Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "created_by", "invite_code", "created_at")
    search_fields = ("name", "invite_code")
    readonly_fields = ("invite_code", "created_at")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("organization", "user", "role", "joined_at")
    list_filter = ("role", "organization")


@admin.register(JoinRequest)
class JoinRequestAdmin(admin.ModelAdmin):
    list_display = ("organization", "user", "status", "created_at")
    list_filter = ("status", "organization")
