# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

import csv
from datetime import date
from io import BytesIO, StringIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve, reverse
from openpyxl import Workbook, load_workbook

from .models import (
    AntibioticEntry, BreakpointsTable, City, ClinicData, Clinic_Pers_Other,
    Clinic_Staff_Details, Egasp_Data, Province, SpecimenTypeModel,
)
from .utils import clean_date

# Create your tests here.


class CleanDateTests(TestCase):
    def test_clean_date_accepts_month_day_year_import_format(self):
        self.assertEqual(clean_date("10/23/2026"), date(2026, 10, 23))


class SidenavActiveStateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="navigation-admin", password="password"
        )
        self.request_factory = RequestFactory()

    def test_each_sidenav_page_link_is_highlighted_on_its_page(self):
        route_names = (
            "home",
            "crf_data",
            "show_data",
            "monthly_report",
            "add_breakpoints",
            "add_dropdown",
            "add_specimen",
            "add_contact",
            "add_clin_pers",
            "add_location",
        )

        for route_name in route_names:
            with self.subTest(route_name=route_name):
                url = reverse(route_name)
                request = self.request_factory.get(url)
                request.user = self.user
                request.resolver_match = resolve(url)
                rendered = render_to_string(
                    "includes/sidenav.html", request=request
                )

                self.assertIn(
                    f'class="nav-link active" href="{url}"', rendered
                )


class SettingsListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="settings-admin", is_staff=True)
        province = Province.objects.create(provincename="Example Province")
        for index in range(20):
            name = f"Example {index:02}"
            BreakpointsTable.objects.create(Antibiotic=name, Whonet_Abx=name)
            ClinicData.objects.create(ClinicName=name)
            SpecimenTypeModel.objects.create(Specimen_name=name)
            Clinic_Staff_Details.objects.create(ClinStaff_Name=name, ClinStaff_Designation=name)
            Clinic_Pers_Other.objects.create(Pers_Name=name, Pers_Designation=name)
            City.objects.create(cityname=name, province=province)

    def setUp(self):
        self.client.force_login(self.user)

    def test_each_settings_list_searches_and_sorts_before_pagination(self):
        cases = (
            ("breakpoints_view", "Antibiotic"),
            ("clinic_view", "ClinicName"),
            ("specimen_list", "Specimen_name"),
            ("contact_view", "ClinStaff_Designation"),
            ("view_clin_pers", "Pers_Designation"),
            ("view_locations", "location_city"),
        )
        for route, field in cases:
            with self.subTest(route=route):
                url = reverse(route)
                response = self.client.get(url)
                self.assertEqual(response.context["page_obj"].paginator.per_page, 15)
                self.assertContains(response, f"sort={field}")
                response = self.client.get(url, {"q": " example 19 "})
                self.assertEqual(response.context["page_obj"].paginator.count, 1)
                self.assertContains(response, "Example 19")
                response = self.client.get(url, {
                    "q": "Example", "sort": field, "order": "desc", "page_size": 10,
                })
                page = response.context["page_obj"]
                self.assertEqual([getattr(row, field) for row in page],
                                 [f"Example {index:02}" for index in range(19, 9, -1)])
                self.assertContains(response, 'aria-sort="descending"', count=1)
                self.assertContains(response, f"q=Example&amp;page_size=10&amp;sort={field}&amp;order=desc&amp;page=2")
                response = self.client.get(url, {
                    "q": "Example", "sort": field, "order": "desc", "page_size": 10, "page": 2,
                })
                self.assertEqual(getattr(response.context["page_obj"][0], field), "Example 09")

    def test_invalid_sort_and_page_size_use_defaults(self):
        response = self.client.get(reverse("specimen_list"), {"sort": "invalid", "page_size": 0})
        self.assertEqual(response.context["page_obj"].paginator.per_page, 15)
        self.assertEqual(response.context["page_obj"][0].Specimen_name, "Example 00")

    def test_location_list_keeps_provinces_without_cities(self):
        Province.objects.create(provincename="Unassigned Province")
        response = self.client.get(reverse("view_locations"), {"q": "Unassigned"})
        self.assertContains(response, "Unassigned Province")
        self.assertContains(response, "No cities available")

    def test_breakpoint_thresholds_sort_numerically_when_entered_as_numbers(self):
        for name, threshold in (("Numeric A", "10"), ("Numeric B", "2"), ("Numeric C", "5-8")):
            BreakpointsTable.objects.create(Antibiotic=name, R_val=threshold)
        url = reverse("breakpoints_view")
        for order, expected in (("asc", ["2", "10", "5-8"]), ("desc", ["10", "2", "5-8"])):
            with self.subTest(order=order):
                page = self.client.get(url, {
                    "q": "Numeric", "sort": "R_val", "order": order,
                }).context["page_obj"]
                self.assertEqual([row.R_val for row in page], expected)


class MonthlyReportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="report-user", password="password"
        )
        self.client.force_login(self.user)
        self.url = reverse("monthly_report")

    def _workbook_from_response(self, response):
        return load_workbook(BytesIO(response.content), data_only=True)

    def test_report_page_is_available_to_authenticated_users(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="source" value="upload"')
        self.assertContains(response, 'name="source" value="database"')
        self.assertContains(response, 'name="from_date"')
        self.assertContains(response, 'name="to_date"')
        self.assertContains(
            response,
            'type="file" class="form-control-file" id="report-file"',
        )
        self.assertNotContains(response, 'class="custom-file-label"')

    def test_database_report_filters_inclusively_by_consult_date(self):
        tly_record = Egasp_Data.objects.create(
            Egasp_Id="RL260001",
            Clinic="The Love Yourself - Victoria",
            Consult_Date=date(2026, 9, 1),
            Age="21",
            Culture_Result="Positive",
        )
        AntibioticEntry.objects.create(
            ab_idNumber_egasp=tly_record,
            ab_EgaspId=tly_record.Egasp_Id,
            ab_Antibiotic="Azithromycin",
            ab_Abx_code="AZM_NM",
            ab_MIC_value="0.064",
            ab_MIC_RIS="S",
        )
        Egasp_Data.objects.create(
            Egasp_Id="RP260001",
            Clinic="Parañaque Social Hygiene Clinic and Wellness Center",
            Consult_Date=date(2026, 9, 30),
            Age="30",
            Culture_Result="Positive",
        )
        Egasp_Data.objects.create(
            Egasp_Id="RT260001",
            Clinic="Taguig Social Hygiene Clinic",
            Consult_Date=date(2026, 10, 1),
            Age="40",
        )

        response = self.client.post(
            self.url,
            {
                "source": "database",
                "from_date": "2026-09-01",
                "to_date": "2026-09-30",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        workbook = self._workbook_from_response(response)
        self.assertEqual(workbook.sheetnames, ["ARS Data", "Summary", "MIC Summary"])
        ids = [cell.value for cell in workbook["ARS Data"]["A"][1:]]
        self.assertEqual(ids, ["RL260001", "RP260001"])
        summary_rows = list(workbook["Summary"].iter_rows(values_only=True))
        total_row = next(row for row in summary_rows if row[1] == "Total number of patients")
        self.assertEqual(total_row[2:5], (1, 1, 0))
        mic_rows = list(workbook["MIC Summary"].iter_rows(values_only=True))
        self.assertIn(
            ("Azithromycin MIC", "0.064", 1, 0, 0, 100, 0, 0),
            mic_rows,
        )

    def test_uploaded_ars_list_generates_summary_sheets(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "ARS Data"
        sheet.append([
            "egasp_id", "clinic", "consult_date", "age",
            "primary_antibiotic", "secondary_antibiotic",
            "history_of_sex_partner", "abx_use_none",
            "presence_gn_intracellular", "presence_gn_extracellular",
            "culture_result", "azm_nm_val", "cfm_nm_val", "cro_nm_val",
        ])
        sheet.append([
            "RL260001", "The Love Yourself - Victoria", date(2026, 9, 1), 21,
            "CRO IM 1g", "DOX PO 100mg", "with Male", "No",
            "Yes", "No", "Positive", "0.064", "", "<0.016",
        ])
        payload = BytesIO()
        workbook.save(payload)
        upload = SimpleUploadedFile(
            "egasp-list.xlsx",
            payload.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        response = self.client.post(
            self.url, {"source": "upload", "report_file": upload}
        )

        self.assertEqual(response.status_code, 200)
        result = self._workbook_from_response(response)
        summary_rows = list(result["Summary"].iter_rows(values_only=True))
        self.assertIn(
            ("Primary antibiotic", "Ceftriaxone 1g", 1, 0, 0, 100, 0, 0),
            summary_rows,
        )
        mic_rows = list(result["MIC Summary"].iter_rows(values_only=True))
        self.assertIn(
            ("Azithromycin MIC", "0.064", 1, 0, 0, 100, 0, 0),
            mic_rows,
        )

    def test_database_report_rejects_reversed_date_range(self):
        response = self.client.post(
            self.url,
            {
                "source": "database",
                "from_date": "2026-10-01",
                "to_date": "2026-09-01",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The start date must be on or before the end date.")


class AntibioticUploadTests(TestCase):
    headers = [
        "id",
        "ab_EgaspId",
        "ab_Antibiotic",
        "ab_Abx_code",
        "ab_Abx",
        "ab_Disk_value",
        "ab_Disk_RIS",
        "ab_MIC_operand",
        "ab_MIC_value",
        "ab_MIC_RIS",
        "ab_AlertMIC",
        "ab_Alert_val",
        "ab_Retest_Antibiotic",
        "ab_Retest_Abx_code",
        "ab_Retest_Abx",
        "ab_Retest_DiskValue",
        "ab_Retest_Disk_RIS",
        "ab_Retest_MIC_operand",
        "ab_Retest_MICValue",
        "ab_Retest_MIC_RIS",
        "ab_Retest_AlertMIC",
        "ab_Retest_Alert_val",
        "ab_R_breakpoint",
        "ab_I_breakpoint",
        "ab_SDD_breakpoint",
    ]

    def setUp(self):
        self.admin = User.objects.create_user(
            username="upload-admin", password="password", is_staff=True
        )
        self.client.force_login(self.admin)
        self.egasp = Egasp_Data.objects.create(Egasp_Id="RL180002")
        self.url = reverse("upload_antibiotic_entries")

    def sample_row(self, **overrides):
        row = {
            "id": "96",
            "ab_EgaspId": "RL180002",
            "ab_Antibiotic": "Azithromycin",
            "ab_Abx_code": "AZM_NM",
            "ab_Abx": "AZM",
            "ab_Disk_value": "",
            "ab_Disk_RIS": "",
            "ab_MIC_operand": "",
            "ab_MIC_value": "0.06",
            "ab_MIC_RIS": "S",
            "ab_AlertMIC": "FALSE",
            "ab_Alert_val": "",
            "ab_Retest_Antibiotic": "Azithromycin",
            "ab_Retest_Abx_code": "AZM_NM",
            "ab_Retest_Abx": "AZM",
            "ab_Retest_DiskValue": "",
            "ab_Retest_Disk_RIS": "",
            "ab_Retest_MIC_operand": "<=",
            "ab_Retest_MICValue": "0.03",
            "ab_Retest_MIC_RIS": "S",
            "ab_Retest_AlertMIC": "FALSE",
            "ab_Retest_Alert_val": "",
            "ab_R_breakpoint": "",
            "ab_I_breakpoint": "",
            "ab_SDD_breakpoint": "",
        }
        row.update(overrides)
        return row

    def csv_upload(self, rows, headers=None, name="antibiotic_entries_ready.csv"):
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=headers or self.headers)
        writer.writeheader()
        writer.writerows(rows)
        return SimpleUploadedFile(
            name, output.getvalue().encode("utf-8"), content_type="text/csv"
        )

    def xlsx_upload(self, rows):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(self.headers)
        for row in rows:
            sheet.append([row.get(header, "") for header in self.headers])
        output = BytesIO()
        workbook.save(output)
        return SimpleUploadedFile(
            "antibiotic_entries_ready.xlsx",
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_csv_upload_connects_antibiotic_to_matching_egasp_id(self):
        response = self.client.post(
            self.url,
            {"File_uploadAbx": self.csv_upload([self.sample_row()])},
            follow=True,
        )

        entry = AntibioticEntry.objects.get()
        self.assertEqual(entry.ab_idNumber_egasp, self.egasp)
        self.assertEqual(entry.ab_EgaspId, "RL180002")
        self.assertEqual(entry.ab_Abx_code, "AZM_NM")
        self.assertEqual(str(entry.ab_MIC_value), "0.060")
        self.assertEqual(str(entry.ab_Retest_MICValue), "0.030")
        self.assertContains(response, "1 created, 0 updated")

    def test_reupload_updates_existing_antibiotic_instead_of_duplicating_it(self):
        first = self.csv_upload([self.sample_row()])
        second = self.csv_upload([self.sample_row(ab_MIC_value="0.12")])

        self.client.post(self.url, {"File_uploadAbx": first})
        response = self.client.post(
            self.url, {"File_uploadAbx": second}, follow=True
        )

        self.assertEqual(AntibioticEntry.objects.count(), 1)
        self.assertEqual(str(AntibioticEntry.objects.get().ab_MIC_value), "0.120")
        self.assertContains(response, "0 created, 1 updated")

    def test_xlsx_upload_is_supported_and_connected(self):
        response = self.client.post(
            self.url,
            {"File_uploadAbx": self.xlsx_upload([self.sample_row()])},
            follow=True,
        )

        self.assertEqual(AntibioticEntry.objects.get().ab_idNumber_egasp, self.egasp)
        self.assertContains(response, "1 created, 0 updated")

    def test_missing_egasp_ids_are_reported_to_the_user(self):
        upload = self.csv_upload([self.sample_row(ab_EgaspId="RL999999")])

        response = self.client.post(
            self.url, {"File_uploadAbx": upload}, follow=True
        )

        self.assertFalse(AntibioticEntry.objects.exists())
        self.assertContains(response, "Missing EGASP IDs: RL999999")

    def test_missing_required_headers_rejects_file_without_saving_rows(self):
        headers = ["ab_Antibiotic", "ab_MIC_value"]
        upload = self.csv_upload(
            [{"ab_Antibiotic": "Azithromycin", "ab_MIC_value": "0.06"}],
            headers=headers,
        )

        response = self.client.post(
            self.url, {"File_uploadAbx": upload}, follow=True
        )

        self.assertFalse(AntibioticEntry.objects.exists())
        self.assertContains(
            response,
            "Missing required columns: ab_EgaspId, ab_Abx_code",
        )


class DashboardPaginationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="dashboard-user", password="password"
        )
        self.client.force_login(self.user)
        for number in range(1, 31):
            Egasp_Data.objects.create(
                Egasp_Id=f"RL{number:06d}",
                First_Name=f"Patient {number}",
                Last_Name="Example",
                Clinic="Test Clinic",
            )

    def test_dashboard_defaults_to_ten_records_per_page(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["isolates"]), 10)
        self.assertEqual(response.context["isolates"].paginator.count, 30)
        self.assertContains(response, "Showing 1 to 10 of 30 entries")
        self.assertContains(response, "Page 1 of 3")

    def test_dashboard_can_show_requested_page_and_page_size(self):
        response = self.client.get(
            reverse("home"), {"page": 2, "page_size": 25}
        )

        self.assertEqual(len(response.context["isolates"]), 5)
        self.assertEqual(response.context["isolates"].number, 2)
        self.assertEqual(response.context["page_size"], 25)
        self.assertContains(response, "Showing 26 to 30 of 30 entries")

    def test_dashboard_searches_all_records_before_paginating(self):
        response = self.client.get(reverse("home"), {"q": "RL000021"})

        self.assertEqual(response.context["isolates"].paginator.count, 1)
        self.assertContains(response, "RL000021")
        self.assertNotContains(response, "RL000020")

    def test_dashboard_pagination_links_preserve_search_and_page_size(self):
        response = self.client.get(
            reverse("home"), {"q": "Patient", "page_size": 10}
        )

        self.assertContains(response, "?q=Patient&amp;page_size=10&amp;page=2")

    def test_dashboard_rejects_unsupported_page_size(self):
        response = self.client.get(reverse("home"), {"page_size": 9999})

        self.assertEqual(response.context["page_size"], 10)
        self.assertEqual(len(response.context["isolates"]), 10)

    def test_dashboard_keeps_legacy_argon_layout_with_server_side_controls(self):
        response = self.client.get(reverse("home"))

        self.assertContains(response, 'class="card card-stats"')
        self.assertContains(response, 'class="table align-items-center table-flush table-hover"')
        self.assertContains(response, 'name="q"')
        self.assertContains(response, 'name="page_size"')
        self.assertNotContains(response, 'class="dashboard-stat')


class AntibioticEditPreservationTests(TestCase):
    """Editing demographics must not silently clear or hide saved AST results."""

    def setUp(self):
        from .models import BreakpointsTable

        self.user = User.objects.create_user(
            username="ast-editor", password="test-password"
        )
        self.client.force_login(self.user)
        self.patient = Egasp_Data.objects.create(Egasp_Id="AST260001")
        self.url = reverse("edit_data", args=[self.patient.pk])
        self.primary = BreakpointsTable.objects.create(
            Whonet_Abx="AZM_NM", Abx_code="AZM", Antibiotic="Azithromycin",
            Show=True, Retest=False, Disk_Abx=False,
        )
        self.retest = BreakpointsTable.objects.create(
            Whonet_Abx="CRO_NM", Abx_code="CRO", Antibiotic="Ceftriaxone",
            Show=False, Retest=True, Disk_Abx=False,
        )
        # These mimic imported/legacy AST rows without a breakpoint M2M link.
        self.initial_result = AntibioticEntry.objects.create(
            ab_idNumber_egasp=self.patient, ab_Abx_code="AZM_NM",
            ab_Antibiotic="Azithromycin", ab_MIC_value="1.000",
            ab_MIC_operand="<",
        )
        self.retest_result = AntibioticEntry.objects.create(
            ab_idNumber_egasp=self.patient, ab_Retest_Abx_code="CRO_NM",
            ab_Retest_Antibiotic="Ceftriaxone", ab_Retest_MICValue="0.125",
            ab_Retest_MIC_operand="<=",
        )

    def _post_with_valid_patient_form(self, payload):
        from unittest.mock import patch

        # Isolate AST processing from unrelated required clinical form fields.
        with patch("apps.home.views.egasp_Form") as form_class:
            form = form_class.return_value
            form.is_valid.return_value = True
            form.cleaned_data = {}
            form.save.return_value = self.patient
            return self.client.post(self.url, payload)

    def test_edit_page_renders_saved_values_without_breakpoint_links(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="mic_%s"' % self.primary.pk)
        self.assertContains(response, 'value="1.000"')
        self.assertContains(response, 'name="retest_mic_%s"' % self.retest.pk)
        self.assertContains(response, 'value="0.125"')

    def test_demographic_edit_without_ast_fields_preserves_results(self):
        response = self._post_with_valid_patient_form({})
        self.assertEqual(response.status_code, 302)
        self.initial_result.refresh_from_db()
        self.retest_result.refresh_from_db()
        self.assertEqual(str(self.initial_result.ab_MIC_value), "1.000")
        self.assertEqual(str(self.retest_result.ab_Retest_MICValue), "0.125")
        self.assertEqual(self.initial_result.ab_MIC_operand, "<")
        self.assertEqual(self.retest_result.ab_Retest_MIC_operand, "<=")
        self.assertEqual(AntibioticEntry.objects.count(), 2)

    def test_editing_one_antibiotic_does_not_erase_other_results(self):
        response = self._post_with_valid_patient_form({
            f"mic_{self.primary.pk}": "2.000",
            f"mic_operand_{self.primary.pk}": ">",
        })
        self.assertEqual(response.status_code, 302)
        self.initial_result.refresh_from_db()
        self.retest_result.refresh_from_db()
        self.assertEqual(str(self.initial_result.ab_MIC_value), "2.000")
        self.assertEqual(self.initial_result.ab_MIC_operand, ">")
        self.assertEqual(str(self.retest_result.ab_Retest_MICValue), "0.125")
        self.assertEqual(AntibioticEntry.objects.count(), 2)

    def test_explicitly_cleared_mic_is_cleared_without_removing_row(self):
        response = self._post_with_valid_patient_form({
            f"mic_{self.primary.pk}": "",
        })
        self.assertEqual(response.status_code, 302)
        self.initial_result.refresh_from_db()
        self.retest_result.refresh_from_db()
        self.assertIsNone(self.initial_result.ab_MIC_value)
        self.assertEqual(str(self.retest_result.ab_Retest_MICValue), "0.125")
        self.assertEqual(AntibioticEntry.objects.count(), 2)

    def test_reentered_mic_uses_current_breakpoint_and_untouched_retest_keeps_its_own(self):
        AntibioticEntry.objects.filter(pk=self.initial_result.pk).update(
            ab_MIC_RIS="S", ab_S_breakpoint="1",
        )
        AntibioticEntry.objects.filter(pk=self.retest_result.pk).update(
            ab_Retest_MIC_RIS="S", ab_Ret_S_breakpoint="0.125",
        )
        self.primary.S_val = "0.5"
        self.primary.save()
        self.retest.S_val = "0.0625"
        self.retest.save()

        response = self._post_with_valid_patient_form({
            f"mic_{self.primary.pk}": "1",
            f"mic_operand_{self.primary.pk}": "<",
            f"retest_mic_{self.retest.pk}": "0.125",
            f"retest_mic_operand_{self.retest.pk}": "<=",
            "ast_edit_tracking": "1",
            "edited_ast_values": f"mic_{self.primary.pk}",
        })

        self.assertEqual(response.status_code, 302)
        self.initial_result.refresh_from_db()
        self.retest_result.refresh_from_db()
        self.assertEqual((self.initial_result.ab_MIC_RIS, self.initial_result.ab_S_breakpoint), ("R", "0.5"))
        self.assertEqual((self.retest_result.ab_Retest_MIC_RIS, self.retest_result.ab_Ret_S_breakpoint), ("S", "0.125"))

    def test_edited_unlinked_disk_uses_disk_breakpoint(self):
        self.primary.Disk_Abx = True
        self.primary.S_val = "20"
        self.primary.save()
        AntibioticEntry.objects.filter(pk=self.initial_result.pk).update(
            ab_Disk_value=15, ab_Disk_RIS="R", ab_MIC_value=None,
        )

        response = self._post_with_valid_patient_form({f"disk_{self.primary.pk}": "25"})

        self.assertEqual(response.status_code, 302)
        self.initial_result.refresh_from_db()
        self.assertEqual(self.initial_result.ab_Disk_value, 25)
        self.assertEqual(self.initial_result.ab_Disk_RIS, "S")

    def test_entering_first_retest_disk_value_saves_disk_interpretation(self):
        self.retest.Disk_Abx = True
        self.retest.S_val = "20"
        self.retest.save()
        self.retest_result.delete()

        response = self._post_with_valid_patient_form({
            f"retest_disk_{self.retest.pk}": "25",
            "ast_edit_tracking": "1",
            "edited_ast_values": f"retest_disk_{self.retest.pk}",
        })

        self.assertEqual(response.status_code, 302)
        result = self.patient.antibiotic_entries.get(ab_Retest_Abx_code=self.retest.Whonet_Abx)
        self.assertEqual((result.ab_Retest_DiskValue, result.ab_Retest_Disk_RIS), (25, "S"))

    def test_updated_result_without_applicable_breakpoints_clears_previous_ris(self):
        AntibioticEntry.objects.filter(pk=self.retest_result.pk).update(ab_Retest_MIC_RIS="S")
        response = self._post_with_valid_patient_form({f"retest_mic_{self.retest.pk}": "0.25"})

        self.assertEqual(response.status_code, 302)
        self.retest_result.refresh_from_db()
        self.assertEqual(self.retest_result.ab_Retest_MIC_RIS, "")


class EditFormValuePreservationTests(TestCase):
    """Stored edit values must render as browser-compatible form controls."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="date-edit-user", password="test-password"
        )
        self.client.force_login(self.user)
        self.patient = Egasp_Data.objects.create(
            Egasp_Id="DATE260001",
            Consult_Date=date(2026, 11, 21),
            Confirmation_Ast_Date=date(2026, 11, 27),
            Susceptibility_Testing_Date=date(2026, 11, 25),
            PermAdd_same_CurrAdd=True,
        )
        self.url = reverse("edit_data", args=[self.patient.pk])

    def test_saved_confirmation_date_is_visible_in_edit_form(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="Confirmation_Ast_Date"')
        self.assertContains(response, 'value="2026-11-27"')

    def test_other_saved_dates_use_iso_values_for_native_date_inputs(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-11-21"')
        self.assertContains(response, 'value="2026-11-25"')

    def test_saved_same_address_checkbox_remains_checked(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        from html.parser import HTMLParser

        class CheckboxParser(HTMLParser):
            checked = False

            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag == "input" and attributes.get("name") == "PermAdd_same_CurrAdd":
                    self.checked = "checked" in attributes

        parser = CheckboxParser()
        parser.feed(response.content.decode())
        self.assertTrue(parser.checked)

    def test_no_positive_tabindex_overrides_browser_field_order(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        from html.parser import HTMLParser

        class TabIndexParser(HTMLParser):
            positive_indices = []

            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag in ("input", "select", "textarea"):
                    value = attributes.get("tabindex")
                    if value is not None and value.isdigit() and int(value) > 0:
                        self.positive_indices.append(int(value))

        parser = TabIndexParser()
        parser.feed(response.content.decode())
        self.assertEqual(parser.positive_indices, [])
