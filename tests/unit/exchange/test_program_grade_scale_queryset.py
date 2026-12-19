"""Regression: program list must join default_grade_scale (no per-row FK hits)."""

from __future__ import annotations

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIRequestFactory

from exchange.serializers import ProgramSerializer
from exchange.views import ProgramViewSet
from grades.models import GradeScale
from tests.utils import TestUtils


def _grade_scale_lookup_count(queries: list) -> int:
    """Count SQL that loads grades_gradescale rows (FK follow or explicit)."""
    count = 0
    for q in queries:
        sql = q["sql"].lower()
        if "grades_gradescale" in sql and "select" in sql:
            count += 1
    return count


@pytest.mark.django_db
def test_program_list_select_related_includes_default_grade_scale():
    view = ProgramViewSet()
    view.action = "list"
    view.request = APIRequestFactory().get("/api/programs/")
    view.format_kwarg = None
    related = view.get_queryset().query.select_related
    assert "default_grade_scale" in related
    assert "application_form" in related


@pytest.mark.django_db
def test_program_list_grade_scale_query_count_does_not_grow_with_rows():
    """Serializing N programs with distinct grade scales must not N+1 on scale.name."""
    prefix = "ZZ GradeScale Perf"
    scales = [
        GradeScale.objects.create(
            name=f"Scale {i}",
            code=f"SCALE_PERF_{i}",
            min_value=0.0,
            max_value=10.0,
            passing_value=5.0,
        )
        for i in range(20)
    ]
    created = [
        TestUtils.create_test_program(
            name=f"{prefix} {i:02d}",
            default_grade_scale=scale,
        )
        for i, scale in enumerate(scales)
    ]
    created_ids = [p.pk for p in created]

    factory = APIRequestFactory()
    request = factory.get("/api/programs/")
    view = ProgramViewSet()
    view.action = "list"
    view.request = request
    view.format_kwarg = None

    def _serialize_n(n: int) -> tuple[int, list[str]]:
        # Scope to our rows so migration-seeded programs cannot dilute the sample.
        qs = view.get_queryset().filter(pk__in=created_ids[:n])
        with CaptureQueriesContext(connection) as ctx:
            data = ProgramSerializer(qs, many=True).data
        names = [row.get("default_grade_scale_name") or "" for row in data]
        return _grade_scale_lookup_count(ctx.captured_queries), names

    count_one, names_one = _serialize_n(1)
    assert names_one == ["Scale 0"]

    count_twenty, names_twenty = _serialize_n(20)
    assert names_twenty == [f"Scale {i}" for i in range(20)]

    assert count_twenty <= count_one + 1, (
        f"Grade-scale lookup queries grew from {count_one} (1 row) to "
        f"{count_twenty} (20 rows); default_grade_scale is still N+1."
    )
    # Prefer zero follow-up lookups when select_related is applied.
    assert count_twenty <= 1
