"""Regression: document PATCH must not reassign ownership; comment writes are author-scoped."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from documents.models import Document, DocumentComment, DocumentType
from tests.utils import TestUtils


@pytest.mark.django_db
class TestDocumentApplicationReassignAcl:
    def setup_method(self):
        self.student_a = TestUtils.create_test_user(
            username="doc_acl_a",
            email="doc_acl_a@example.com",
            role="student",
        )
        self.student_b = TestUtils.create_test_user(
            username="doc_acl_b",
            email="doc_acl_b@example.com",
            role="student",
        )
        self.app_a = TestUtils.create_test_application(student=self.student_a)
        self.app_b = TestUtils.create_test_application(student=self.student_b)
        self.doc_type, _ = DocumentType.objects.get_or_create(name="acl_passport")
        self.document = Document.objects.create(
            application=self.app_a,
            type=self.doc_type,
            uploaded_by=self.student_a,
            file=SimpleUploadedFile(
                "sample.pdf", b"%PDF-1.4", content_type="application/pdf"
            ),
        )
        self.client = APIClient()

    def test_student_cannot_reassign_document_to_other_application(self):
        self.client.force_authenticate(user=self.student_a)
        response = self.client.patch(
            f"/api/documents/{self.document.id}/",
            {"application": str(self.app_b.id)},
            format="json",
        )
        self.document.refresh_from_db()
        # Ownership fields are stripped on update; PATCH succeeds without moving the doc.
        assert response.status_code == 200
        assert self.document.application_id == self.app_a.id

    def test_student_cannot_change_document_type_via_patch(self):
        other_type, _ = DocumentType.objects.get_or_create(name="acl_transcript")
        self.client.force_authenticate(user=self.student_a)
        response = self.client.patch(
            f"/api/documents/{self.document.id}/",
            {"type": str(other_type.id)},
            format="json",
        )
        self.document.refresh_from_db()
        # Type is immutable after upload; PATCH succeeds without changing it.
        assert response.status_code == 200
        assert self.document.type_id == self.doc_type.id


@pytest.mark.django_db
class TestDocumentCommentWriteAcl:
    def setup_method(self):
        self.student = TestUtils.create_test_user(
            username="doc_cmt_student",
            email="doc_cmt_student@example.com",
            role="student",
        )
        self.coordinator = TestUtils.create_test_user(
            username="doc_cmt_coord",
            email="doc_cmt_coord@example.com",
            role="coordinator",
        )
        self.application = TestUtils.create_test_application(student=self.student)
        doc_type, _ = DocumentType.objects.get_or_create(name="acl_comment_doc")
        self.document = Document.objects.create(
            application=self.application,
            type=doc_type,
            uploaded_by=self.student,
            file=SimpleUploadedFile(
                "sample.pdf", b"%PDF-1.4", content_type="application/pdf"
            ),
        )
        self.staff_comment = DocumentComment.objects.create(
            document=self.document,
            author=self.coordinator,
            text="staff feedback",
            is_private=False,
        )
        self.student_comment = DocumentComment.objects.create(
            document=self.document,
            author=self.student,
            text="student note",
            is_private=False,
        )
        self.client = APIClient()

    def test_student_cannot_edit_staff_comment(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.patch(
            f"/api/document-comments/{self.staff_comment.id}/",
            {"text": "tampered"},
            format="json",
        )
        assert response.status_code == 403
        self.staff_comment.refresh_from_db()
        assert self.staff_comment.text == "staff feedback"

    def test_student_cannot_delete_staff_comment(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.delete(
            f"/api/document-comments/{self.staff_comment.id}/"
        )
        assert response.status_code == 403
        assert DocumentComment.objects.filter(pk=self.staff_comment.pk).exists()

    def test_student_can_edit_own_comment(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.patch(
            f"/api/document-comments/{self.student_comment.id}/",
            {"text": "updated note"},
            format="json",
        )
        assert response.status_code == 200
        self.student_comment.refresh_from_db()
        assert self.student_comment.text == "updated note"

    def test_coordinator_can_edit_staff_comment(self):
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.patch(
            f"/api/document-comments/{self.staff_comment.id}/",
            {"text": "revised staff feedback"},
            format="json",
        )
        assert response.status_code == 200
        self.staff_comment.refresh_from_db()
        assert self.staff_comment.text == "revised staff feedback"
