# -*- coding: utf-8 -*-
import io

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory

from form_filler import bulk_upload
from form_filler.views import FormFillerBulkUploadView


class BulkUploadParseTests(SimpleTestCase):
    def test_maps_varied_first_name_headers(self):
        for header in ("First name", "First_name", "FIRSTNAME", "fname", "Given Name"):
            mapping = bulk_upload.map_headers([header, "DOB", "Phone"])
            self.assertEqual(mapping.get("first_name"), 0, header)
            self.assertEqual(mapping.get("date_of_birth"), 1, header)
            self.assertEqual(mapping.get("phone"), 2, header)

    def test_maps_varied_dob_headers(self):
        for header in ("DOB", "Date of Birth", "Birth_Date", "Birthday"):
            mapping = bulk_upload.map_headers(["First_name", header, "Phone"])
            self.assertEqual(mapping.get("date_of_birth"), 1, header)

    def test_parses_csv_with_mixed_headers(self):
        csv_text = (
            "First_name,Last Name,DOB,Mobile Number\n"
            "Maya,Guide,01/15/1955,2065550100\n"
            "Alex,,1958-03-22,2065550199\n"
        )
        parsed = bulk_upload.parse_upload(
            "patients.csv", csv_text.encode("utf-8")
        )
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["valid_count"], 2)
        self.assertEqual(parsed["rows"][0]["first_name"], "Maya")
        self.assertEqual(parsed["rows"][0]["last_name"], "Guide")
        self.assertEqual(parsed["rows"][0]["date_of_birth"], "1955-01-15")
        self.assertTrue(parsed["rows"][0]["phone"].endswith("2065550100"))
        self.assertEqual(parsed["rows"][1]["first_name"], "Alex")
        self.assertEqual(parsed["rows"][1]["last_name"], "")
        self.assertEqual(parsed["rows"][1]["date_of_birth"], "1958-03-22")

    def test_parses_full_name_column(self):
        csv_text = "Patient Name,Date of Birth,Phone\nMurali Krishnan,1948-07-04,2065550111\n"
        parsed = bulk_upload.parse_upload("people.csv", csv_text.encode("utf-8"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["rows"][0]["first_name"], "Murali")
        self.assertEqual(parsed["rows"][0]["last_name"], "Krishnan")
        self.assertEqual(parsed["rows"][0]["date_of_birth"], "1948-07-04")

    def test_rejects_missing_phone_header(self):
        csv_text = "First name,Last name,DOB\nMaya,Guide,1955-01-15\n"
        parsed = bulk_upload.parse_upload("bad.csv", csv_text.encode("utf-8"))
        self.assertFalse(parsed["ok"])
        self.assertIn("phone", parsed["error"].lower())

    def test_rejects_missing_dob_header(self):
        csv_text = "First_name,phone\nMaya,2065550100\n"
        parsed = bulk_upload.parse_upload("nodob.csv", csv_text.encode("utf-8"))
        self.assertFalse(parsed["ok"])
        self.assertIn("date of birth", parsed["error"].lower())

    def test_marks_invalid_phone_rows(self):
        csv_text = "first name,dob,phone\nMaya,1955-01-15,123\n"
        parsed = bulk_upload.parse_upload("badphone.csv", csv_text.encode("utf-8"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["valid_count"], 0)
        self.assertIn("invalid_phone", parsed["rows"][0]["errors"])

    def test_marks_missing_dob_rows(self):
        csv_text = "first name,dob,phone\nMaya,,2065550100\n"
        parsed = bulk_upload.parse_upload("emptydob.csv", csv_text.encode("utf-8"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["valid_count"], 0)
        self.assertIn("missing_dob", parsed["rows"][0]["errors"])

    def test_ignores_extra_columns(self):
        csv_text = (
            "Employee ID,First_name,Notes,DOB,City,Mobile Number,Email\n"
            "E1,Maya,VIP,1955-01-15,Seattle,2065550101,m@example.com\n"
        )
        parsed = bulk_upload.parse_upload("extra.csv", csv_text.encode("utf-8"))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["mapped_fields"]["first_name"], 1)
        self.assertEqual(parsed["mapped_fields"]["date_of_birth"], 3)
        self.assertEqual(parsed["mapped_fields"]["phone"], 5)
        self.assertEqual(parsed["rows"][0]["date_of_birth"], "1955-01-15")


class BulkUploadApiTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    @override_settings(ROOT_URLCONF="config.urls")
    def test_api_accepts_csv_upload(self):
        csv_text = "First_name,DOB,phone_number\nSneha,1960-05-01,2065550122\n"
        upload = io.BytesIO(csv_text.encode("utf-8"))
        upload.name = "sheet.csv"
        request = self.factory.post(
            "/api/form-filler/bulk-upload/",
            {"file": upload},
            format="multipart",
        )
        response = FormFillerBulkUploadView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "success")
        self.assertEqual(response.data["result"]["valid_count"], 1)
        self.assertEqual(
            response.data["result"]["rows"][0]["first_name"], "Sneha"
        )
        self.assertEqual(
            response.data["result"]["rows"][0]["date_of_birth"], "1960-05-01"
        )
