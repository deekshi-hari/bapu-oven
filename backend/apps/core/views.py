from django.db import connection
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Simple liveness check: is the app up and can it reach the database?"""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # monitoring may poll this often

    @extend_schema(
        tags=["system"],
        summary="Health check",
        description="Public and never rate-limited. 200 when the app and database work, "
        "503 if the database can't be reached.",
        responses=inline_serializer(
            "Health",
            {
                "status": serializers.CharField(),
                "database": serializers.CharField(),
                "time": serializers.DateTimeField(),
            },
        ),
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            db_status = "ok"
        except Exception:  # noqa: BLE001 - report, don't crash the health check
            db_status = "error"
        return Response(
            {
                "status": "ok" if db_status == "ok" else "degraded",
                "database": db_status,
                "time": timezone.localtime(),
            },
            status=200 if db_status == "ok" else 503,
        )
