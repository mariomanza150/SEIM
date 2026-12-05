import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import (
    AgreementComment,
    Application,
    ApplicationStatus,
    ApplicationSubjectPlanVersion,
    ApplicationSubjectSelection,
    Comment,
    EligibilityRuleSet,
    ExchangeAgreement,
    HostAcademicProgram,
    HostInstitution,
    HostSchool,
    HostSubject,
    PartnerContact,
    Program,
    ProgramFieldRequirement,
    SavedSearch,
    ScholarshipScoringRuleset,
    TimelineEvent,
    application_host_academic_program_display,
    application_host_institution_display,
    application_host_school_display,
    program_host_destination_mode,
    resolve_host_destination_names,
    validate_application_host_destination,
    visible_host_subjects_queryset,
)

_TIMELINE_EVENT_FIELDS = tuple(f.name for f in TimelineEvent._meta.fields) + (
    "created_by_name",
)
from .services import ApplicationService

_APPLICATION_MODEL_FIELDS = tuple(f.name for f in Application._meta.fields) + tuple(
    f.name for f in Application._meta.many_to_many
)


class ProgramFieldRequirementSerializer(serializers.ModelSerializer):
    required_from_status = serializers.SlugRelatedField(
        slug_field="name",
        queryset=ApplicationStatus.objects.all(),
        allow_null=True,
        required=False,
    )

    class Meta:
        model = ProgramFieldRequirement
        fields = ("id", "source", "field_key", "required_from_status")
        extra_kwargs = {"id": {"required": False, "read_only": False}}

    def validate(self, attrs):
        from exchange.lifecycle_requirements import SOURCE_FORM, allowed_field_keys

        source = attrs.get("source", getattr(self.instance, "source", None))
        key = (
            attrs.get("field_key") or getattr(self.instance, "field_key", "") or ""
        ).strip()
        attrs["field_key"] = key
        allowed = allowed_field_keys(source)
        if not key:
            raise serializers.ValidationError({"field_key": "Field key is required."})
        if allowed is not None and key not in allowed:
            raise serializers.ValidationError(
                {"field_key": "Unknown field key for this source."}
            )
        if source == SOURCE_FORM and not key:
            raise serializers.ValidationError(
                {"field_key": "Form field key is required."}
            )
        return attrs


class ProgramSerializer(serializers.ModelSerializer):
    # Calendar dates (not instants): always YYYY-MM-DD, never UTC-midnight
    # datetime strings. Clients in America/Mexico_City must treat these as
    # civil dates without timezone conversion.
    start_date = serializers.DateField(format="%Y-%m-%d", input_formats=["%Y-%m-%d"])
    end_date = serializers.DateField(format="%Y-%m-%d", input_formats=["%Y-%m-%d"])
    application_open_date = serializers.DateField(
        format="%Y-%m-%d",
        input_formats=["%Y-%m-%d"],
        allow_null=True,
        required=False,
    )
    application_deadline = serializers.DateField(
        format="%Y-%m-%d",
        input_formats=["%Y-%m-%d"],
        allow_null=True,
        required=False,
    )
    application_window_open = serializers.SerializerMethodField()
    application_window_message = serializers.SerializerMethodField()
    coordinator_details = serializers.SerializerMethodField()
    enrollment_slots_remaining = serializers.SerializerMethodField()
    enrollment_seats_occupied = serializers.SerializerMethodField()
    field_requirements = ProgramFieldRequirementSerializer(many=True, required=False)
    field_requirement_catalog = serializers.SerializerMethodField()
    default_grade_scale_name = serializers.CharField(
        source="default_grade_scale.name", read_only=True, default="", allow_null=True
    )

    def get_field_requirement_catalog(self, obj):
        from exchange.lifecycle_requirements import field_requirement_catalog

        return field_requirement_catalog(obj)

    def get_application_window_open(self, obj):
        return obj.is_application_open()

    def get_application_window_message(self, obj):
        return obj.application_window_message

    def get_enrollment_slots_remaining(self, obj):
        used = getattr(obj, "_seat_holding_count", None)
        if used is None:
            return obj.enrollment_slots_remaining()
        if obj.enrollment_capacity is None:
            return None
        return max(0, obj.enrollment_capacity - used)

    def get_enrollment_seats_occupied(self, obj):
        if getattr(obj, "_seat_holding_count", None) is not None:
            return obj._seat_holding_count
        return obj.count_seat_holding_applications()

    def get_coordinator_details(self, obj):
        return [
            {
                "id": coordinator.id,
                "username": coordinator.username,
                "email": coordinator.email,
                "full_name": coordinator.get_full_name().strip()
                or coordinator.username,
            }
            for coordinator in obj.coordinators.all()
        ]

    def validate_coordinators(self, value):
        invalid_users = [
            user.username for user in value if not user.has_role("coordinator")
        ]
        if invalid_users:
            raise serializers.ValidationError(
                f"Only users with the coordinator role can be assigned to programs: {', '.join(invalid_users)}."
            )
        return value

    def validate_required_language(self, value):
        if value is None or value == "":
            return None
        from accounts.language_catalog import canonical_language_name

        canonical = canonical_language_name(value)
        if not canonical:
            raise serializers.ValidationError(
                "Select a language from the catalog or use a recognized spelling."
            )
        return canonical

    def validate(self, attrs):
        attrs = super().validate(attrs)
        lock = attrs.get(
            "lock_grade_scale",
            getattr(self.instance, "lock_grade_scale", False)
            if self.instance
            else False,
        )
        scale = attrs.get(
            "default_grade_scale",
            getattr(self.instance, "default_grade_scale", None)
            if self.instance
            else None,
        )
        if lock and not scale:
            raise serializers.ValidationError(
                {"lock_grade_scale": "Choose a default grade scale before locking it."}
            )
        return attrs

    def _sync_field_requirements(self, program, rows):
        if rows is None:
            return
        keep_ids = []
        for row in rows:
            source = row["source"]
            field_key = row["field_key"]
            defaults = {
                "required_from_status": row.get("required_from_status"),
            }
            req_id = row.get("id")
            if req_id:
                updated = ProgramFieldRequirement.objects.filter(
                    pk=req_id, program=program
                ).update(source=source, field_key=field_key, **defaults)
                if not updated:
                    raise serializers.ValidationError(
                        {
                            "field_requirements": (
                                f"Requirement {req_id} does not belong to this program."
                            )
                        }
                    )
                keep_ids.append(req_id)
            else:
                req, _ = ProgramFieldRequirement.objects.update_or_create(
                    program=program,
                    source=source,
                    field_key=field_key,
                    defaults=defaults,
                )
                keep_ids.append(req.id)
        ProgramFieldRequirement.objects.filter(program=program).exclude(
            pk__in=keep_ids
        ).delete()

    def create(self, validated_data):
        rows = validated_data.pop("field_requirements", None)
        program = super().create(validated_data)
        self._sync_field_requirements(program, rows)
        return program

    def update(self, instance, validated_data):
        rows = validated_data.pop("field_requirements", None)
        program = super().update(instance, validated_data)
        self._sync_field_requirements(program, rows)
        return program

    class Meta:
        model = Program
        fields = "__all__"


class EligibilityRuleSetSerializer(serializers.ModelSerializer):
    class Meta:
        model = EligibilityRuleSet
        fields = (
            "id",
            "name",
            "description",
            "schema_version",
            "content_revision",
            "rules_json",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "content_revision", "created_at", "updated_at")

    def validate_schema_version(self, value):
        from exchange.eligibility_ruleset_schema import (
            SUPPORTED_RULESET_SCHEMA_VERSIONS,
        )

        if value not in SUPPORTED_RULESET_SCHEMA_VERSIONS:
            raise serializers.ValidationError(
                f"Unsupported schema_version; supported: {sorted(SUPPORTED_RULESET_SCHEMA_VERSIONS)}."
            )
        return value

    def validate(self, attrs):
        from django.core.exceptions import ValidationError as DjangoValidationError

        from exchange.eligibility_ruleset_schema import (
            RULESET_DOCUMENT_SCHEMA_VERSION,
            validate_and_normalize_rules_json,
        )

        schema_version = attrs.get(
            "schema_version",
            getattr(self.instance, "schema_version", None)
            or RULESET_DOCUMENT_SCHEMA_VERSION,
        )
        if "rules_json" in attrs or self.instance is None:
            raw = attrs.get(
                "rules_json",
                getattr(self.instance, "rules_json", None) if self.instance else {},
            )
            try:
                attrs["rules_json"] = validate_and_normalize_rules_json(
                    raw, schema_version=schema_version
                )
            except DjangoValidationError as exc:
                if hasattr(exc, "message_dict"):
                    raise serializers.ValidationError(exc.message_dict) from exc
                raise serializers.ValidationError(
                    {"rules_json": list(exc.messages)}
                ) from exc
        attrs.setdefault("schema_version", schema_version)
        return attrs

    def create(self, validated_data):
        from exchange.eligibility_ruleset_schema import RULESET_DOCUMENT_SCHEMA_VERSION

        validated_data.setdefault("schema_version", RULESET_DOCUMENT_SCHEMA_VERSION)
        validated_data.setdefault("content_revision", 1)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if "rules_json" in validated_data and validated_data["rules_json"] != (
            instance.rules_json or {}
        ):
            validated_data["content_revision"] = (instance.content_revision or 1) + 1
        return super().update(instance, validated_data)


class ScholarshipScoringRulesetSerializer(serializers.ModelSerializer):
    """Staff CRUD for scholarship allocation factor max weights."""

    factor_catalog = serializers.SerializerMethodField()

    class Meta:
        model = ScholarshipScoringRuleset
        fields = (
            "id",
            "slug",
            "label",
            "description",
            "factor_weights",
            "factor_catalog",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "factor_catalog", "created_at", "updated_at")

    def get_factor_catalog(self, obj):
        from exchange.scholarship_scoring import DEFAULT_FACTOR_MAX, FACTOR_IDS

        labels = {
            "academic": "Academic record",
            "language": "Language proficiency",
            "program_fit": "Program / language fit",
            "application_quality": "Application quality (documents & form)",
            "timeliness": "Timeliness (within apply window)",
        }
        weights = obj.normalized_weights() if hasattr(obj, "normalized_weights") else {}
        return [
            {
                "id": fid,
                "label": labels.get(fid, fid),
                "max_points": weights.get(fid, DEFAULT_FACTOR_MAX.get(fid, 0)),
                "default_max_points": DEFAULT_FACTOR_MAX.get(fid, 0),
            }
            for fid in FACTOR_IDS
        ]

    def validate_factor_weights(self, value):
        from exchange.scholarship_scoring import DEFAULT_FACTOR_MAX, FACTOR_IDS

        if not isinstance(value, dict):
            raise serializers.ValidationError("factor_weights must be an object.")
        cleaned: dict[str, float] = {}
        for fid in FACTOR_IDS:
            raw = value.get(fid, DEFAULT_FACTOR_MAX[fid])
            try:
                num = float(raw)
            except (TypeError, ValueError) as exc:
                raise serializers.ValidationError({fid: "Must be a number."}) from exc
            if num <= 0 or num > 200:
                raise serializers.ValidationError(
                    {fid: "Must be greater than 0 and at most 200."}
                )
            cleaned[fid] = round(num, 2)
        unknown = set(value.keys()) - set(FACTOR_IDS)
        if unknown:
            raise serializers.ValidationError(
                f"Unknown factor keys: {', '.join(sorted(unknown))}."
            )
        return cleaned

    def validate_slug(self, value):
        slug = (value or "").strip().lower()
        if not slug:
            raise serializers.ValidationError("Slug is required.")
        return slug


class HostInstitutionSerializer(serializers.ModelSerializer):
    grade_scale_name = serializers.CharField(
        source="grade_scale.name", read_only=True, allow_null=True, default=None
    )
    grade_scale_code = serializers.CharField(
        source="grade_scale.code", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = HostInstitution
        fields = (
            "id",
            "program",
            "name",
            "country",
            "is_active",
            "grade_scale",
            "grade_scale_name",
            "grade_scale_code",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {"program": {"required": False}}
        read_only_fields = (
            "id",
            "created_at",
            "updated_at",
            "grade_scale_name",
            "grade_scale_code",
        )


class HostSchoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = HostSchool
        fields = (
            "id",
            "institution",
            "name",
            "is_active",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {"institution": {"required": False}}
        read_only_fields = ("id", "created_at", "updated_at")


class HostAcademicProgramSerializer(serializers.ModelSerializer):
    class Meta:
        model = HostAcademicProgram
        fields = (
            "id",
            "school",
            "name",
            "code",
            "is_active",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {"school": {"required": False}}
        read_only_fields = ("id", "created_at", "updated_at")


class HostSubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = HostSubject
        fields = (
            "id",
            "institution",
            "school",
            "academic_program",
            "code",
            "name",
            "credits",
            "is_active",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {"institution": {"required": False}}
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        instance = self.instance
        institution = attrs.get("institution")
        if institution is None and instance is not None:
            institution = instance.institution
        school = attrs.get("school", getattr(instance, "school", None))
        academic = attrs.get(
            "academic_program", getattr(instance, "academic_program", None)
        )
        errors = {}
        if school is not None and institution is not None:
            if school.institution_id != institution.id:
                errors["school"] = (
                    "Host school must belong to the selected host institution."
                )
        if academic is not None:
            if school is None:
                attrs["school"] = academic.school
                school = academic.school
            elif academic.school_id != school.id:
                errors["academic_program"] = (
                    "Host academic program must belong to the selected host school."
                )
            if (
                institution is not None
                and academic.school.institution_id != institution.id
            ):
                errors["academic_program"] = (
                    "Host academic program must belong to the selected host institution."
                )
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


def _is_staff_user(user) -> bool:
    return bool(
        user
        and hasattr(user, "has_any_role")
        and user.has_any_role(["coordinator", "admin"])
    )


def _application_subject_grades_locked(application) -> bool:
    return application.subject_selections.filter(
        grade_status__in=[
            ApplicationSubjectSelection.GradeStatus.PROPOSED,
            ApplicationSubjectSelection.GradeStatus.CONFIRMED,
        ]
    ).exists()


class ApplicationSubjectSelectionSerializer(serializers.ModelSerializer):
    host_subject_detail = HostSubjectSerializer(source="host_subject", read_only=True)
    host_course_code = serializers.CharField(read_only=True)
    host_course_name = serializers.CharField(read_only=True)
    proposed_host_grade_label = serializers.CharField(
        source="proposed_host_grade.label",
        read_only=True,
        allow_null=True,
        default=None,
    )
    confirmed_host_grade_label = serializers.CharField(
        source="confirmed_host_grade.label",
        read_only=True,
        allow_null=True,
        default=None,
    )
    home_grade_label = serializers.CharField(
        source="home_grade.label", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = ApplicationSubjectSelection
        fields = (
            "id",
            "application",
            "host_subject",
            "host_subject_detail",
            "custom_code",
            "custom_name",
            "custom_credits",
            "host_course_code",
            "host_course_name",
            "home_course_label",
            "home_course_code",
            "credits",
            "notes",
            "proposed_host_grade",
            "proposed_host_grade_label",
            "confirmed_host_grade",
            "confirmed_host_grade_label",
            "home_grade",
            "home_grade_label",
            "grade_status",
            "proposed_at",
            "proposed_by",
            "confirmed_at",
            "confirmed_by",
            "confirmation_notes",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "created_at",
            "updated_at",
            "host_subject_detail",
            "host_course_code",
            "host_course_name",
            "proposed_host_grade_label",
            "confirmed_host_grade",
            "confirmed_host_grade_label",
            "home_grade",
            "home_grade_label",
            "grade_status",
            "proposed_at",
            "proposed_by",
            "confirmed_at",
            "confirmed_by",
            "confirmation_notes",
        )

    def validate(self, attrs):
        application = attrs.get("application")
        if application is None and self.instance is not None:
            application = self.instance.application
        host_subject = (
            attrs["host_subject"]
            if "host_subject" in attrs
            else (self.instance.host_subject if self.instance is not None else None)
        )
        custom_name = attrs.get(
            "custom_name",
            self.instance.custom_name if self.instance is not None else "",
        )
        custom_code = attrs.get(
            "custom_code",
            self.instance.custom_code if self.instance is not None else "",
        )
        custom_credits = attrs.get(
            "custom_credits",
            self.instance.custom_credits if self.instance is not None else None,
        )

        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_staff = _is_staff_user(user)

        mapping_keys = {
            "host_subject",
            "custom_code",
            "custom_name",
            "custom_credits",
            "home_course_label",
            "home_course_code",
            "credits",
            "notes",
        }
        mapping_changed = bool(mapping_keys.intersection(attrs))
        grade_changed = "proposed_host_grade" in attrs

        if application is not None and user is not None:
            if not is_staff and application.student_id != user.pk:
                raise serializers.ValidationError(
                    {
                        "application": (
                            "You can only manage subjects on your own application."
                        )
                    }
                )

            status_name = getattr(application.status, "name", None)
            row_status = (
                self.instance.grade_status
                if self.instance is not None
                else ApplicationSubjectSelection.GradeStatus.NONE
            )
            locked_row = row_status in (
                ApplicationSubjectSelection.GradeStatus.PROPOSED,
                ApplicationSubjectSelection.GradeStatus.CONFIRMED,
            )
            app_locked = _application_subject_grades_locked(application)

            if not is_staff and mapping_changed:
                if self.instance is None and app_locked:
                    raise serializers.ValidationError(
                        {
                            "application": (
                                "Subject mappings cannot be changed after grades "
                                "have been proposed or confirmed."
                            )
                        }
                    )
                if self.instance is not None and locked_row:
                    raise serializers.ValidationError(
                        {
                            "application": (
                                "This subject mapping is locked until a coordinator "
                                "rejects the proposed grades."
                            )
                        }
                    )

            if grade_changed:
                proposed = attrs.get("proposed_host_grade")
                if proposed is not None:
                    host = getattr(application, "host_institution", None)
                    host_scale_id = (
                        getattr(host, "grade_scale_id", None)
                        if host is not None
                        else None
                    )
                    if not host_scale_id:
                        raise serializers.ValidationError(
                            {
                                "proposed_host_grade": (
                                    "Host institution must have a grade scale before "
                                    "grades can be proposed."
                                )
                            }
                        )
                    if proposed.grade_scale_id != host_scale_id:
                        raise serializers.ValidationError(
                            {
                                "proposed_host_grade": (
                                    "Proposed grade must belong to the host "
                                    "institution grade scale."
                                )
                            }
                        )
                if not is_staff:
                    from exchange.models import SUBJECT_GRADE_ELIGIBLE_STATUS_NAMES

                    if status_name not in SUBJECT_GRADE_ELIGIBLE_STATUS_NAMES:
                        raise serializers.ValidationError(
                            {
                                "proposed_host_grade": (
                                    "Host grades can only be proposed when the application "
                                    "is approved, nominated, or completed."
                                )
                            }
                        )
                    if row_status == ApplicationSubjectSelection.GradeStatus.CONFIRMED:
                        raise serializers.ValidationError(
                            {
                                "proposed_host_grade": (
                                    "Confirmed grades cannot be edited. Ask a coordinator "
                                    "to reject them first."
                                )
                            }
                        )

        has_catalog = host_subject is not None
        custom_name = (custom_name or "").strip()
        custom_code = (custom_code or "").strip()
        has_custom = bool(custom_name or custom_code or custom_credits is not None)
        if has_catalog and has_custom:
            raise serializers.ValidationError(
                {
                    "host_subject": (
                        "Choose a catalog subject or a custom host course, not both."
                    )
                }
            )
        if not has_catalog and not custom_name:
            raise serializers.ValidationError(
                {
                    "custom_name": (
                        "Provide a custom course name or select a catalog subject."
                    )
                }
            )
        if has_catalog:
            attrs["custom_code"] = ""
            attrs["custom_name"] = ""
            attrs["custom_credits"] = None
        else:
            attrs["host_subject"] = None
            attrs["custom_name"] = custom_name
            attrs["custom_code"] = custom_code

        if application is not None and host_subject is not None:
            if host_subject.institution_id != application.host_institution_id:
                raise serializers.ValidationError(
                    {
                        "host_subject": (
                            "Host subject must belong to the application's "
                            "host institution."
                        )
                    }
                )
            visible_ids = set(
                visible_host_subjects_queryset(
                    institution_id=application.host_institution_id,
                    school_id=application.host_school_id,
                    academic_program_id=application.host_academic_program_id,
                    include_inactive=is_staff,
                ).values_list("id", flat=True)
            )
            if host_subject.id not in visible_ids and self.instance is None:
                raise serializers.ValidationError(
                    {
                        "host_subject": (
                            "Host subject is not available for this destination."
                        )
                    }
                )
            if not host_subject.is_active and self.instance is None:
                raise serializers.ValidationError(
                    {"host_subject": "This host subject is not active."}
                )
        return attrs

    def create(self, validated_data):
        if validated_data.get("credits") is None:
            subject = validated_data.get("host_subject")
            if subject is not None:
                validated_data["credits"] = subject.credits
            elif validated_data.get("custom_credits") is not None:
                validated_data["credits"] = validated_data["custom_credits"]
        return super().create(validated_data)


class ApplicationSubjectPlanVersionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationSubjectPlanVersion
        fields = (
            "id",
            "application",
            "version_number",
            "created_at",
            "created_by",
            "created_by_name",
            "trigger",
            "payload",
        )
        read_only_fields = fields

    def get_created_by_name(self, obj) -> str | None:
        user = obj.created_by
        if user is None:
            return None
        full = user.get_full_name().strip() if hasattr(user, "get_full_name") else ""
        return full or getattr(user, "username", None) or getattr(user, "email", None)


class ApplicationSerializer(serializers.ModelSerializer):
    status = serializers.SlugRelatedField(slug_field="name", read_only=True)
    submitted_at = serializers.DateTimeField(read_only=True)
    student = serializers.PrimaryKeyRelatedField(read_only=True)
    dynamic_form_submission = serializers.SerializerMethodField()
    dynamic_form_layout = serializers.SerializerMethodField()
    document_checklist = serializers.SerializerMethodField()
    assigned_coordinator_name = serializers.SerializerMethodField()
    effective_coordinator = serializers.SerializerMethodField()
    student_display_name = serializers.SerializerMethodField()
    student_email = serializers.SerializerMethodField()
    program_name = serializers.SerializerMethodField()
    program_start_date = serializers.DateField(
        source="program.start_date", read_only=True
    )
    program_end_date = serializers.DateField(source="program.end_date", read_only=True)
    program_mobility_direction = serializers.CharField(
        source="program.mobility_direction", read_only=True
    )
    host_institution_name = serializers.SerializerMethodField()
    host_institution_country = serializers.SerializerMethodField()
    host_school_name = serializers.SerializerMethodField()
    host_academic_program_name = serializers.SerializerMethodField()
    readiness = serializers.SerializerMethodField()
    scholarship_allocation_score = serializers.SerializerMethodField()
    scholarship_award = serializers.SerializerMethodField()
    eligibility_ruleset_snapshot = serializers.JSONField(
        read_only=True, allow_null=True
    )

    class Meta:
        model = Application
        fields = _APPLICATION_MODEL_FIELDS + (
            "dynamic_form_submission",
            "dynamic_form_layout",
            "document_checklist",
            "readiness",
            "scholarship_allocation_score",
            "scholarship_award",
            "assigned_coordinator_name",
            "effective_coordinator",
            "student_display_name",
            "student_email",
            "program_name",
            "program_start_date",
            "program_end_date",
            "program_mobility_direction",
            "host_institution_name",
            "host_institution_country",
            "host_school_name",
            "host_academic_program_name",
        )

    def get_dynamic_form_submission(self, obj):
        submission = ApplicationService.get_dynamic_form_submission(obj)
        if not submission:
            return None

        return {
            "id": submission.id,
            "form_type": submission.form_type_id,
            "responses": submission.responses,
            "submitted_at": submission.submitted_at,
            "updated_at": submission.updated_at,
        }

    def get_assigned_coordinator_name(self, obj):
        coordinator = obj.assigned_coordinator
        if not coordinator:
            return None
        return coordinator.get_full_name().strip() or coordinator.username

    def get_effective_coordinator(self, obj):
        coordinator = obj.effective_coordinator
        if not coordinator:
            return None
        return {
            "id": coordinator.id,
            "username": coordinator.username,
            "email": coordinator.email,
            "full_name": coordinator.get_full_name().strip() or coordinator.username,
        }

    def get_student_display_name(self, obj):
        s = obj.student
        name = s.get_full_name().strip()
        return name or s.username or s.email

    def get_student_email(self, obj):
        return obj.student.email

    def get_program_name(self, obj):
        return obj.program.name

    def get_host_institution_name(self, obj):
        name = application_host_institution_display(obj)
        return name or None

    def get_host_institution_country(self, obj):
        host = obj.host_institution
        if not host:
            return None
        return host.country or None

    def get_host_school_name(self, obj):
        name = application_host_school_display(obj)
        return name or None

    def get_host_academic_program_name(self, obj):
        name = application_host_academic_program_display(obj)
        return name or None

    def get_readiness(self, obj):
        from exchange.readiness import compute_application_readiness

        view = self.context.get("view")
        for_list = bool(view and getattr(view, "action", None) == "list")
        return compute_application_readiness(
            obj,
            include_dynamic_form=not for_list,
            include_lifecycle=not for_list,
            include_eligibility=not for_list,
        )

    def get_scholarship_allocation_score(self, obj):
        from core.feature_settings import scholarships_enabled

        if not scholarships_enabled():
            return None
        request = self.context.get("request")
        view = self.context.get("view")
        if not request or not request.user.is_authenticated:
            return None
        user = request.user
        if view and getattr(view, "action", None) == "list":
            return None
        is_staff = hasattr(user, "has_any_role") and user.has_any_role(
            ["coordinator", "admin"]
        )
        is_owner = user.pk == obj.student_id
        if not is_staff and not is_owner:
            return None
        from exchange.scholarship_scoring import (
            STUDENT_SCHOLARSHIP_DISCLAIMER,
            compute_scholarship_allocation_score,
        )

        payload = compute_scholarship_allocation_score(obj)
        if is_owner and not is_staff:
            return {**payload, "disclaimer": STUDENT_SCHOLARSHIP_DISCLAIMER}
        return payload

    def get_scholarship_award(self, obj):
        from core.feature_settings import scholarships_enabled

        if not scholarships_enabled():
            return None
        request = self.context.get("request")
        view = self.context.get("view")
        if not request or not request.user.is_authenticated:
            return None
        if view and getattr(view, "action", None) == "list":
            return None
        user = request.user
        is_staff = hasattr(user, "has_any_role") and user.has_any_role(
            ["coordinator", "admin"]
        )
        is_owner = user.pk == obj.student_id
        if not is_staff and not is_owner:
            return None
        award = getattr(obj, "scholarship_award", None)
        if award is None:
            return None
        from exchange.scholarship_awards import serialize_award

        return serialize_award(award)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        from core.feature_settings import scholarships_enabled

        if not scholarships_enabled():
            data.pop("scholarship_allocation_score", None)
            data.pop("scholarship_award", None)
        return data

    def get_dynamic_form_layout(self, obj):
        from documents.services import DocumentService

        ft = obj.program.application_form
        if not ft:
            return {
                "multi_step": False,
                "steps": [],
                "current_step": obj.dynamic_form_current_step,
                "current_step_documents": None,
            }
        steps = DocumentService.enrich_form_steps_for_program(ft, obj.program)
        current_step_documents = None
        if ft.is_multi_step():
            current_key = obj.dynamic_form_current_step
            eff_ids = []
            if current_key:
                for s in ft.get_multi_step_layout():
                    if str(s.get("key")) == str(current_key):
                        eff_ids = DocumentService.intersect_program_required_document_type_ids(
                            obj.program, s.get("required_document_type_ids") or []
                        )
                        break
            if eff_ids:
                full = DocumentService.build_application_document_checklist(obj)
                sub_items = [
                    it for it in full["items"] if it["document_type_id"] in eff_ids
                ]
                current_step_documents = {
                    "step_key": str(current_key) if current_key else None,
                    "complete": all(it["status"] == "approved" for it in sub_items),
                    "items": sub_items,
                }
            else:
                current_step_documents = {
                    "step_key": str(current_key) if current_key else None,
                    "complete": True,
                    "items": [],
                }
        return {
            "multi_step": ft.is_multi_step(),
            "steps": steps,
            "current_step": obj.dynamic_form_current_step,
            "current_step_documents": current_step_documents,
        }

    def get_document_checklist(self, obj):
        view = self.context.get("view")
        if view and getattr(view, "action", None) == "list":
            return None
        from documents.services import DocumentService

        return DocumentService.build_application_document_checklist(obj)

    def _get_dynamic_form_data(self):
        request = self.context.get("request")
        if not request:
            return {}

        data = {
            key: value for key, value in request.data.items() if key.startswith("df_")
        }
        if "dynamic_form_current_step" in request.data:
            data["dynamic_form_current_step"] = request.data.get(
                "dynamic_form_current_step"
            )
        return data

    def _process_dynamic_form_submission(self, application, user, dynamic_form_data):
        if not dynamic_form_data:
            return None

        try:
            return ApplicationService.process_dynamic_form_submission(
                application=application,
                form_data=dynamic_form_data,
                user=user,
            )
        except DjangoValidationError as exc:
            messages = exc.messages if hasattr(exc, "messages") else [str(exc)]
            raise serializers.ValidationError({"dynamic_form": messages})

    def validate(self, data):
        # For create operations, get student from request context
        # For update operations, student is already set on the instance
        request = self.context.get("request")
        actor = request.user if request else None
        student = self.instance.student if self.instance else (actor if actor else None)
        program = data.get("program")
        if self.instance is not None and program is None:
            program = self.instance.program

        if not self.instance and program:
            try:
                ApplicationService.check_application_window(program)
            except ValueError as e:
                raise serializers.ValidationError({"program": str(e)})

        # Eligibility is enforced on submit (ApplicationService.submit_application).
        # Drafts may be created or edited while the student updates their profile or explores programs.
        # Staff status/review PATCHes must not re-run the student eligibility engine.
        is_staff_actor = bool(
            actor
            and getattr(actor, "is_authenticated", False)
            and hasattr(actor, "has_any_role")
            and actor.has_any_role(["coordinator", "admin"])
        )
        if (
            not is_staff_actor
            and actor
            and program
            and hasattr(actor, "has_role")
            and actor.has_role("student")
        ):
            is_draft = self.instance is None or self.instance.status.name == "draft"
            if not is_draft:
                try:
                    elig_user = student or actor
                    ApplicationService.check_eligibility(
                        elig_user,
                        program,
                        application=self.instance,
                    )
                except ValueError as e:
                    raise serializers.ValidationError(
                        {
                            "program": str(e)
                            .replace("Eligibility requirements not met:\n- ", "")
                            .split("\n- ")
                        }
                        if "\n- " in str(e)
                        else {"program": str(e)}
                    )
            if not ApplicationService.can_submit_application(
                actor, program, exclude_application=self.instance
            ):
                raise serializers.ValidationError(
                    {"program": "Active application already exists for this program."}
                )

        # Free-text host names: model fields, legacy write keys, or *_name aliases.
        initial = self.initial_data if isinstance(self.initial_data, dict) else {}

        def _name_from(keys):
            for key in keys:
                if key in data and data.get(key) is not None:
                    return str(data.get(key) or "").strip()
                if key in initial and initial.get(key) is not None:
                    return str(initial.get(key) or "").strip()
            return ""

        # Prefer model text fields; accept legacy host_*_name write keys from the form.
        institution_name = _name_from(("host_institution_text",))
        school_name = _name_from(("host_school_text", "host_school_name"))
        academic_name = _name_from(
            ("host_academic_program_text", "host_academic_program_name")
        )
        # Drop legacy write aliases that are not model fields.
        data.pop("host_school_name", None)
        data.pop("host_academic_program_name", None)

        mode = program_host_destination_mode(program)
        store_free_text = mode in (
            Program.HostDestinationMode.FREE_TEXT,
            Program.HostDestinationMode.EITHER,
        )
        # Catalog mode: resolve typed school/program names into catalog rows
        # (preserves empty-child free-text behavior). Free-text / either modes
        # persist names on Application text fields instead.
        if school_name or academic_name or institution_name:
            if store_free_text:
                if institution_name or "host_institution_text" in initial:
                    data["host_institution_text"] = institution_name
                if (
                    school_name
                    or "host_school_text" in initial
                    or "host_school_name" in initial
                ):
                    data["host_school_text"] = school_name
                if (
                    academic_name
                    or "host_academic_program_text" in initial
                    or "host_academic_program_name" in initial
                ):
                    data["host_academic_program_text"] = academic_name
                # When typing free-text for a level, clear the catalog FK for that level.
                if institution_name and not data.get("host_institution"):
                    data["host_institution"] = None
                if school_name and not data.get("host_school"):
                    data["host_school"] = None
                if academic_name and not data.get("host_academic_program"):
                    data["host_academic_program"] = None
            else:
                institution = data.get("host_institution")
                if institution is None and self.instance is not None:
                    institution = self.instance.host_institution
                school = data.get("host_school")
                if (
                    school is None
                    and "host_school" not in data
                    and self.instance is not None
                ):
                    school = self.instance.host_school
                resolved_school, resolved_academic, name_errors = (
                    resolve_host_destination_names(
                        institution=institution,
                        school=school,
                        school_name=school_name,
                        academic_program_name=academic_name,
                        create_catalog_rows=True,
                    )
                )
                if name_errors:
                    raise serializers.ValidationError(name_errors)
                if school_name:
                    data["host_school"] = resolved_school
                    data["host_school_text"] = ""
                if academic_name:
                    data["host_academic_program"] = resolved_academic
                    data["host_academic_program_text"] = ""

        # Cascade-validate host destination when any host field is present / being set.
        host_keys = (
            "host_institution",
            "host_school",
            "host_academic_program",
            "host_institution_text",
            "host_school_text",
            "host_academic_program_text",
        )
        if any(k in data for k in host_keys) or any(
            (
                getattr(self.instance, f"{k}_id", None)
                if k in ("host_institution", "host_school", "host_academic_program")
                else (getattr(self.instance, k, None) or "").strip()
            )
            for k in host_keys
            if self.instance
        ):

            class _HostProbe:
                pass

            probe = _HostProbe()
            probe.program_id = (
                program.id
                if program is not None
                else (self.instance.program_id if self.instance else None)
            )
            probe.program = program or (
                self.instance.program if self.instance else None
            )
            for key in (
                "host_institution",
                "host_school",
                "host_academic_program",
            ):
                if key in data:
                    setattr(probe, key, data[key])
                    setattr(
                        probe,
                        f"{key}_id",
                        getattr(data[key], "id", None) if data[key] else None,
                    )
                elif self.instance is not None:
                    setattr(probe, key, getattr(self.instance, key))
                    setattr(probe, f"{key}_id", getattr(self.instance, f"{key}_id"))
                else:
                    setattr(probe, key, None)
                    setattr(probe, f"{key}_id", None)
            for text_key in (
                "host_institution_text",
                "host_school_text",
                "host_academic_program_text",
            ):
                if text_key in data:
                    setattr(probe, text_key, data[text_key] or "")
                elif self.instance is not None:
                    setattr(probe, text_key, getattr(self.instance, text_key) or "")
                else:
                    setattr(probe, text_key, "")

            host_errors = validate_application_host_destination(
                probe, require_complete=False
            )
            if host_errors:
                raise serializers.ValidationError(host_errors)

        from exchange.lifecycle_requirements import (
            SOURCE_APPLICATION,
            application_field_satisfied,
            is_due,
            is_student_only_actor,
        )

        if is_student_only_actor(actor) and self.instance and program:
            from exchange.models import ProgramFieldRequirement

            status_name = self.instance.status.name if self.instance.status else ""
            field_errors = {}
            probe = self.instance
            if any(
                k in data
                for k in (
                    "host_institution",
                    "host_school",
                    "host_academic_program",
                    "host_institution_text",
                    "host_school_text",
                    "host_academic_program_text",
                )
            ):

                class _DueProbe:
                    pass

                probe = _DueProbe()
                probe.program_id = self.instance.program_id
                probe.program = self.instance.program
                for key in (
                    "host_institution",
                    "host_school",
                    "host_academic_program",
                ):
                    if key in data:
                        setattr(probe, key, data[key])
                        setattr(
                            probe,
                            f"{key}_id",
                            getattr(data[key], "id", None) if data[key] else None,
                        )
                    else:
                        setattr(probe, key, getattr(self.instance, key))
                        setattr(
                            probe,
                            f"{key}_id",
                            getattr(self.instance, f"{key}_id"),
                        )
                for text_key in (
                    "host_institution_text",
                    "host_school_text",
                    "host_academic_program_text",
                ):
                    if text_key in data:
                        setattr(probe, text_key, data[text_key] or "")
                    else:
                        setattr(
                            probe,
                            text_key,
                            getattr(self.instance, text_key) or "",
                        )
            for row in ProgramFieldRequirement.objects.filter(
                program=program, source=SOURCE_APPLICATION
            ).select_related("required_from_status"):
                req_from = (
                    row.required_from_status.name
                    if row.required_from_status_id
                    else None
                )
                if not is_due(req_from, status_name):
                    continue
                if not application_field_satisfied(probe, row.field_key):
                    field_errors[row.field_key] = (
                        "This field is required at the current application status."
                    )
            if field_errors:
                raise serializers.ValidationError(field_errors)

        return data

    def validate_assigned_coordinator(self, value):
        if value and not value.has_role("coordinator"):
            raise serializers.ValidationError(
                "Assigned coordinator must have the coordinator role."
            )
        return value

    def _request_can_manage_assignments(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and (user.has_role("admin") or user.has_role("coordinator")))

    def create(self, validated_data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data["student"] = request.user

        if not self._request_can_manage_assignments():
            validated_data.pop("assigned_coordinator", None)

        # Set default status to 'draft' if not provided
        if "status" not in validated_data:
            validated_data["status"] = ApplicationStatus.objects.get(name="draft")

        dynamic_form_data = self._get_dynamic_form_data()
        semester_override = validated_data.get("semester_at_apply")

        with transaction.atomic():
            application = super().create(validated_data)

            ApplicationService.capture_eligibility_snapshot(
                application, semester_override=semester_override
            )

            if not application.assigned_coordinator_id:
                default_coordinator = ApplicationService.get_default_coordinator(
                    application.program
                )
                if default_coordinator:
                    application.assigned_coordinator = default_coordinator
                    application.save(update_fields=["assigned_coordinator"])

            if request and dynamic_form_data:
                self._process_dynamic_form_submission(
                    application=application,
                    user=request.user,
                    dynamic_form_data=dynamic_form_data,
                )

            # Initialize runtime workflow instance when configured on the program.
            if getattr(application.program, "workflow_version_id", None):
                try:
                    from workflows.runtime import WorkflowRuntimeService

                    WorkflowRuntimeService.ensure_instance(
                        application, user=request.user if request else None
                    )
                except Exception:
                    # Keep application creation resilient; workflow enforcement happens on actions.
                    pass

        return application

    def update(self, instance, validated_data):
        request = self.context.get("request")
        user = request.user if request else None
        new_status_name = request.data.get("status") if request else None

        if not self._request_can_manage_assignments():
            validated_data.pop("assigned_coordinator", None)

        dynamic_form_data = self._get_dynamic_form_data()

        with transaction.atomic():
            if new_status_name and new_status_name != instance.status.name:
                # Only allow status transition via service
                try:
                    ApplicationService.transition_status(
                        instance, user, new_status_name
                    )
                    instance.refresh_from_db()
                except ValueError as e:
                    raise serializers.ValidationError(str(e))
                # Remove status from validated_data to avoid double update
                validated_data.pop("status", None)

            result = super().update(instance, validated_data)

            if request and dynamic_form_data:
                self._process_dynamic_form_submission(
                    application=instance,
                    user=request.user,
                    dynamic_form_data=dynamic_form_data,
                )

        return result


class ApplicationListSerializer(ApplicationSerializer):
    """Slim list payload: omit per-row form layout, submissions, and scholarship."""

    class Meta(ApplicationSerializer.Meta):
        fields = (
            "id",
            "status",
            "created_at",
            "submitted_at",
            "withdrawn",
            "program",
            "student",
            "host_institution",
            "assigned_coordinator",
            "assigned_coordinator_name",
            "student_display_name",
            "student_email",
            "program_name",
            "program_start_date",
            "program_end_date",
            "program_mobility_direction",
            "host_institution_name",
            "host_institution_country",
            "host_school_name",
            "host_academic_program_name",
            "host_institution_text",
            "host_school_text",
            "host_academic_program_text",
            "readiness",
        )

    def to_representation(self, instance):
        # Skip ApplicationSerializer.to_representation scholarship gating —
        # list fields omit scholarship and that path hit InstitutionFeatureSettings
        # once per row (N+1).
        return super(ApplicationSerializer, self).to_representation(instance)


_WORKFLOW_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class ApplicationStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationStatus
        fields = "__all__"

    def validate_name(self, value):
        name = (value or "").strip()
        if not _WORKFLOW_SLUG_RE.match(name):
            raise serializers.ValidationError(
                "Use a lowercase slug starting with a letter "
                "(letters, numbers, and underscores only)."
            )
        return name


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.PrimaryKeyRelatedField(read_only=True)
    author_name = serializers.SerializerMethodField()
    author_role = serializers.CharField(source="author.role", read_only=True)

    def validate_text(self, value):
        """Sanitize comment text to prevent XSS attacks."""
        import re

        # Remove script tags and other dangerous HTML
        value = re.sub(
            r"<script[^>]*>.*?</script>", "", value, flags=re.IGNORECASE | re.DOTALL
        )
        value = re.sub(
            r"<iframe[^>]*>.*?</iframe>", "", value, flags=re.IGNORECASE | re.DOTALL
        )
        value = re.sub(
            r'on\w+\s*=\s*["\'][^"\']*["\']', "", value, flags=re.IGNORECASE
        )  # Remove event handlers
        return value

    def validate_application(self, application):
        """Students may only comment on their own applications."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            raise serializers.ValidationError("Authentication required.")
        if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
            return application
        if hasattr(user, "has_any_role") and user.has_any_role(
            ["coordinator", "admin"]
        ):
            return application
        if application.student_id != user.id:
            raise serializers.ValidationError(
                "You can only comment on your own applications."
            )
        return application

    def get_author_name(self, obj):
        full_name = obj.author.get_full_name().strip()
        return full_name or obj.author.username or obj.author.email

    class Meta:
        model = Comment
        fields = "__all__"


class TimelineEventSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = TimelineEvent
        fields = _TIMELINE_EVENT_FIELDS

    def get_created_by_name(self, obj):
        user = obj.created_by
        if not user:
            return None
        name = user.get_full_name().strip()
        return name or user.username or user.email


class SavedSearchSerializer(serializers.ModelSerializer):
    """Serializer for SavedSearch model."""

    user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = SavedSearch
        fields = "__all__"

    def create(self, validated_data):
        """Set user from request context."""
        request = self.context.get("request")
        if request and request.user:
            validated_data["user"] = request.user
        return super().create(validated_data)


class ExchangeAgreementSerializer(serializers.ModelSerializer):
    programs = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Program.objects.all(), required=False
    )
    renewal_draft_successor_id = serializers.SerializerMethodField(read_only=True)
    partner_contacts = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = ExchangeAgreement
        fields = "__all__"

    def get_renewal_draft_successor_id(self, obj):
        prefetched = getattr(obj, "_draft_renewal_successors", None)
        if prefetched is not None:
            return str(prefetched[0].id) if prefetched else None
        sid = (
            obj.renewal_successors.filter(status=ExchangeAgreement.Status.DRAFT)
            .values_list("id", flat=True)
            .first()
        )
        return str(sid) if sid else None

    def get_partner_contacts(self, obj):
        contacts = getattr(obj, "partner_contacts", None)
        if contacts is None:
            return []
        if "viewer_is_agreement_staff" in self.context:
            staff = bool(self.context["viewer_is_agreement_staff"])
        else:
            request = self.context.get("request")
            user = getattr(request, "user", None)
            staff = bool(
                user
                and user.is_authenticated
                and (
                    getattr(user, "is_staff", False)
                    or getattr(user, "is_superuser", False)
                    or (
                        hasattr(user, "has_any_role")
                        and user.has_any_role(["coordinator", "admin"])
                    )
                )
            )
        if not staff:
            return []
        # Prefer prefetch cache: ``.select_related().all()`` would re-query per row.
        qs = list(obj.partner_contacts.all())
        return PartnerContactSerializer(qs, many=True).data

    def create(self, validated_data):
        programs = validated_data.pop("programs", None)
        instance = ExchangeAgreement.objects.create(**validated_data)
        if programs is not None:
            instance.programs.set(programs)
        return instance

    def update(self, instance, validated_data):
        programs = validated_data.pop("programs", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if programs is not None:
            instance.programs.set(programs)
        return instance


class PartnerContactSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.SerializerMethodField()
    agreement_title = serializers.CharField(source="agreement.title", read_only=True)

    class Meta:
        model = PartnerContact
        fields = (
            "id",
            "user",
            "user_email",
            "user_name",
            "agreement",
            "agreement_title",
            "title",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_user_name(self, obj):
        u = obj.user
        return u.get_full_name().strip() or u.username

    def validate_user(self, user):
        if not getattr(user, "has_role", None) or not user.has_role("partner"):
            raise serializers.ValidationError("User must have the partner role.")
        return user


class NominationCycleSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    opens_at = serializers.DateField(required=False, allow_null=True)
    closes_at = serializers.DateField(required=False, allow_null=True)
    seat_quota = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    is_active = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        opens = attrs.get("opens_at")
        closes = attrs.get("closes_at")
        if opens and closes and closes < opens:
            raise serializers.ValidationError(
                {"closes_at": "closes_at must be on or after opens_at."}
            )
        return attrs


class NominationPartnerAllocationSerializer(serializers.Serializer):
    agreement_id = serializers.UUIDField()
    seat_quota = serializers.IntegerField(min_value=0)


class PartnerApplicationSerializer(serializers.ModelSerializer):
    """Limited applicant payload for partner-institution users."""

    program_name = serializers.CharField(source="program.name", read_only=True)
    status_name = serializers.CharField(source="status.name", read_only=True)
    student_display_name = serializers.SerializerMethodField()
    document_checklist = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = (
            "id",
            "program",
            "program_name",
            "status",
            "status_name",
            "submitted_at",
            "withdrawn",
            "student_display_name",
            "document_checklist",
            "nomination_rank",
            "partner_nomination_acknowledged_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_student_display_name(self, obj):
        s = obj.student
        first = (s.first_name or "").strip() or (s.username or "")
        last = (s.last_name or "").strip()
        initial = f"{last[0]}." if last else ""
        return f"{first} {initial}".strip()

    def get_document_checklist(self, obj):
        from documents.services import DocumentService

        full = DocumentService.build_application_document_checklist(obj)
        items = [
            {
                "name": it.get("name"),
                "status": it.get("status"),
                "required": bool(it.get("is_required", True)),
                "due_now": bool(it.get("due_now")),
            }
            for it in (full.get("items") or [])
        ]
        return {
            "complete": full.get("complete"),
            "required_count": full.get("required_count"),
            "approved_count": full.get("approved_count"),
            "items": items,
        }


def _author_display_name(user):
    name = user.get_full_name().strip()
    if name:
        return name
    if hasattr(user, "has_role") and user.has_role("partner"):
        return "Partner"
    if hasattr(user, "has_any_role") and user.has_any_role(["coordinator", "admin"]):
        return "Coordinator"
    return user.username or "User"


class PartnerCommentSerializer(serializers.ModelSerializer):
    """Public comment payload for partner-institution threads (no emails)."""

    author_display_name = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = (
            "id",
            "text",
            "created_at",
            "author_display_name",
        )
        read_only_fields = fields

    def get_author_display_name(self, obj):
        return _author_display_name(obj.author)


class AgreementCommentSerializer(serializers.ModelSerializer):
    """Staff/partner payload for agreement comment threads."""

    author_display_name = serializers.SerializerMethodField()

    class Meta:
        model = AgreementComment
        fields = (
            "id",
            "text",
            "created_at",
            "author_display_name",
            "is_private",
        )
        read_only_fields = fields

    def get_author_display_name(self, obj):
        return _author_display_name(obj.author)


class PartnerAgreementCommentSerializer(AgreementCommentSerializer):
    class Meta(AgreementCommentSerializer.Meta):
        fields = (
            "id",
            "text",
            "created_at",
            "author_display_name",
        )


class EligibilityRuleOutcomeSchemaSerializer(serializers.Serializer):
    """OpenAPI shape for one row in ``GET .../check_eligibility/`` ``rules`` (``schema_version`` 4+)."""

    id = serializers.CharField()
    passed = serializers.BooleanField()
    skipped = serializers.BooleanField()
    message = serializers.CharField(required=False, allow_blank=True)
    message_key = serializers.CharField(required=False, allow_blank=True)
    message_params = serializers.DictField(required=False)


class ProgramEligibilitySnapshotSerializer(serializers.Serializer):
    """Program fields included when the user is not eligible (preview context)."""

    name = serializers.CharField()
    min_gpa = serializers.FloatField(allow_null=True)
    required_language = serializers.CharField(allow_null=True, allow_blank=True)
    min_language_level = serializers.CharField(allow_null=True, allow_blank=True)
    min_age = serializers.IntegerField(allow_null=True)
    max_age = serializers.IntegerField(allow_null=True)


class EligibilityRuleSetSnapshotSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    schema_version = serializers.IntegerField()
    content_revision = serializers.IntegerField(required=False)
    frozen = serializers.BooleanField(required=False)


class ProgramCheckEligibilityResponseSerializer(serializers.Serializer):
    """Response for ``GET /api/programs/{id}/check_eligibility/`` (always HTTP 200 for rule outcome)."""

    eligible = serializers.BooleanField()
    message = serializers.CharField()
    checks_passed = serializers.ListField(
        child=serializers.CharField(allow_null=True),
        required=False,
    )
    rules = EligibilityRuleOutcomeSchemaSerializer(many=True)
    schema_version = serializers.IntegerField()
    program = ProgramEligibilitySnapshotSerializer(required=False, allow_null=True)
    application_context = serializers.DictField(required=False)
    ruleset = EligibilityRuleSetSnapshotSerializer(required=False, allow_null=True)
    using_ruleset = serializers.BooleanField(required=False)


class CalendarEventSerializer(serializers.Serializer):
    """Serializer for calendar events in FullCalendar format."""

    id = serializers.CharField()
    title = serializers.CharField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField(required=False, allow_null=True)
    url = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    spa_path = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    className = serializers.CharField(required=False, allow_null=True)
    backgroundColor = serializers.CharField(required=False, allow_null=True)
    borderColor = serializers.CharField(required=False, allow_null=True)
    allDay = serializers.BooleanField(default=False)
    source = serializers.CharField(required=False, allow_null=True, allow_blank=True)
