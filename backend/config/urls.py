from django.contrib import admin
from django.db import connection
from django.urls import include, path
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            connection.ensure_connection()
        except Exception:
            return Response({"status": "error"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


v1_urlpatterns = [
    path("auth/", include("accounts.urls", namespace="accounts")),
    path("organizations/", include("organizations.urls", namespace="organizations")),
    path("workspace/", include("projects.urls", namespace="projects")),
    path("workspace/", include("goals.urls", namespace="goals")),
    path("workspace/", include("tasks.urls", namespace="tasks")),
    path("workspace/", include("chat.urls", namespace="chat")),
    path("workspace/", include("tracking.urls", namespace="tracking")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/", include((v1_urlpatterns, "v1"))),
]
