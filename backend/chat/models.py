from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from organizations.models import Organization


class ChatGroup(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="chat_groups")
    name = models.CharField(max_length=120)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_chat_groups")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("organization", "name")
        ordering = ["name"]

    def __str__(self):
        return f"{self.organization.name} - #{self.name}"


class Message(models.Model):
    MAX_CONTENT_LENGTH = 4000

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="messages")
    group = models.ForeignKey(ChatGroup, on_delete=models.CASCADE, null=True, blank=True, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_messages")
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["organization", "group", "created_at"], name="chat_msg_org_grp_created_idx"),
        ]

    def clean(self):
        if self.group_id and self.group.organization_id != self.organization_id:
            raise ValidationError("Chat group must belong to the same organization.")

    def __str__(self):
        return f"{self.sender.email}: {self.content[:30]}"
