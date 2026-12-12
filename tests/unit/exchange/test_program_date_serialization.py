"""Program date-only fields must serialize as calendar dates (YYYY-MM-DD)."""

from datetime import date

from exchange.serializers import ProgramSerializer


def test_program_serializer_date_fields_emit_yyyy_mm_dd():
    """API clients (e.g. America/Mexico_City) must receive civil dates only."""
    serializer = ProgramSerializer()
    for name in (
        "start_date",
        "end_date",
        "application_open_date",
        "application_deadline",
    ):
        field = serializer.fields[name]
        assert field.to_representation(date(2027, 1, 15)) == "2027-01-15"
        assert "T" not in field.to_representation(date(2027, 1, 15))


def test_program_date_fields_accept_date_only_input():
    serializer = ProgramSerializer()
    assert serializer.fields["start_date"].to_internal_value("2027-01-15") == date(
        2027, 1, 15
    )


def test_program_date_fields_reject_datetime_shaped_input():
    serializer = ProgramSerializer(
        data={
            "name": "X",
            "description": "",
            "start_date": "2027-01-15T00:00:00Z",
            "end_date": "2027-06-30T00:00:00Z",
            "is_active": True,
        }
    )
    assert not serializer.is_valid()
    assert "start_date" in serializer.errors
    assert "end_date" in serializer.errors
