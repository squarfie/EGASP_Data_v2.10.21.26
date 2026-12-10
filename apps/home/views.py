# -*- encoding: utf-8 -*-
import datetime
from datetime import datetime, time, timedelta
from decimal import Decimal
import os
from urllib.parse import urlencode
from django.conf import settings
from django.templatetags.static import static
from django import template
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse
from django.shortcuts import render, redirect, get_object_or_404 
from django.template import loader
from django.db.models import Case, DecimalField, F, When
from django.db.models.functions import Cast
from .models import *
from .forms import *
# imports for generating pdf
from django.template.loader import get_template
from xhtml2pdf import pisa
from django.templatetags.static import static
from reportlab.lib.units import cm
# for paginator
from django.core.paginator import Paginator
# for dropdown items
from django.contrib import messages
#to auto generate clinic_code, egasp id and clinic
from django.http import JsonResponse, FileResponse
#for importation 
import pandas as pd
from django.utils import timezone
from django.db.models import Q
from django.db import transaction
from django.utils.timezone import now
import csv
from io import TextIOWrapper, StringIO
from openpyxl import load_workbook
from .utils import clean_date   # the date cleaner we made earlier
from .signals import determine_ris
from apps.authentication.decorators import admin_required
from django.views.decorators.http import require_POST
from django.utils.dateparse import parse_date
from openpyxl.utils.exceptions import InvalidFileException
from zipfile import BadZipFile

from django.http import HttpResponse
from django.utils import timezone


from .reporting import build_report_workbook, rows_from_queryset, rows_from_upload, build_eb_report_workbook, rows_from_queryset_eb, _parse_egasp_ids, _get_egasp_queryset_in_order, EB_HEADERS, ARS_HEADERS

@login_required(login_url="/login/")
def index(request):
    search_query = request.GET.get('q', '').strip()
    try:
        page_size = int(request.GET.get('page_size', 10))
    except (TypeError, ValueError):
        page_size = 10
    if page_size not in {10, 25, 50, 100}:
        page_size = 10

    isolates_queryset = Egasp_Data.objects.all().order_by('-Date_of_Entry')
    if search_query:
        isolates_queryset = isolates_queryset.filter(
            Q(Egasp_Id__icontains=search_query)
            | Q(First_Name__icontains=search_query)
            | Q(Middle_Name__icontains=search_query)
            | Q(Last_Name__icontains=search_query)
            | Q(Clinic__icontains=search_query)
            | Q(Clinic_Code__icontains=search_query)
            | Q(Uic_Ptid__icontains=search_query)
        )

    paginator = Paginator(isolates_queryset, page_size)
    isolates = paginator.get_page(request.GET.get('page'))
    page_range = paginator.get_elided_page_range(
        isolates.number, on_each_side=1, on_ends=1
    )

    # Count per clinic
    tly_count = Egasp_Data.objects.filter(Clinic_Code='TLY').count()
    psh_count = Egasp_Data.objects.filter(Clinic_Code='PSH').count()
    tsh_count = Egasp_Data.objects.filter(Clinic_Code='TSH').count()
    
    # Count per city (assuming you have a 'Current_City' field)
    record_count = Egasp_Data.objects.values('Egasp_Id').distinct().count()

    # Count per sex
    male_count = Egasp_Data.objects.filter(Sex='Male').count()
    female_count = Egasp_Data.objects.filter(Sex='Female').count()

    # Count per age group
    age_0_18 = Egasp_Data.objects.filter(Age__lte=18).count()
    age_19_35 = Egasp_Data.objects.filter(Age__range=(19, 35)).count()
    age_36_60 = Egasp_Data.objects.filter(Age__range=(36, 60)).count()
    age_60_plus = Egasp_Data.objects.filter(Age__gte=61).count()

    # Include all context variables
    context = {
        'isolates' : isolates,
        'tly_count': tly_count,
        'psh_count': psh_count,
        'tsh_count': tsh_count,
        'record_count': record_count,
        'male_count': male_count,
        'female_count': female_count,
        'age_0_18': age_0_18,
        'age_19_35': age_19_35,
        'age_36_60': age_36_60,
        'age_60_plus': age_60_plus,
        'page_range': page_range,
        'page_size': page_size,
        'search_query': search_query,
    }

    return render(request, 'home/index.html', context)



# GENERATES BOTH ARSP AND EB STYLE REPORT
# @login_required(login_url="/login/")
# def monthly_report(request):
#     """Generate ARSP-style or EB-style EGASP workbook from upload or date range."""

#     context = {
#         "from_date": request.POST.get("from_date", ""),
#         "to_date": request.POST.get("to_date", ""),
#     }

#     if request.method == "POST":
#         try:
#             source = request.POST.get("source")
#             report_style = request.POST.get("report_style", "arsp")

#             # =========================================================
#             # UPLOADED EXCEL FILE
#             # =========================================================
#             if source == "upload":
#                 uploaded_file = request.FILES.get("report_file")

#                 if not uploaded_file:
#                     raise ValueError(
#                         "Choose an EGASP Excel list to generate the report."
#                     )

#                 if not uploaded_file.name.lower().endswith(".xlsx"):
#                     raise ValueError(
#                         "The uploaded EGASP list must be an .xlsx file."
#                     )

#                 # Same uploaded rows can be used by either report style
#                 rows = rows_from_upload(uploaded_file)

#                 report_label = "uploaded"

#             # =========================================================
#             # DATABASE / DATE RANGE
#             # =========================================================
#             elif source == "database":
#                 from_date = parse_date(context["from_date"])
#                 to_date = parse_date(context["to_date"])

#                 if not from_date or not to_date:
#                     raise ValueError(
#                         "Select both the start date and end date."
#                     )

#                 if from_date > to_date:
#                     raise ValueError(
#                         "The start date must be on or before the end date."
#                     )

#                 queryset = Egasp_Data.objects.filter(
#                     Consult_Date__range=(from_date, to_date)
#                 )

#                 # Build rows depending on report style
#                 if report_style == "eb":
#                     rows = rows_from_queryset_eb(queryset)
#                 else:
#                     rows = rows_from_queryset(queryset)

#                 report_label = (
#                     f"{from_date:%Y%m%d}_{to_date:%Y%m%d}"
#                 )

#             else:
#                 raise ValueError("Choose a report source.")

#             # =========================================================
#             # BUILD THE SELECTED WORKBOOK
#             # =========================================================
#             if report_style == "eb":
#                 payload = build_eb_report_workbook(rows)
#                 style_label = "eb"
#             else:
#                 payload = build_report_workbook(rows)
#                 style_label = "ars"

#             # =========================================================
#             # DOWNLOAD RESPONSE
#             # =========================================================
#             timestamp = timezone.localtime().strftime(
#                 "%Y%m%d_%H%M%S"
#             )

#             response = HttpResponse(
#                 payload,
#                 content_type=(
#                     "application/vnd.openxmlformats-officedocument."
#                     "spreadsheetml.sheet"
#                 ),
#             )

#             response["Content-Disposition"] = (
#                 f'attachment; filename="EGASP_{report_label}_'
#                 f'{style_label}_{timestamp}.xlsx"'
#             )

#             return response

#         except (
#             ValueError,
#             InvalidFileException,
#             BadZipFile,
#         ) as exc:
#             context["error"] = str(exc)

#     return render(
#         request,
#         "home/monthly_report.html",
#         context,
#     )










# GENERATES BOTH ARSP AND EB STYLE REPORT
# OUTPUT FORMATS: XLSX, CSV, TSV

@login_required(login_url="/login/")
def monthly_report(request):
    """
    Generate ARSP-style or EB-style EGASP reports
    from an uploaded workbook or database date range.

    Supported output formats:
        - XLSX
        - CSV
        - TSV
    """

    context = {
        "from_date": request.POST.get("from_date", ""),
        "to_date": request.POST.get("to_date", ""),
    }

    if request.method == "POST":
        try:
            source = request.POST.get("source")
            report_style = request.POST.get(
                "report_style",
                "arsp"
            ).lower()

            report_format = request.POST.get(
                "report_format",
                "xlsx"
            ).lower()

            # Validate output format
            if report_format not in ("xlsx", "csv", "tsv"):
                raise ValueError(
                    "Invalid report format. "
                    "Choose XLSX, CSV, or TSV."
                )

            # =====================================================
            # UPLOADED EXCEL FILE
            # =====================================================
            if source == "upload":

                uploaded_file = request.FILES.get(
                    "report_file"
                )

                if not uploaded_file:
                    raise ValueError(
                        "Choose an EGASP list "
                        "to generate the report."
                    )

                filename = uploaded_file.name.lower()

                if not filename.endswith((".xlsx", ".csv", ".tsv")):
                    raise ValueError(
                        "The uploaded EGASP list must be an XLSX, CSV, or TSV file."
                    )
                # Uploaded rows can be used for both styles
                rows = rows_from_upload(
                    uploaded_file
                )

                report_label = "uploaded"

            # =====================================================
            # DATABASE / DATE RANGE
            # =====================================================
            elif source == "database":

                from_date = parse_date(
                    context["from_date"]
                )

                to_date = parse_date(
                    context["to_date"]
                )

                if not from_date or not to_date:
                    raise ValueError(
                        "Select both the start date "
                        "and end date."
                    )

                if from_date > to_date:
                    raise ValueError(
                        "The start date must be on "
                        "or before the end date."
                    )

                queryset = Egasp_Data.objects.filter(
                    Consult_Date__range=(
                        from_date,
                        to_date
                    )
                )

                # Build rows depending on selected style
                if report_style == "eb":

                    rows = rows_from_queryset_eb(
                        queryset
                    )

                else:

                    rows = rows_from_queryset(
                        queryset
                    )

                report_label = (
                    f"{from_date:%Y%m%d}_"
                    f"{to_date:%Y%m%d}"
                )

            else:
                raise ValueError(
                    "Choose a report source."
                )

            # =====================================================
            # REPORT STYLE
            # =====================================================
            if report_style == "eb":

                export_headers = EB_HEADERS
                style_label = "eb"

            else:

                export_headers = ARS_HEADERS
                style_label = "ars"

            timestamp = timezone.localtime().strftime(
                "%Y%m%d_%H%M%S"
            )

            # =====================================================
            # XLSX OUTPUT
            # =====================================================
            if report_format == "xlsx":

                if report_style == "eb":

                    # EB workbook:
                    # EB Data only
                    payload = (
                        build_eb_report_workbook(
                            rows
                        )
                    )

                else:

                    # ARSP workbook:
                    # ARS Data
                    # Summary
                    # MIC Summary
                    payload = (
                        build_report_workbook(
                            rows
                        )
                    )

                response = HttpResponse(
                    payload,
                    content_type=(
                        "application/vnd."
                        "openxmlformats-officedocument."
                        "spreadsheetml.sheet"
                    ),
                )

                response["Content-Disposition"] = (
                    f'attachment; filename="'
                    f'EGASP_{report_label}_'
                    f'{style_label}_'
                    f'{timestamp}.xlsx"'
                )

                return response

            # =====================================================
            # CSV / TSV OUTPUT
            # =====================================================
            delimiter = (
                ","
                if report_format == "csv"
                else "\t"
            )

            output = StringIO()

            writer = csv.writer(
                output,
                delimiter=delimiter,
                quoting=csv.QUOTE_MINIMAL,
                lineterminator="\n",
            )

            # Write headers
            writer.writerow(
                export_headers
            )

            # Write report rows
            for row in rows:

                writer.writerow([
                    row.get(header, "")
                    for header in export_headers
                ])

            # Add UTF-8 BOM so Excel handles
            # Unicode characters properly
            payload = (
                "\ufeff"
                + output.getvalue()
            )

            # =====================================================
            # CSV RESPONSE
            # =====================================================
            if report_format == "csv":

                content_type = (
                    "text/csv; charset=utf-8"
                )

            # =====================================================
            # TSV RESPONSE
            # =====================================================
            else:

                content_type = (
                    "text/tab-separated-values; "
                    "charset=utf-8"
                )

            response = HttpResponse(
                payload,
                content_type=content_type,
            )

            response["Content-Disposition"] = (
                f'attachment; filename="'
                f'EGASP_{report_label}_'
                f'{style_label}_'
                f'{timestamp}.{report_format}"'
            )

            return response

        except (
            ValueError,
            InvalidFileException,
            BadZipFile,
        ) as exc:

            context["error"] = str(exc)

    return render(
        request,
        "home/monthly_report.html",
        context,
    )


###################################


@login_required(login_url="/login/")
def pages(request):
    context = {}
    # All resource paths end in .html.
    # Pick out the html file name from the url. And load that template.
    try:
        load_template = request.path.split('/')[-1]

        if load_template == 'admin':
            return HttpResponseRedirect(reverse('admin:index'))
        context['segment'] = load_template

        html_template = loader.get_template('home/' + load_template)
        return HttpResponse(html_template.render(context, request))

    except template.TemplateDoesNotExist:
        # Redirect to a different view or render a different template
        return redirect('home')  # Redirect to the home view or any other view

    except Exception as e:
        # Log the exception if needed
        print(f"Error: {e}")
        # Redirect to a different view or render a different template
        return redirect('home')  # Redirect to the home view or any other view


# Adding Data view
@login_required(login_url="/login/")
def crf_data(request):
    # Fetch only antibiotics where 'Show' is True
    whonet_abx_data = BreakpointsTable.objects.filter(Show=True)
    # Fetch only retest-related antibiotics
    whonet_retest_data = BreakpointsTable.objects.filter(Retest=True)
    if request.method == "POST":
        form = egasp_Form(request.POST)
        if form.is_valid():
            # Save the main form first
            egasp_instance = form.save(commit=False)
            lab_staff = form.cleaned_data.get('Laboratory_Staff')
            validator = form.cleaned_data.get('Validator_Pers')
          

            if lab_staff:
                egasp_instance.ars_license = lab_staff.ClinStaff_License
                egasp_instance.ars_designation = lab_staff.ClinStaff_Designation
                
            if  validator:
                egasp_instance.val_license = validator.ClinStaff_License
                egasp_instance.val_designation = validator.ClinStaff_Designation
         
            if egasp_instance.Clinic_Staff is None: # if None, dont put N/A put an Empty string
                egasp_instance.Clinic_Staff = ""
            
            if egasp_instance.Requesting_Physician is None:
                egasp_instance.Requesting_Physician = ""

            egasp_instance.save()
            
            # Loop through `whonet_abx_data` to save the related antibiotics
            for entry in whonet_abx_data:
                abx_code = entry.Whonet_Abx  # `Abx_code` from`BreakpointsTable`
                
                # Get user input values for disk & MIC
                if entry.Disk_Abx:
                    disk_value = request.POST.get(f'disk_{entry.id}')
                    mic_value = ''
                    mic_operand = ''
                    alert_mic = False

                else:
                    mic_value = request.POST.get(f'mic_{entry.id}')
                    mic_operand = request.POST.get(f'mic_operand_{entry.id}')
                    alert_mic = f'alert_mic_{entry.id}' in request.POST
                    disk_value = ''

                mic_operand = mic_operand if mic_operand else ""
        # Create the AntibioticEntry object **without** retest values yet
                antibiotic_entry = AntibioticEntry.objects.create(
                    ab_idNumber_egasp=egasp_instance,
                    ab_EgaspId=egasp_instance.Egasp_Id,
                    ab_Antibiotic = entry.Antibiotic,
                    ab_Abx = entry.Abx_code,
                    ab_Abx_code=abx_code,  
                    ab_Disk_value = int(disk_value) if disk_value and disk_value.strip().isdigit() else None,
                    ab_MIC_value=mic_value or None,
                    ab_MIC_operand=mic_operand or '',
                    ab_R_breakpoint=entry.R_val or None,
                    ab_I_breakpoint=entry.I_val or None,
                    ab_SDD_breakpoint=entry.SDD_val or None,
                    ab_S_breakpoint=entry.S_val or None,
                    ab_AlertMIC = alert_mic,
                    ab_Alert_val = entry.Alert_val if alert_mic else '',
                )
                # Link to BreakpointsTable
                antibiotic_entry.ab_breakpoints_id.set([entry])

            # Separate loop for **retest** data so it’s handled correctly
            for retest in whonet_retest_data:
                retest_abx_code = retest.Whonet_Abx  # Use retest-specific Abx_code

                # Get retest values
                if retest.Disk_Abx:
                    retest_disk_value = request.POST.get(f'retest_disk_{retest.id}')
                    retest_mic_value = ''
                    retest_mic_operand = ''
                    retest_alert_mic = False
                else:
                    retest_mic_value = request.POST.get(f'retest_mic_{retest.id}')
                    retest_mic_operand = request.POST.get(f'retest_mic_operand_{retest.id}')
                    retest_alert_mic = f'retest_alert_mic_{retest.id}' in request.POST
                    retest_disk_value = ''
                
                retest_mic_operand = retest_mic_operand if retest_mic_operand else ""
                # Create a new AntibioticEntry **only if values exist**
                if retest_disk_value or retest_mic_value:
                    retest_entry = AntibioticEntry.objects.create(
                        ab_idNumber_egasp=egasp_instance,
                        ab_EgaspId=egasp_instance.Egasp_Id,
                        ab_Retest_Abx_code=retest_abx_code,  
                        ab_Retest_DiskValue=int(retest_disk_value) if retest_disk_value and retest_disk_value.strip().isdigit() else None,
                        ab_Retest_MICValue=retest_mic_value or None,
                        ab_Retest_MIC_operand=retest_mic_operand or '',
                        ab_Retest_Antibiotic=retest.Antibiotic,
                        ab_Retest_Abx=retest.Abx_code,
                        ab_Ret_R_breakpoint = retest.R_val or None,
                        ab_Ret_I_breakpoint = retest.I_val or None,
                        ab_Ret_SDD_breakpoint = retest.SDD_val or None,
                        ab_Ret_S_breakpoint = retest.S_val or None,
                        ab_Retest_AlertMIC = retest_alert_mic,
                        ab_Retest_Alert_val = retest.Alert_val if retest_alert_mic else '',
                    )
                    retest_entry.ab_breakpoints_id.set([retest])

            messages.success(request, 'Added Successfully')
            return redirect('show_data')

        else:
            print(form.errors)

    else:
        form = egasp_Form()

    return render(request, 'home/crf_form.html', {
        'form': form,
        'whonet_abx_data': whonet_abx_data,
        'whonet_retest_data': whonet_retest_data
    })


@login_required(login_url="/login/")
#with sorting function
def show_data(request):
    q = request.GET.get("q", "").strip()
    sort_by = request.GET.get('sort', 'Date_Modified')  # Default sort field
    order = request.GET.get('order', 'desc')  # Default sort order

    sort_field = f"-{sort_by}" if order == 'desc' else sort_by

    isolates = Egasp_Data.objects.prefetch_related(
        'antibiotic_entries'
    ).order_by(sort_field)


    if q:
        isolates = isolates.filter(
            Q(Egasp_Id__icontains=q) |
            Q(PTIDCode__icontains=q) |
            Q(Clinic_Code__icontains=q) 
        )

    paginator = Paginator(isolates, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'current_sort': sort_by,
        'current_order': order,
        "search_query": q,
    }

    return render(request, 'home/tables.html', context)


def _save_edited_ast_result(isolate, breakpoint, data, edited_fields, *, retest=False):
    control_prefix = "retest_" if retest else ""
    method = "disk" if breakpoint.Disk_Abx else "mic"
    ris_method = "Disk" if breakpoint.Disk_Abx else "MIC"
    value_name = f"{control_prefix}{method}_{breakpoint.pk}"
    operand_name = f"{control_prefix}mic_operand_{breakpoint.pk}"
    alert_name = f"{control_prefix}alert_mic_{breakpoint.pk}"
    if value_name not in data:
        return
    tracking = "ast_edit_tracking" in data
    if tracking and not edited_fields.intersection((value_name, operand_name, alert_name)):
        return

    result_prefix = "ab_Retest_" if retest else "ab_"
    snapshot_prefix = "ab_Ret_" if retest else "ab_"
    if retest:
        value_field = "ab_Retest_DiskValue" if breakpoint.Disk_Abx else "ab_Retest_MICValue"
    else:
        value_field = "ab_Disk_value" if breakpoint.Disk_Abx else "ab_MIC_value"
    code_field = f"{result_prefix}Abx_code"
    results = AntibioticEntry.objects.filter(ab_idNumber_egasp=isolate)
    existing = results.filter(**{f"{code_field}__iexact": breakpoint.Whonet_Abx}).first()
    saved_value = getattr(existing, value_field, None)
    raw_value = data[value_name].strip()
    value = (int(raw_value) if breakpoint.Disk_Abx else Decimal(raw_value)) if raw_value else None
    if tracking and value_name not in edited_fields:
        value = saved_value
    if existing is None and value is None:
        return

    changes = {}
    measurement_edited = value_name in edited_fields or value != saved_value
    if not breakpoint.Disk_Abx:
        operand_field = f"{result_prefix}MIC_operand"
        saved_operand = getattr(existing, operand_field, None) or ""
        if operand_name in data and (not tracking or operand_name in edited_fields):
            operand = data[operand_name].strip()
            if operand != saved_operand:
                changes[operand_field] = operand
                measurement_edited = True

        alert_field = f"{result_prefix}AlertMIC"
        saved_alert = getattr(existing, alert_field, False)
        alert = (alert_name in data) if not tracking or alert_name in edited_fields else saved_alert
        if alert != saved_alert or measurement_edited:
            changes[alert_field] = alert
            changes[f"{result_prefix}Alert_val"] = (breakpoint.Alert_val or "") if alert else ""

    if measurement_edited:
        r, i, s, sdd = (
            breakpoint.R_val or None, breakpoint.I_val or None,
            breakpoint.S_val or None, breakpoint.SDD_val or None,
        )
        changes.update({
            value_field: value,
            f"{result_prefix}{ris_method}_RIS":
                determine_ris(value, r, i, s, sdd, is_disk=breakpoint.Disk_Abx) or "",
            f"{snapshot_prefix}R_breakpoint": r,
            f"{snapshot_prefix}I_breakpoint": i,
            f"{snapshot_prefix}S_breakpoint": s,
            f"{snapshot_prefix}SDD_breakpoint": sdd,
            f"{result_prefix}Antibiotic": breakpoint.Antibiotic,
            f"{result_prefix}Abx": breakpoint.Abx_code,
        })

    if not changes:
        return
    if existing is None:
        existing = results.create(
            ab_idNumber_egasp=isolate, ab_EgaspId=isolate.Egasp_Id,
            **{code_field: breakpoint.Whonet_Abx, **changes},
        )
    else:
        # The model signal recalculates all results on a row, including imported
        # rows with both initial and retest results. This save applies one result.
        results.filter(pk=existing.pk).update(**changes)
    if measurement_edited:
        existing.ab_breakpoints_id.add(breakpoint)


@login_required(login_url="/login/")
def edit_data(request, id):
    # Fetch the Egasp_Data instance to edit
    isolates = get_object_or_404(Egasp_Data, pk=id)

    # --- Province/City fix for edit mode ---
    # This ensures that the form fields are populated with the correct Province and City instances
    # Province fix
    if isinstance(isolates.Current_Province_fk, str):
        isolates.Current_Province_fk = Province.objects.filter(provincename=isolates.Current_Province_fk).first()

    if isinstance(isolates.Permanent_Province_fk, str):
        isolates.Permanent_Province = Province.objects.filter(provincename=isolates.Permanent_Province_fk).first()

    # City fix
    if isinstance(isolates.Current_City_fk, str):
        isolates.Current_City = City.objects.filter(cityname=isolates.Current_City_fk).first()

    if isinstance(isolates.Permanent_City_fk, str):
        isolates.Permanent_City = City.objects.filter(cityname=isolates.Permanent_City_fk).first()


    # Fetch related data for antibiotics
  
    whonet_abx_data = BreakpointsTable.objects.filter(Show=True)
    whonet_retest_data = BreakpointsTable.objects.filter(Retest=True)

    if request.method == 'POST':
        form = egasp_Form(request.POST, instance=isolates)
        if form.is_valid():
            # Save the main form first
            egasp_instance = form.save(commit=False)
            lab_staff = form.cleaned_data.get('Laboratory_Staff')
            validator = form.cleaned_data.get('Validator_Pers')
            if lab_staff:
                egasp_instance.ars_license = lab_staff.ClinStaff_License
                egasp_instance.ars_designation = lab_staff.ClinStaff_Designation
            if  validator:
                egasp_instance.val_license = validator.ClinStaff_License
                egasp_instance.val_designation = validator.ClinStaff_Designation
            
            if egasp_instance.Clinic_Staff is None:
                egasp_instance.Clinic_Staff = ""
            
            if egasp_instance.Requesting_Physician is None:
                egasp_instance.Requesting_Physician = ""

            with transaction.atomic():
                egasp_instance.save()
                edited_fields = set(request.POST.getlist("edited_ast_values"))
                for breakpoint in whonet_abx_data:
                    _save_edited_ast_result(egasp_instance, breakpoint, request.POST, edited_fields)
                for breakpoint in whonet_retest_data:
                    _save_edited_ast_result(egasp_instance, breakpoint, request.POST, edited_fields, retest=True)

            messages.success(request, 'Data updated successfully')
            return redirect('/show/')

        else:
            print(form.errors)

    else:
        form = egasp_Form(instance=isolates)

    # Fetch all entries in one query
    all_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=isolates)

    # Separate them based on the 'retest' condition
    # Include imported / legacy rows, which may lack the breakpoint M2M link,
    # and rows that contain both initial and retest results.
    existing_entries = all_entries
    retest_entries = all_entries

    context = {
        'isolates': isolates,
        'form': form,
        'whonet_abx_data': whonet_abx_data,
        'whonet_retest_data': whonet_retest_data,
        'existing_entries': existing_entries,
        'retest_entries': retest_entries,
    
    }
    return render(request, 'home/edit.html', context)



#Deleting Data
@login_required(login_url="/login/")
def delete_data(request, id):
    isolate = get_object_or_404(Egasp_Data, pk=id)
    isolate.delete()
    return redirect('show_data')


def link_callback(uri, rel):
    """
    Convert HTML URIs to absolute system paths so xhtml2pdf can access images and static files.
    """
    sUrl = settings.STATIC_URL      # Typically /static/
    sRoot = settings.STATIC_ROOT    # Path to static folder
    mUrl = settings.MEDIA_URL       # Typically /media/
    mRoot = settings.MEDIA_ROOT     # Path to media folder

    if uri.startswith(mUrl):
        path = os.path.join(mRoot, uri.replace(mUrl, ""))
    elif uri.startswith(sUrl):
        path = os.path.join(sRoot, uri.replace(sUrl, ""))
    else:
        return uri  # Absolute URL (http://...)

    if not os.path.isfile(path):
        raise Exception('File not found: %s' % path)

    return path


@login_required(login_url="/login/")
def generate_pdf(request, id):
    # Get the record from the database using the provided ID
    isolate = get_object_or_404(Egasp_Data, pk=id)
    
    # Fetch related antibiotic entries
    antibiotic_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=isolate)

    # Debugging: Print antibiotic entries to verify data
    print("Antibiotic Entries Count:", antibiotic_entries.count())
    for entry in antibiotic_entries:
        print("Antibiotic Entry:", entry.ab_Abx_code, entry.ab_Disk_value, entry.ab_MIC_value, entry.ab_Retest_MIC_operand, entry.ab_Retest_MICValue)

    # Use the static URL for the logo
    logo_path = static("assets/img/brand/arsplogo.jpg")

    # Debugging: Check if the logo file exists
    absolute_logo_path = os.path.join(settings.STATIC_ROOT, "assets/img/brand/arsplogo.jpg").replace("\\", "/").strip()
    if not os.path.exists(absolute_logo_path):
        print(f"Logo file not found at: {absolute_logo_path}")
        logo_path = ""  # Set to None if the file does not exist

    context = {
        'isolate': isolate,
        'antibiotic_entries': antibiotic_entries,
        'now': timezone.now(),  # Add current time to context
        'logo_path': logo_path,  # Use the static URL
    }
    
    # Create a Django response object, and specify content_type as pdf
    response = HttpResponse(content_type='application/pdf')
    
    # Name the PDF for download or preview
    response['Content-Disposition'] = 'filename="Lab_Result_Report.pdf"'
    
    # Find the template and render it
    template_path = 'home/Lab_result.html'
    template = get_template(template_path)
    html = template.render(context)

    # Debugging: Print rendered HTML to verify template rendering
    print("Rendered HTML:", html[:500])  # Print the first 500 characters of the rendered HTML

    # Generate PDF using Pisa
    pisa_status = pisa.CreatePDF(html, dest=response, link_callback=link_callback)

    # Check for errors during PDF generation
    if pisa_status.err:
        print("Pisa Error:", pisa_status.err)
        return HttpResponse(f'Error in generating PDF: {html}')
    
    return response



@login_required(login_url="/login/")
# generate gram stain
def generate_gs(request, id):
    # Get the record from the database using the provided ID
    try:
        isolate = Egasp_Data.objects.get(pk=id)
        antibiotic_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=isolate).order_by('ab_Antibiotic')
    except Egasp_Data.DoesNotExist:
        return HttpResponse("Error: Data not found.", status=404)
    
      # Debugging: Print antibiotic entries to verify data
    print("Antibiotic Entries Count:", antibiotic_entries.count())
    for entry in antibiotic_entries:
        print("Antibiotic Entry:", entry.ab_Abx_code, entry.ab_Disk_value, entry.ab_MIC_value, entry.ab_Retest_MICValue)

     # Use the static URL for the logo
    logo_path = static("assets/img/brand/arsplogo.jpg")

    # Debugging: Check if the logo file exists
    absolute_logo_path = os.path.join(settings.STATIC_ROOT, "assets/img/brand/arsplogo.jpg").replace("\\", "/").strip()
    if not os.path.exists(absolute_logo_path):
        print(f"Logo file not found at: {absolute_logo_path}")
        logo_path = ""  # Set to None if the file does not exist

    # Context data to pass to the template
    context = {
        'isolate': isolate,
        'antibiotic_entries': antibiotic_entries,
        'now': timezone.now(),  # Current timestamp
        'logo_path': logo_path,  # Use the static URL
    }

    # Create a Django response object with PDF content type
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'inline; filename="Gram_Stain_Report.pdf"'

    # Load and render the template
    template_path = 'home/GS_result.html'  # Adjust if needed
    template = get_template(template_path)
    html = template.render(context)

    # Generate PDF using Pisa
    pisa_status = pisa.CreatePDF(html, dest=response, link_callback=link_callback)

    # Check for errors
    if pisa_status.err:
        return HttpResponse(f'Error generating PDF: {html}')

    return response




@login_required(login_url="/login/")
# for Quick search
def search(request):
   query = request.GET.get('q')
   items = Egasp_Data.objects.filter(Egasp_Id__icontains=query).order_by('Egasp_Id')
   return render (request, 'home/search_results.html',{'items': items, 'query':query})



# @login_required(login_url="/login/")
# # FOR DROPDOWN ITEMS (Clinic Code)
# def add_dropdown(request):
#     if request.method == "POST":
#         form = Clinic_Form(request.POST)  
#         if form.is_valid():           
#             form.save()  
#             messages.success(request, 'Added Successfully')
#             return redirect('add_dropdown')  # Redirect after successful POST
            
            
#         else:
#             messages.error(request, 'Error / Adding Unsuccessful')
#             print(form.errors)
#     else:
#         form = Clinic_Form()  # Show an empty form for GET request

#     # Fetch clinic data from the database for dropdown options
#     clinics = ClinicData.objects.all()
    
#     return render(request, 'home/ClinicForm.html', {'form': form, 'clinics': clinics})



# add and edit in one page
@login_required(login_url="/login/")
def add_dropdown(request, pk=None):
    # If pk is provided → EDIT, else ADD
    clinic_instance = None
    if pk:
        clinic_instance = get_object_or_404(ClinicData, pk=pk)

    if request.method == "POST":
        form = Clinic_Form(request.POST, instance=clinic_instance)

        if form.is_valid():
            form.save()
            if pk:
                messages.success(request, "Clinic updated successfully!")
            else:
                messages.success(request, "Clinic added successfully!")
            return redirect('add_dropdown')   # reload page
            
        else:
            messages.error(request, "Error — Please check the form.")
            print(form.errors)

    else:
        form = Clinic_Form(instance=clinic_instance)

    clinics = ClinicData.objects.all()

    return render(
        request,
        "home/ClinicForm.html",
        {
            "form": form,
            "clinics": clinics,
            "edit_mode": pk is not None,
            "clinic_instance": clinic_instance,
        }
    )



@login_required(login_url="/login/")
def delete_dropdown(request, id):
    clinic_items = get_object_or_404(ClinicData, pk=id)
    clinic_items.delete()
    return redirect('clinic_view')

def _settings_list(
    request, queryset, template_name, fields, *,
    tie_breakers=("pk",), boolean_fields=(), numeric_fields=(),
):
    """Filter and sort the complete settings list before selecting a page."""
    query = request.GET.get("q", "").strip()
    if query:
        matches = Q()
        for field in fields:
            if field not in boolean_fields:
                matches |= Q(**{f"{field}__icontains": query})
        boolean_value = {"true": True, "yes": True, "false": False, "no": False}.get(query.casefold())
        if boolean_value is not None:
            for field in boolean_fields:
                matches |= Q(**{field: boolean_value})
        queryset = queryset.filter(matches)

    sort = request.GET.get("sort")
    order = request.GET.get("order")
    if sort not in fields:
        sort, order = fields[0], "asc"
    order = "desc" if order == "desc" else "asc"
    expressions = [F(sort)]
    if sort in numeric_fields:
        # Breakpoint fields can contain numbers, ranges, or notes.
        number = DecimalField(max_digits=60, decimal_places=30)
        expressions.insert(0, Case(
            When(
                Q(**{f"{sort}__regex": r"^\s*[+-]?(\d+(\.\d*)?|\.\d+)\s*$"}),
                then=Cast(F(sort), number),
            ),
        ))
    ordering = [
        expression.desc(nulls_last=True) if order == "desc" else expression.asc(nulls_last=True)
        for expression in expressions
    ]

    page_sizes = ("10", "15", "25", "50", "100")
    page_size = request.GET.get("page_size")
    if page_size not in page_sizes:
        page_size = "15"
    page = Paginator(queryset.order_by(*ordering, *tie_breakers), int(page_size)).get_page(
        request.GET.get("page")
    )

    filters = {"q": query, "page_size": page_size}
    direction = "ascending" if order == "asc" else "descending"
    columns = {}
    for field in fields:
        active = field == sort
        columns[field] = {
            "direction": direction if active else "",
            "url": "?" + urlencode({
                **filters, "sort": field,
                "order": "desc" if active and order == "asc" else "asc",
            }),
        }
    return render(request, template_name, {
        "page_obj": page,
        "settings_query": query,
        "settings_sort": sort,
        "settings_order": order,
        "settings_page_size": page_size,
        "settings_page_sizes": page_sizes,
        "settings_columns": columns,
        "settings_page_query": urlencode({**filters, "sort": sort, "order": order}),
    })


@login_required(login_url="/login/")
def clinic_view(request):
    return _settings_list(request, ClinicData.objects.all(), "home/ClinicView.html",
                          ("ClinicName", "ClinicCode", "PTIDCode"))

@login_required(login_url="/login/")
# auto generate clinic_code based on javascript
def get_clinic_code(request):
    ptid_code = request.GET.get('ptid_code')
    clinic_code = ClinicData.objects.filter(PTIDCode=ptid_code).values_list('ClinicCode', flat=True).first()
    clinic_name = ClinicData.objects.filter(PTIDCode=ptid_code).values_list('ClinicName', flat=True).first()
    return JsonResponse({'clinic_code': clinic_code, 'clinic_name': clinic_name})



@login_required(login_url="/login/")
def add_breakpoints(request, pk=None):
    breakpoint = None  # Initialize breakpoint to avoid UnboundLocalError
    upload_form = Breakpoint_uploadForm()

    if pk:  # Editing an existing breakpoint
        breakpoint = get_object_or_404(BreakpointsTable, pk=pk)
        form = BreakpointsForm(request.POST or None, instance=breakpoint)
        editing = True
    else:  # Adding a new breakpoint
        form = BreakpointsForm(request.POST or None)
        editing = False

    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Update Successful")
            return redirect('breakpoints_view')  # Redirect to avoid form resubmission

    return render(request, 'home/Breakpoints.html', {
        'form': form,
        'editing': editing,  # Pass editing flag to template
        'breakpoint': breakpoint,  # Pass breakpoint even if None
        'upload_form': upload_form,
    })

@login_required(login_url="/login/")
#View existing breakpoints
def breakpoints_view(request):
    return _settings_list(
        request, BreakpointsTable.objects.all(), "home/BreakpointsView.html",
        ("Antibiotic", "Whonet_Abx", "Show", "Retest", "Disk_Abx", "Guidelines",
         "Test_Method", "Potency", "Abx_code", "Tier", "Alert_val", "Alert_cln",
         "R_val", "I_val", "SDD_val", "S_val", "Date_Modified"),
        tie_breakers=("Whonet_Abx", "pk"), boolean_fields=("Show", "Retest", "Disk_Abx"),
        numeric_fields=("Potency", "Alert_val", "Alert_cln", "R_val", "I_val", "SDD_val", "S_val"),
    )

@login_required(login_url="/login/")
#Delete breakpoints
def breakpoints_del(request, id):
    breakpoints = get_object_or_404(BreakpointsTable, pk=id)
    breakpoints.delete()
    return redirect('breakpoints_view')

@login_required(login_url="/login/")
# for uploading and replacing existing breakpoints data
def upload_breakpoints(request):
    if request.method == "POST":
        upload_form = Breakpoint_uploadForm(request.POST, request.FILES)
        if upload_form.is_valid():
            # Save the uploaded file instance
            uploaded_file = upload_form.save()
            file = uploaded_file.File_uploadBP  # Get the actual file field
            print("Uploaded file:", file)  # Debugging statement
            try:
                # Load file into a DataFrame using file's temporary path
                if file.name.endswith('.csv'):
                    df = pd.read_csv(file)  # For CSV files
                    
                elif file.name.endswith('.xlsx'):
                    df = pd.read_excel(file)  # For Excel files

                else:
                    messages.error(request, messages.INFO, 'Unsupported file format. Please upload a CSV or Excel file.')
                    return redirect('upload_breakpoints')

                # Check the DataFrame for debugging
                print(df)
                
                # Check the DataFrame for debugging
                print("DataFrame contents:\n", df.head())  # Print the first few rows

                # Check column and Replace NaN values with empty strings to avoid validation errors
                df.fillna(value={col: "" for col in df.columns}, inplace=True)


                 # Use this to Clear existing records with matching Whonet_Abx values
                whonet_abx_values = df['Whonet_Abx'].unique()
                BreakpointsTable.objects.filter(Whonet_Abx__in=whonet_abx_values).delete()


                # Insert rows into BreakpointsTable
                for _, row in df.iterrows():
                    # Parse Date_Modified if it's present and valid
                    date_modified = None
                    if row.get('Date_Modified'):
                        date_modified = pd.to_datetime(row['Date_Modified'], errors='coerce')
                        if pd.isna(date_modified):
                            date_modified = None

                    # Create a new instance of BreakpointsTable
                    BreakpointsTable.objects.create(
                        Show=bool(row.get('Show', False)),
                        Retest=bool(row.get('Retest', False)),
                        Disk_Abx=bool(row.get('Disk_Abx', False)),
                        Guidelines=row.get('Guidelines', ''),
                        Tier=row.get('Tier', ''),
                        Test_Method=row.get('Test_Method', ''),
                        Potency=row.get('Potency', ''),
                        Abx_code=row.get('Abx_code', ''),
                        Antibiotic=row.get('Antibiotic', ''),
                        Alert_val=row.get('Alert_val',''),
                        Alert_cln=row.get('Alert_cln',''),
                        Whonet_Abx=row.get('Whonet_Abx', ''),
                        R_val=row.get('R_val', ''),
                        I_val=row.get('I_val', ''),
                        SDD_val=row.get('SDD_val', ''),
                        S_val=row.get('S_val', ''),
                        Date_Modified=date_modified,
                    )
                
                messages.success(request, messages.INFO, 'File uploaded and data added successfully to the database!')
                return redirect('breakpoints_view')

            except Exception as e:
                print("Error during processing:", e)  # Debug statement
                messages.error(request, f"Error processing file: {e}")
                return redirect('add_breakpoints')
        else:
            messages.error(request, messages.INFO, "Form is not valid.")

    else:
        upload_form = Breakpoint_uploadForm()

    return render(request, 'home/Breakpoints.html', {'upload_form': upload_form})

@login_required(login_url="/login/")
#for exporting into excel
def export_breakpoints(request):
    objects = BreakpointsTable.objects.all()
    data = []

    for obj in objects:
        data.append({
            "Show": obj.Show,
            "Retest": obj.Retest,
            "Disk_Abx": obj.Disk_Abx,
            "Guidelines": obj.Guidelines,
            "Tier": obj.Tier,
            "Test_Method": obj.Test_Method,
            "Potency": obj.Potency,
            "Abx_code": obj.Abx_code,
            "Antibiotic": obj.Antibiotic,
            "Alert_val": obj.Alert_val,
            "Alert_cln": obj.Alert_cln,
            "Whonet_Abx": obj.Whonet_Abx,
            "R_val": obj.R_val,
            "I_val": obj.I_val,
            "SDD_val": obj.SDD_val,
            "S_val": obj.S_val,
            "Date_Modified": obj.Date_Modified,
        })
    
    # Define file path
    file_path = "Breakpoints_egasp.xlsx"

    # Convert data to DataFrame and save as Excel
    df = pd.DataFrame(data)
    df.to_excel(file_path, index=False)

    # Return the file as a response
    return FileResponse(open(file_path, "rb"), as_attachment=True, filename="Breakpoints_egasp.xlsx")



@login_required(login_url="/login/")
def delete_all_breakpoints(request):
    BreakpointsTable.objects.all().delete()
    messages.success(request, "All records have been deleted successfully.")
    return redirect('breakpoints_view')  # Redirect to the table view


@login_required(login_url="/login/")
def abxentry_view(request):
    entries = AntibioticEntry.objects.filter(ab_Retest_Abx_code__isnull=True)
    abx_data = {}
    abx_codes = set()

    for entry in entries:
        egasp_id = entry.ab_EgaspId
        abx_code = entry.ab_Abx_code  # Only ordinary antibiotic (excluding retest antibiotics)

        # Get all values and interpretations for ordinary antibiotics
        value = entry.ab_Disk_value or entry.ab_MIC_value
        RIS = entry.ab_Disk_RIS or entry.ab_MIC_RIS
        Operand = entry.ab_MIC_operand or None

        if egasp_id not in abx_data:
            abx_data[egasp_id] = {}

        # Store only **ordinary** antibiotic values
        if abx_code:  
            abx_data[egasp_id][abx_code] = {'value': value, 'RIS': RIS, 'Operand': Operand}
            abx_codes.add(abx_code)  # Add only ordinary antibiotics


    context = {
        'abx_data': abx_data,
        'abx_codes': sorted(abx_codes),  # Sorted list of ordinary antibiotics
    }
    
    return render(request, 'home/AntibioticentryView.html', context)


@login_required(login_url="/login/")
# View to display all specimen types
def specimen_list(request):
    return _settings_list(request, SpecimenTypeModel.objects.all(), "home/SpecimenView.html",
                          ("Specimen_name", "Specimen_code"))

@login_required(login_url="/login/")
# View to add or edit a specimen type
def add_specimen(request):
    if request.method == 'POST':
        form = SpecimenTypeForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('add_specimen')  # Redirect after saving
    else:
        form = SpecimenTypeForm()  # Empty form for new specimen
    
    return render(request, 'home/Specimentype.html', {'form': form})

@login_required(login_url="/login/")
# Edit an existing specimen
def edit_specimen(request, pk):
    specimen = get_object_or_404(SpecimenTypeModel, pk=pk)

    if request.method == 'POST':
        form = SpecimenTypeForm(request.POST, instance=specimen)  # Pre-fill with existing data
        if form.is_valid():
            form.save()
            return redirect('specimen_list')  # Redirect after saving
    else:
        form = SpecimenTypeForm(instance=specimen)  # Load existing data
    
    return render(request, 'home/SpecimenEdit.html', {'form': form, 'specimen': specimen})


@login_required(login_url="/login/")
# View to delete a specimen type
def delete_specimen(request, pk):
    specimen = get_object_or_404(SpecimenTypeModel, pk=pk)
    specimen.delete()
    return redirect('specimen_list')



@login_required(login_url="/login/")
def export_Antibioticentry(request):
    objects = AntibioticEntry.objects.all()
    data = []

    for obj in objects:
        data.append({
            "ab_idNumber_egasp": obj.ab_idNumber_egasp.Egasp_Id if obj.ab_idNumber_egasp else None,
            "EgaspId": obj.ab_EgaspId,
            "Antibiotic": obj.ab_Antibiotic,
            "Abx_code": obj.ab_Abx_code,
            "Abx": obj.ab_Abx,
            "Disk_value": obj.ab_Disk_value,
            "Disk_RIS": obj.ab_Disk_RIS,
            "MIC_operand": obj.ab_MIC_operand,
            "MIC_value": obj.ab_MIC_value,
            "MIC_RIS": obj.ab_MIC_RIS,
            "Retest_Antibiotic": obj.ab_Retest_Antibiotic,
            "Retest_Abx_code": obj.ab_Retest_Abx_code,
            "Retest_Abx": obj.ab_Retest_Abx,
            "Retest_DiskValue": obj.ab_Retest_DiskValue,
            "Retest_Disk_RIS": obj.ab_Retest_Disk_RIS,
            "Ret_MIC_Operand": obj.ab_Retest_MIC_operand,
            "Retest_MICValue": obj.ab_Retest_MICValue,
            "Retest_MIC_RIS": obj.ab_Retest_MIC_RIS,
        })
    
    # Define file path
    file_path = "AntibioticEntry_egasp.xlsx"

    # Convert data to DataFrame and save as Excel
    df = pd.DataFrame(data)
    df.to_excel(file_path, index=False)

    # Return the file as a response
    return FileResponse(open(file_path, "rb"), as_attachment=True, filename="AntibioticEntry_egasp.xlsx")


@login_required(login_url="/login/")
#Address Book
#Contact Form not working
def add_contact(request):
    if request.method == "POST":
        form = ContactForm(request.POST)  
        if form.is_valid():           
            form.save()  
            messages.success(request, 'Added Successfully')
            return redirect('add_contact')  # Redirect after successful POST
            
            
        else:
            messages.error(request, 'Error / Adding Unsuccessful')
            print(form.errors)
    else:
        form = ContactForm()  # Show an empty form for GET request

    # Fetch clinic data from the database for dropdown options
    contacts = Clinic_Staff_Details.objects.all()
    
    return render(request, 'home/Contact_Form.html', {'form': form, 'contacts': contacts})


@login_required(login_url="/login/")
def delete_contact(request, id):
    contact_items = get_object_or_404(Clinic_Staff_Details, pk=id)
    contact_items.delete()
    return redirect('contact_view')


# for LAB PERSONNEL
def edit_contact(request, pk):
    contact = get_object_or_404(Clinic_Staff_Details, pk=pk)

    if request.method == 'POST':
        form = ContactForm(request.POST, instance=contact)  # Pre-fill with existing data
        if form.is_valid():
            form.save()
            return redirect('contact_view')  # Redirect after saving
    else:
        form = ContactForm(instance=contact)  # Load existing data
    
    return render(request, 'home/Contact_Edit.html', {'form': form, 'contact': contact})


@login_required(login_url="/login/")
def contact_view(request):
    return _settings_list(
        request, Clinic_Staff_Details.objects.all(), "home/Contact_View.html",
        ("ClinStaff_Name", "ClinStaff_License", "ClinStaff_Designation", "ClinStaff_Contact", "ClinStaff_Email"),
    )


## FOR CLINIC PERSONNEL

def add_clin_pers(request):
    if request.method == "POST":
        form = Clinic_Pers_Form(request.POST)  
        if form.is_valid():           
            form.save()  
            messages.success(request, 'Added Successfully')
            return redirect('view_clin_pers')  # Redirect after successful POST
            
            
        else:
            messages.error(request, 'Error / Adding Unsuccessful')
            print(form.errors)
    else:
        form = Clinic_Pers_Form()  # Show an empty form for GET request

    # Fetch clinic data from the database for dropdown options
    contacts = Clinic_Pers_Other.objects.all()
    
    return render(request, 'home/Clinic_Staff.html', {'form': form, 'contacts': contacts})


@login_required(login_url="/login/")
def view_clin_pers(request):
    return _settings_list(
        request, Clinic_Pers_Other.objects.all(), "home/Clinic_Staff_View.html",
        ("Pers_Name", "Pers_License", "Pers_Designation", "Pers_Contact", "Pers_Email"),
    )


@login_required(login_url="/login/")
def edit_clin_pers(request, pk):
    clinstaff = get_object_or_404(Clinic_Pers_Other, pk=pk)

    if request.method == 'POST':
        form = Clinic_Pers_Form(request.POST, instance=clinstaff)  # Pre-fill with existing data
        if form.is_valid():
            form.save()
            return redirect('view_clin_pers')  # Redirect after saving
    else:
        form = Clinic_Pers_Form(instance=clinstaff)  # Load existing data
    
    return render(request, 'home/Clinic_Staff_Edit.html', {'form': form, 'clinstaff': clinstaff})


@login_required(login_url="/login/")
def delete_clin_pers(request, pk):
    clin_staff_items = get_object_or_404(Clinic_Pers_Other, pk=pk)
    clin_staff_items.delete()
    return redirect('view_clin_pers')


@login_required(login_url="/login/")
def get_clinic_pers_details(request):
    clin_staff_name = request.GET.get('clin_staff_id')  #  contains a name, not an ID
    clin_staff = Clinic_Pers_Other.objects.filter(Pers_Name=clin_staff_name).first()

    if clin_staff:
        return JsonResponse({
            # 'ClinStaff_Telnum': str(lab_staff.ClinStaff_Telnum),  # Convert PhoneNumber to string
            'Pers_Contact': clin_staff.Pers_Contact,  
            'Pers_Email': clin_staff.Pers_Email,
        
        })
    else:
        return JsonResponse({'error': 'Staff not found'}, status=404)








@login_required(login_url="/login/")
def get_clinic_staff_details(request):
    lab_staff_name = request.GET.get('lab_staff_id')  # Actually contains a name, not an ID
    lab_staff = Clinic_Staff_Details.objects.filter(ClinStaff_Name=lab_staff_name).first()

    if lab_staff:
        return JsonResponse({
            # 'ClinStaff_Telnum': str(lab_staff.ClinStaff_Telnum),  # Convert PhoneNumber to string
            'ClinStaff_Contact': lab_staff.ClinStaff_Contact,  # Convert PhoneNumber to string
            'ClinStaff_Email': lab_staff.ClinStaff_Email,
            'ClinStaff_License': lab_staff.ClinStaff_License,
            'ClinStaff_Designation': lab_staff.ClinStaff_Designation
        })
    else:
        return JsonResponse({'error': 'Staff not found'}, status=404)



@login_required(login_url="/login/")
#for province and city fields
def upload_locations(request):
    if request.method == "POST":
        upload_form = LocationUploadForm(request.POST, request.FILES)
        
        if upload_form.is_valid():
            uploaded_file = upload_form.save()
            file = uploaded_file.file  # Get the uploaded file
            
            print("Uploaded file:", file)  # Debugging statement

            try:
                # Load file into a DataFrame based on file type
                if file.name.endswith('.csv'):
                    df = pd.read_csv(file)
                elif file.name.endswith('.xlsx'):
                    df = pd.read_excel(file)
                else:
                    messages.error(request, 'Unsupported file format. Please upload a CSV or Excel file.')
                    return redirect('upload_locations')

                print("DataFrame contents:\n", df.head())  # Debugging statement

                # Fill NaN values to avoid errors
                df.fillna("", inplace=True)

                # Loop through rows and save Provinces and Cities
                for _, row in df.iterrows():
                    provincename = row.get('Province', '').strip()
                    cityname = row.get('City', '').strip()

                    if not provincename or not cityname:
                        continue  # Skip empty rows

                    # Get or create province
                    province, _ = Province.objects.get_or_create(provincename=provincename)

                    # Get or create city linked to the province
                    City.objects.get_or_create(cityname=cityname, province=province)

                messages.success(request, "File uploaded successfully and data added!")
                return redirect('add_location')

            except Exception as e:
                print("Error:", e)
                messages.error(request, f"Error processing file: {e}")
                return redirect('upload_locations')
        else:
            messages.error(request, "Invalid form submission.")

    else:
        upload_form = LocationUploadForm()

    return render(request, 'home/Add_location.html', {'upload_form': upload_form})


@login_required(login_url="/login/")
def add_location(request, id=None):
    provinces = Province.objects.all()  # Renamed 'province' to 'provinces' for clarity
    upload_form = LocationUploadForm()  
    if request.method == "POST":
        form = CityForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Location added successfully!")
            return redirect("add_location")  # Use the correct URL name
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = CityForm()

    return render(request, "home/Add_location.html", {"form": form, "provinces": provinces, "upload_form": upload_form})

@login_required(login_url="/login/")
#used for grouping cities
def get_cities_by_province(request):
    province_id = request.GET.get('province_id')
    cities = City.objects.filter(province_id=province_id).values('id', 'cityname')
    return JsonResponse({'cities': list(cities)})


# def get_cities_by_province(request):
#     province_name = request.GET.get('province_id')  # actually province_name
#     if not province_name:
#         return JsonResponse({'cities': []})

#     cities = City.objects.filter(province__provincename=province_name).values('id', 'cityname')
#     return JsonResponse(list(cities), safe=False)


@login_required(login_url="/login/")
def view_locations(request):
    locations = Province.objects.annotate(
        location_city=F("cities__cityname"), location_city_id=F("cities__pk"),
    )
    return _settings_list(
        request, locations, "home/view_locations.html", ("provincename", "location_city"),
        tie_breakers=("location_city", "pk", "location_city_id"),
    )


@login_required(login_url="/login/")
def delete_cities(request):
    City.objects.all().delete()
    Province.objects.all().delete()
    messages.success(request, "All records have been deleted successfully.")
    return redirect('view_locations')  # Redirect to the table view

@login_required(login_url="/login/")
def delete_city(request, id):
    city_items = get_object_or_404(City, pk=id)
    city_items.delete()
    return redirect('view_locations')

@login_required(login_url="/login/")
def edit_city(request, id):
    city = get_object_or_404(City, pk=id)

    if request.method == "POST":

        cityname = request.POST.get("cityname")
        provincename = request.POST.get("province")

        # Update city
        city.cityname = cityname

        # Update province
        if provincename:
            city.province.provincename = provincename
            city.province.save()

        city.save()

        messages.success(request, "Location updated successfully!")
        return redirect("view_locations")

    upload_form = LocationUploadForm()

    return render(
        request,
        "home/Edit_location.html",
        {
            "city": city,
            "upload_form": upload_form,
            "edit_mode": True,
        },
    )


#download combined table
def is_blank(value):
    return value in [None, '', 0]


# def download_combined_table(request):
#     egasp_data_entries = Egasp_Data.objects.all()

#     # Collect unique antibiotics from both abx and retest
#     unique_abx_codes = set()
#     for abx_code, rt_code in AntibioticEntry.objects.values_list('ab_Abx_code', 'ab_Retest_Abx_code').distinct():
#         if abx_code:
#             unique_abx_codes.add(abx_code)
#         if rt_code:
#             unique_abx_codes.add(rt_code)

#     sorted_antibiotics = sorted(unique_abx_codes)

#     # Pre-check which antibiotics are disk types
#     disk_abx_lookup = {
#         abx: BreakpointsTable.objects.filter(Whonet_Abx=abx, Disk_Abx=True).exists()
#         for abx in sorted_antibiotics
#     }

#     response = HttpResponse(content_type='text/csv; charset=utf-8')
#     response['Content-Disposition'] = 'attachment; filename="combined_table.csv"'
#     response.write('\ufeff')  # UTF-8 BOM
#     writer = csv.writer(response)

#     # Static fields 
#     static_fields = [
#         'Date_of_Entry', 'Date_Modified', 'ID_Number', 'Egasp_Id', 'PTIDCode', 'Laboratory', 'Clinic', 'Consult_Date',
#         'Consult_Type', 'Client_Type', 'Uic_Ptid', 'Clinic_Code', 'ClinicCodeGen', 'First_Name', 'Middle_Name',
#         'Last_Name', 'Suffix', 'Birthdate', 'Age', 'Sex', 'Gender_Identity', 'Gender_Identity_Other',
#         'Occupation', 'Civil_Status', 'Civil_Status_Other', 'Current_Province', 'Current_City', 'Current_Country',
#         'PermAdd_same_CurrAdd', 'Permanent_Province', 'Permanent_City', 'Permanent_Country', 'Other_Country',
#         'Nationality', 'Nationality_Other', 'Travel_History', 'Travel_History_Specify', 'Client_Group',
#         'Client_Group_Other', 'History_Of_Sex_Partner', 'Nationality_Sex_Partner', 'Date_of_Last_Sex',
#         'Nationality_Sex_Partner_Other', 'Number_Of_Sex_Partners', 'Relationship_to_Partners', 'SB_Urethral',
#         'SB_Vaginal', 'SB_Anal_Insertive', 'SB_Oral_Insertive', 'Sharing_of_Sex_Toys', 'SB_Oral_Receptive',
#         'SB_Anal_Receptive', 'SB_Others', 'Sti_None', 'Sti_Hiv', 'Sti_Hepatitis_B', 'Sti_Hepatitis_C',
#         'Sti_NGI', 'Sti_Syphilis', 'Sti_Chlamydia', 'Sti_Anogenital_Warts', 'Sti_Genital_Ulcer', 'Sti_Herpes',
#         'Sti_Other', 'Sti_Trichomoniasis', 'Sti_Mycoplasma_genitalium', 'Sti_Lymphogranuloma', 'Illicit_Drug_Use',
#         'Illicit_Drug_Specify', 'Abx_Use_Prescribed', 'Abx_Use_Prescribed_Specify', 'Abx_Use_Self_Medicated',
#         'Abx_Use_Self_Medicated_Specify', 'Abx_Use_None', 'Abx_Use_Other', 'Abx_Use_Other_Specify',
#         'Route_Oral', 'Route_Injectable_IV', 'Route_Dermal', 'Route_Suppository', 'Route_Other',
#         'Symp_With_Discharge', 'Symp_No', 'Symp_Discharge_Urethra', 'Symp_Discharge_Vagina',
#         'Symp_Discharge_Anus', 'Symp_Discharge_Oropharyngeal', 'Symp_Pain_Lower_Abdomen', 'Symp_Tender_Testicles',
#         'Symp_Painful_Urination', 'Symp_Painful_Intercourse', 'Symp_Rectal_Pain', 'Symp_Other',
#         'Outcome_Of_Follow_Up_Visit', 'Prev_Test_Pos', 'Prev_Test_Pos_Date', 'Result_Test_Cure_Initial',
#         'Result_Test_Cure_Followup', 'NoTOC_Other_Test', 'NoTOC_DatePerformed', 'NoTOC_Result_of_Test',
#         'Patient_Compliance_Antibiotics', 'OtherDrugs_Specify', 'OtherDrugs_Dosage', 'OtherDrugs_Route',
#         'OtherDrugs_Duration', 'Gonorrhea_Treatment', 'Treatment_Outcome', 'Primary_Antibiotic',
#         'Primary_Abx_Other', 'Secondary_Antibiotic', 'Secondary_Abx_Other', 'Notes', 'Clinic_Staff',
#         'Requesting_Physician', 'Telephone_Number', 'Email_Address', 'Date_Accomplished_Clinic',
#         'Date_Requested_Clinic', 'Date_Specimen_Collection', 'Specimen_Code', 'Specimen_Type',
#         'Specimen_Quality', 'Date_Of_Gram_Stain', 'Diagnosis_At_This_Visit', 'Gram_Neg_Intracellular',
#         'Gram_Neg_Extracellular', 'Gs_Presence_Of_Pus_Cells', 'Presence_GN_Intracellular',
#         'Presence_GN_Extracellular', 'GS_Pus_Cells', 'Epithelial_Cells', 'GS_Date_Released', 'GS_Others',
#         'GS_Negative', 'Gs_Gram_neg_diplococcus', 'Gs_NoGram_neg_diplococcus', 'Gs_Not_performed',
#         'Date_Received_in_lab', 'Positive_Culture_Date', 'Culture_Result', 'Growth', 'Growth_span',
#         'Species_Identification', 'Other_species_ID', 'Specimen_Quality_Cs', 'Susceptibility_Testing_Date',
#         'Retested_Mic', 'Confirmation_Ast_Date', 'NAAT_ng', 'NAAT_chl', 'Beta_Lactamase', 'PPng', 'TRng',
#         'Date_Released', 'For_possible_WGS', 'Date_stocked', 'Location', 'abx_code', 'Laboratory_Staff',
#         'Date_Accomplished_ARSP', 'ars_notes', 'ars_license', 'ars_designation', 'Validator_Pers',
#         'Date_Validated_ARSP', 'val_license', 'val_designation', 'Date_Received_DMU', 'ars_dmu_encoder'
#     ]

#     header = static_fields[:]
#     for abx in sorted_antibiotics:
#         header.append(f'{abx}_Val')
#         header.append(f'{abx}_RIS')
#         header.append(f'{abx}_RT_Val')
#         header.append(f'{abx}_RT_RIS')

#     writer.writerow(header)

#     for egasp in egasp_data_entries:
#         row = [getattr(egasp, field, '') for field in static_fields]
#         abx_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=egasp)
#         abx_data = {}

#         for ab in abx_entries:
#             # Initial result
#             if ab.ab_Abx_code:
#                 code = ab.ab_Abx_code
#                 if code not in abx_data:
#                     abx_data[code] = {}
#                 if not is_blank(ab.ab_MIC_value) or not is_blank(ab.ab_Disk_value):
#                     val = ab.ab_Disk_value if not is_blank(ab.ab_Disk_value) else f"{ab.ab_MIC_operand or ''}{ab.ab_MIC_value}"
#                     ris = ab.ab_Disk_RIS or ab.ab_MIC_RIS
#                     abx_data[code].update({
#                         '_Val': val,
#                         '_RIS': ris,
#                     })

#             # Retest result
#             if ab.ab_Retest_Abx_code:
#                 code = ab.ab_Retest_Abx_code
#                 if code not in abx_data:
#                     abx_data[code] = {}
#                 if not is_blank(ab.ab_Retest_MICValue) or not is_blank(ab.ab_Retest_DiskValue):
#                     rt_val = ab.ab_Retest_DiskValue if not is_blank(ab.ab_Retest_DiskValue) else f"{ab.ab_Retest_MIC_operand or ''}{ab.ab_Retest_MICValue}"
#                     rt_ris = ab.ab_Retest_Disk_RIS or ab.ab_Retest_MIC_RIS
#                     abx_data[code].update({
#                         'RT_Val': rt_val,
#                         'RT_RIS': rt_ris,
#                     })

#         # Populate row with antibiotic data
#         for abx in sorted_antibiotics:
#             data = abx_data.get(abx, {})
#             val = data.get('_Val', '')
#             if isinstance(val, (int, float)):
#                 val = format(val, '.3f')
#             rt_val = data.get('RT_Val', '')
#             if isinstance(rt_val, (int, float)):
#                 rt_val = format(rt_val, '.3f')
#             row.extend([val, data.get('_RIS', ''), rt_val, data.get('RT_RIS', '')])

#         writer.writerow(row)

#     return response




# avoid rounding off antibiotic values and keep Decimal values as they are stored

def export_abx_value(value):
    """
    Converts antibiotic values to text without rounding off.
    Keeps Decimal values exactly as stored.
    """
    if is_blank(value):
        return ''

    if isinstance(value, Decimal):
        return format(value, 'f')  # preserves full decimal, avoids scientific notation

    return str(value)


def download_combined_table(request):
    egasp_data_entries = Egasp_Data.objects.all()

    # Collect unique antibiotics from both initial and retest antibiotic codes
    unique_abx_codes = set()

    for abx_code, rt_code in AntibioticEntry.objects.values_list(
        'ab_Abx_code',
        'ab_Retest_Abx_code'
    ).distinct():
        if abx_code:
            unique_abx_codes.add(abx_code)

        if rt_code:
            unique_abx_codes.add(rt_code)

    sorted_antibiotics = sorted(unique_abx_codes)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="combined_table.csv"'

    # UTF-8 BOM so Excel opens it correctly
    response.write('\ufeff')

    writer = csv.writer(response)

    static_fields = [
        'Date_of_Entry', 'Date_Modified', 'ID_Number', 'Egasp_Id', 'PTIDCode', 'Laboratory', 'Clinic', 'Consult_Date',
        'Consult_Type', 'Client_Type', 'Uic_Ptid', 'Clinic_Code', 'ClinicCodeGen', 'First_Name', 'Middle_Name',
        'Last_Name', 'Suffix', 'Birthdate', 'Age', 'Sex', 'Gender_Identity', 'Gender_Identity_Other',
        'Occupation', 'Civil_Status', 'Civil_Status_Other', 'Current_Province', 'Current_City', 'Current_Country',
        'PermAdd_same_CurrAdd', 'Permanent_Province', 'Permanent_City', 'Permanent_Country', 'Other_Country',
        'Nationality', 'Nationality_Other', 'Travel_History', 'Travel_History_Specify', 'Client_Group',
        'Client_Group_Other', 'History_Of_Sex_Partner', 'Nationality_Sex_Partner', 'Date_of_Last_Sex',
        'Nationality_Sex_Partner_Other', 'Number_Of_Sex_Partners', 'Relationship_to_Partners', 'SB_Urethral',
        'SB_Vaginal', 'SB_Anal_Insertive', 'SB_Oral_Insertive', 'Sharing_of_Sex_Toys', 'SB_Oral_Receptive',
        'SB_Anal_Receptive', 'SB_Others', 'Sti_None', 'Sti_Hiv', 'Sti_Hepatitis_B', 'Sti_Hepatitis_C',
        'Sti_NGI', 'Sti_Syphilis', 'Sti_Chlamydia', 'Sti_Anogenital_Warts', 'Sti_Genital_Ulcer', 'Sti_Herpes',
        'Sti_Other', 'Sti_Trichomoniasis', 'Sti_Mycoplasma_genitalium', 'Sti_Lymphogranuloma', 'Illicit_Drug_Use',
        'Illicit_Drug_Specify', 'Abx_Use_Prescribed', 'Abx_Use_Prescribed_Specify', 'Abx_Use_Self_Medicated',
        'Abx_Use_Self_Medicated_Specify', 'Abx_Use_None', 'Abx_Use_Other', 'Abx_Use_Other_Specify',
        'Route_Oral', 'Route_Injectable_IV', 'Route_Dermal', 'Route_Suppository', 'Route_Other',
        'Symp_With_Discharge', 'Symp_No', 'Symp_Discharge_Urethra', 'Symp_Discharge_Vagina',
        'Symp_Discharge_Anus', 'Symp_Discharge_Oropharyngeal', 'Symp_Pain_Lower_Abdomen', 'Symp_Tender_Testicles',
        'Symp_Painful_Urination', 'Symp_Painful_Intercourse', 'Symp_Rectal_Pain', 'Symp_Other',
        'Outcome_Of_Follow_Up_Visit', 'Prev_Test_Pos', 'Prev_Test_Pos_Date', 'Result_Test_Cure_Initial',
        'Result_Test_Cure_Followup', 'NoTOC_Other_Test', 'NoTOC_DatePerformed', 'NoTOC_Result_of_Test',
        'Patient_Compliance_Antibiotics', 'Patient_Compliance_Comment', 'OtherDrugs_Specify', 'OtherDrugs_Dosage', 'OtherDrugs_Route',
        'OtherDrugs_Duration', 'Gonorrhea_Treatment', 'Treatment_Outcome', 'Primary_Antibiotic',
        'Primary_Abx_Other', 'Secondary_Antibiotic', 'Secondary_Abx_Other', 'Notes', 'Clinic_Staff',
        'Requesting_Physician', 'Telephone_Number', 'Email_Address', 'Date_Accomplished_Clinic',
        'Date_Requested_Clinic', 'Date_Specimen_Collection', 'Specimen_Code', 'Specimen_Type',
        'Specimen_Quality', 'Date_Of_Gram_Stain', 'Diagnosis_At_This_Visit', 'Gram_Neg_Intracellular',
        'Gram_Neg_Extracellular', 'Gs_Presence_Of_Pus_Cells', 'Presence_GN_Intracellular',
        'Presence_GN_Extracellular', 'GS_Pus_Cells', 'Epithelial_Cells', 'GS_Date_Released', 'GS_Others',
        'GS_Negative', 'Gs_Gram_neg_diplococcus', 'Gs_NoGram_neg_diplococcus', 'Gs_Not_performed',
        'Date_Received_in_lab', 'Positive_Culture_Date', 'Culture_Result', 'Growth', 'Growth_span',
        'Species_Identification', 'Other_species_ID', 'Specimen_Quality_Cs', 'Susceptibility_Testing_Date',
        'Retested_Mic', 'Confirmation_Ast_Date', 'NAAT_ng', 'NAAT_chl', 'Beta_Lactamase', 'PPng', 'TRng',
        'Date_Released', 'For_possible_WGS', 'Date_stocked', 'Location', 'abx_code', 'Laboratory_Staff',
        'Date_Accomplished_ARSP', 'ars_notes', 'ars_license', 'ars_designation', 'Validator_Pers',
        'Date_Validated_ARSP', 'val_license', 'val_designation', 'Date_Received_DMU', 'ars_dmu_encoder'
    ]

    header = static_fields[:]

    for abx in sorted_antibiotics:
        header.append(f'{abx}_Val')
        header.append(f'{abx}_RIS')
        header.append(f'{abx}_RT_Val')
        header.append(f'{abx}_RT_RIS')

    writer.writerow(header)

    for egasp in egasp_data_entries:
        row = [getattr(egasp, field, '') for field in static_fields]

        abx_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=egasp)

        abx_data = {}

        for ab in abx_entries:

            # Initial antibiotic result
            if ab.ab_Abx_code:
                code = ab.ab_Abx_code

                if code not in abx_data:
                    abx_data[code] = {}

                if not is_blank(ab.ab_MIC_value) or not is_blank(ab.ab_Disk_value):

                    if not is_blank(ab.ab_Disk_value):
                        val = export_abx_value(ab.ab_Disk_value)
                    else:
                        mic_operand = ab.ab_MIC_operand or ''
                        mic_value = export_abx_value(ab.ab_MIC_value)
                        val = f'{mic_operand}{mic_value}'

                    ris = ab.ab_Disk_RIS or ab.ab_MIC_RIS or ''

                    abx_data[code].update({
                        '_Val': val,
                        '_RIS': ris,
                    })

            # Retest antibiotic result
            if ab.ab_Retest_Abx_code:
                code = ab.ab_Retest_Abx_code

                if code not in abx_data:
                    abx_data[code] = {}

                if not is_blank(ab.ab_Retest_MICValue) or not is_blank(ab.ab_Retest_DiskValue):

                    if not is_blank(ab.ab_Retest_DiskValue):
                        rt_val = export_abx_value(ab.ab_Retest_DiskValue)
                    else:
                        rt_mic_operand = ab.ab_Retest_MIC_operand or ''
                        rt_mic_value = export_abx_value(ab.ab_Retest_MICValue)
                        rt_val = f'{rt_mic_operand}{rt_mic_value}'

                    rt_ris = ab.ab_Retest_Disk_RIS or ab.ab_Retest_MIC_RIS or ''

                    abx_data[code].update({
                        'RT_Val': rt_val,
                        'RT_RIS': rt_ris,
                    })

        # Populate row with antibiotic data
        for abx in sorted_antibiotics:
            data = abx_data.get(abx, {})

            val = data.get('_Val', '')
            ris = data.get('_RIS', '')

            rt_val = data.get('RT_Val', '')
            rt_ris = data.get('RT_RIS', '')

            row.extend([val, ris, rt_val, rt_ris])

        writer.writerow(row)

    return response






### download with data range
# def download_date_range_table(request):
#     from_date = request.GET.get('from_date')
#     to_date = request.GET.get('to_date')

#     # Start with all data
#     egasp_data_entries = Egasp_Data.objects.all()

#     # Apply filter before looping
#     if from_date and to_date:
#         try:
#             start_date = datetime.strptime(from_date, "%Y-%m-%d")
#             end_date = datetime.strptime(to_date, "%Y-%m-%d") + timedelta(days=1)

#             # Make sure the datetimes are timezone-aware
#             start_date = timezone.make_aware(start_date, timezone.get_current_timezone())
#             end_date = timezone.make_aware(end_date, timezone.get_current_timezone())

#             print("FILTER RANGE:", start_date, "to", end_date)

#             egasp_data_entries = egasp_data_entries.filter(
#                 Date_of_Entry__gte=start_date,
#                 Date_of_Entry__lt=end_date
#             )
#         except Exception as e:
#             print("Date filter error:", e)

#     # Debug info
#     print("FROM:", from_date)
#     print("TO:", to_date)
#     for egasp in egasp_data_entries:
#         print("ENTRY DATE:", egasp.Date_of_Entry)

#     # Collect unique antibiotics
#     unique_abx_codes = set()
#     for abx_code, rt_code in AntibioticEntry.objects.values_list('ab_Abx_code', 'ab_Retest_Abx_code').distinct():
#         if abx_code:
#             unique_abx_codes.add(abx_code)
#         if rt_code:
#             unique_abx_codes.add(rt_code)
#     sorted_antibiotics = sorted(unique_abx_codes)

#     # Prepare CSV
#     response = HttpResponse(content_type='text/csv; charset=utf-8')
#     response['Content-Disposition'] = 'attachment; filename="combined_table.csv"'
#     response.write('\ufeff')
#     writer = csv.writer(response)

#     # Write header (keep as is)
#     static_fields = [
#         'Date_of_Entry', 'Date_Modified', 'ID_Number', 'Egasp_Id', 'PTIDCode', 'Laboratory', 'Clinic', 'Consult_Date',
#         'Consult_Type', 'Client_Type', 'Uic_Ptid', 'Clinic_Code', 'ClinicCodeGen', 'First_Name', 'Middle_Name',
#         'Last_Name', 'Suffix', 'Birthdate', 'Age', 'Sex', 'Gender_Identity', 'Gender_Identity_Other',
#         'Occupation', 'Civil_Status', 'Civil_Status_Other', 'Current_Province', 'Current_City', 'Current_Country',
#         'PermAdd_same_CurrAdd', 'Permanent_Province', 'Permanent_City', 'Permanent_Country', 'Other_Country',
#         'Nationality', 'Nationality_Other', 'Travel_History', 'Travel_History_Specify', 'Client_Group',
#         'Client_Group_Other', 'History_Of_Sex_Partner', 'Nationality_Sex_Partner', 'Date_of_Last_Sex',
#         'Nationality_Sex_Partner_Other', 'Number_Of_Sex_Partners', 'Relationship_to_Partners', 'SB_Urethral',
#         'SB_Vaginal', 'SB_Anal_Insertive', 'SB_Oral_Insertive', 'Sharing_of_Sex_Toys', 'SB_Oral_Receptive',
#         'SB_Anal_Receptive', 'SB_Others', 'Sti_None', 'Sti_Hiv', 'Sti_Hepatitis_B', 'Sti_Hepatitis_C',
#         'Sti_NGI', 'Sti_Syphilis', 'Sti_Chlamydia', 'Sti_Anogenital_Warts', 'Sti_Genital_Ulcer', 'Sti_Herpes',
#         'Sti_Other', 'Sti_Trichomoniasis', 'Sti_Mycoplasma_genitalium', 'Sti_Lymphogranuloma', 'Illicit_Drug_Use',
#         'Illicit_Drug_Specify', 'Abx_Use_Prescribed', 'Abx_Use_Prescribed_Specify', 'Abx_Use_Self_Medicated',
#         'Abx_Use_Self_Medicated_Specify', 'Abx_Use_None', 'Abx_Use_Other', 'Abx_Use_Other_Specify',
#         'Route_Oral', 'Route_Injectable_IV', 'Route_Dermal', 'Route_Suppository', 'Route_Other',
#         'Symp_With_Discharge', 'Symp_No', 'Symp_Discharge_Urethra', 'Symp_Discharge_Vagina',
#         'Symp_Discharge_Anus', 'Symp_Discharge_Oropharyngeal', 'Symp_Pain_Lower_Abdomen', 'Symp_Tender_Testicles',
#         'Symp_Painful_Urination', 'Symp_Painful_Intercourse', 'Symp_Rectal_Pain', 'Symp_Other',
#         'Outcome_Of_Follow_Up_Visit', 'Prev_Test_Pos', 'Prev_Test_Pos_Date', 'Result_Test_Cure_Initial',
#         'Result_Test_Cure_Followup', 'NoTOC_Other_Test', 'NoTOC_DatePerformed', 'NoTOC_Result_of_Test',
#         'Patient_Compliance_Antibiotics', 'OtherDrugs_Specify', 'OtherDrugs_Dosage', 'OtherDrugs_Route',
#         'OtherDrugs_Duration', 'Gonorrhea_Treatment', 'Treatment_Outcome', 'Primary_Antibiotic',
#         'Primary_Abx_Other', 'Secondary_Antibiotic', 'Secondary_Abx_Other', 'Notes', 'Clinic_Staff',
#         'Requesting_Physician', 'Telephone_Number', 'Email_Address', 'Date_Accomplished_Clinic',
#         'Date_Requested_Clinic', 'Date_Specimen_Collection', 'Specimen_Code', 'Specimen_Type',
#         'Specimen_Quality', 'Date_Of_Gram_Stain', 'Diagnosis_At_This_Visit', 'Gram_Neg_Intracellular',
#         'Gram_Neg_Extracellular', 'Gs_Presence_Of_Pus_Cells', 'Presence_GN_Intracellular',
#         'Presence_GN_Extracellular', 'GS_Pus_Cells', 'Epithelial_Cells', 'GS_Date_Released', 'GS_Others',
#         'GS_Negative', 'Gs_Gram_neg_diplococcus', 'Gs_NoGram_neg_diplococcus', 'Gs_Not_performed',
#         'Date_Received_in_lab', 'Positive_Culture_Date', 'Culture_Result', 'Growth', 'Growth_span',
#         'Species_Identification', 'Other_species_ID', 'Specimen_Quality_Cs', 'Susceptibility_Testing_Date',
#         'Retested_Mic', 'Confirmation_Ast_Date', 'NAAT_ng', 'NAAT_chl', 'Beta_Lactamase', 'PPng', 'TRng',
#         'Date_Released', 'For_possible_WGS', 'Date_stocked', 'Location', 'abx_code', 'Laboratory_Staff',
#         'Date_Accomplished_ARSP', 'ars_notes', 'ars_license', 'ars_designation', 'Validator_Pers',
#         'Date_Validated_ARSP', 'val_license', 'val_designation', 'Date_Received_DMU', 'ars_dmu_encoder'
#     ]

#     header = static_fields[:]
#     for abx in sorted_antibiotics:
#         header.extend([f'{abx}_Val', f'{abx}_RIS', f'{abx}_RT_Val', f'{abx}_RT_RIS'])
#     writer.writerow(header)

#     # Write rows
#     for egasp in egasp_data_entries:
#         row = [getattr(egasp, field, '') for field in static_fields]
#         abx_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=egasp)
#         abx_data = {}

#         for ab in abx_entries:
#             if ab.ab_Abx_code:
#                 code = ab.ab_Abx_code
#                 abx_data.setdefault(code, {})
#                 val = ab.ab_Disk_value or f"{ab.ab_MIC_operand or ''}{ab.ab_MIC_value}"
#                 ris = ab.ab_Disk_RIS or ab.ab_MIC_RIS
#                 abx_data[code].update({'_Val': val, '_RIS': ris})

#             if ab.ab_Retest_Abx_code:
#                 code = ab.ab_Retest_Abx_code
#                 abx_data.setdefault(code, {})
#                 rt_val = ab.ab_Retest_DiskValue or f"{ab.ab_Retest_MIC_operand or ''}{ab.ab_Retest_MICValue}"
#                 rt_ris = ab.ab_Retest_Disk_RIS or ab.ab_Retest_MIC_RIS
#                 abx_data[code].update({'RT_Val': rt_val, 'RT_RIS': rt_ris})

#         for abx in sorted_antibiotics:
#             data = abx_data.get(abx, {})
#             val = data.get('_Val', '')
#             rt_val = data.get('RT_Val', '')
#             row.extend([
#                 format(val, '.3f') if isinstance(val, (int, float)) else val,
#                 data.get('_RIS', ''),
#                 format(rt_val, '.3f') if isinstance(rt_val, (int, float)) else rt_val,
#                 data.get('RT_RIS', '')
#             ])

#         writer.writerow(row)

#     return response



# avoid rounding off antibiotic values and keep Decimal values as they are stored


def export_abx_value(value):
    """
    Converts antibiotic values to text without rounding off.
    Keeps Decimal values exactly as stored.
    """
    if is_blank(value):
        return ''

    if isinstance(value, Decimal):
        return format(value, 'f')  # keeps full decimal value, avoids scientific notation

    return str(value)


def download_date_range_table(request):
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')

    # Start with all data
    egasp_data_entries = Egasp_Data.objects.all()

    # Apply date filter before looping
    if from_date and to_date:
        try:
            start_date = datetime.strptime(from_date, "%Y-%m-%d")
            end_date = datetime.strptime(to_date, "%Y-%m-%d") + timedelta(days=1)

            # Make sure the datetimes are timezone-aware
            start_date = timezone.make_aware(start_date, timezone.get_current_timezone())
            end_date = timezone.make_aware(end_date, timezone.get_current_timezone())

            print("FILTER RANGE:", start_date, "to", end_date)

            egasp_data_entries = egasp_data_entries.filter(
                Date_of_Entry__gte=start_date,
                Date_of_Entry__lt=end_date
            )

        except Exception as e:
            print("Date filter error:", e)

    # Debug info
    print("FROM:", from_date)
    print("TO:", to_date)

    for egasp in egasp_data_entries:
        print("ENTRY DATE:", egasp.Date_of_Entry)

    # Collect unique antibiotics from both initial and retest antibiotic codes
    unique_abx_codes = set()

    for abx_code, rt_code in AntibioticEntry.objects.values_list(
        'ab_Abx_code',
        'ab_Retest_Abx_code'
    ).distinct():
        if abx_code:
            unique_abx_codes.add(abx_code)

        if rt_code:
            unique_abx_codes.add(rt_code)

    sorted_antibiotics = sorted(unique_abx_codes)

    # Prepare CSV
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="combined_table.csv"'

    # UTF-8 BOM so Excel opens the CSV correctly
    response.write('\ufeff')

    writer = csv.writer(response)

    static_fields = [
        'Date_of_Entry', 'Date_Modified', 'ID_Number', 'Egasp_Id', 'PTIDCode', 'Laboratory', 'Clinic', 'Consult_Date',
        'Consult_Type', 'Client_Type', 'Uic_Ptid', 'Clinic_Code', 'ClinicCodeGen', 'First_Name', 'Middle_Name',
        'Last_Name', 'Suffix', 'Birthdate', 'Age', 'Sex', 'Gender_Identity', 'Gender_Identity_Other',
        'Occupation', 'Civil_Status', 'Civil_Status_Other', 'Current_Province', 'Current_City', 'Current_Country',
        'PermAdd_same_CurrAdd', 'Permanent_Province', 'Permanent_City', 'Permanent_Country', 'Other_Country',
        'Nationality', 'Nationality_Other', 'Travel_History', 'Travel_History_Specify', 'Client_Group',
        'Client_Group_Other', 'History_Of_Sex_Partner', 'Nationality_Sex_Partner', 'Date_of_Last_Sex',
        'Nationality_Sex_Partner_Other', 'Number_Of_Sex_Partners', 'Relationship_to_Partners', 'SB_Urethral',
        'SB_Vaginal', 'SB_Anal_Insertive', 'SB_Oral_Insertive', 'Sharing_of_Sex_Toys', 'SB_Oral_Receptive',
        'SB_Anal_Receptive', 'SB_Others', 'Sti_None', 'Sti_Hiv', 'Sti_Hepatitis_B', 'Sti_Hepatitis_C',
        'Sti_NGI', 'Sti_Syphilis', 'Sti_Chlamydia', 'Sti_Anogenital_Warts', 'Sti_Genital_Ulcer', 'Sti_Herpes',
        'Sti_Other', 'Sti_Trichomoniasis', 'Sti_Mycoplasma_genitalium', 'Sti_Lymphogranuloma', 'Illicit_Drug_Use',
        'Illicit_Drug_Specify', 'Abx_Use_Prescribed', 'Abx_Use_Prescribed_Specify', 'Abx_Use_Self_Medicated',
        'Abx_Use_Self_Medicated_Specify', 'Abx_Use_None', 'Abx_Use_Other', 'Abx_Use_Other_Specify',
        'Route_Oral', 'Route_Injectable_IV', 'Route_Dermal', 'Route_Suppository', 'Route_Other',
        'Symp_With_Discharge', 'Symp_No', 'Symp_Discharge_Urethra', 'Symp_Discharge_Vagina',
        'Symp_Discharge_Anus', 'Symp_Discharge_Oropharyngeal', 'Symp_Pain_Lower_Abdomen', 'Symp_Tender_Testicles',
        'Symp_Painful_Urination', 'Symp_Painful_Intercourse', 'Symp_Rectal_Pain', 'Symp_Other',
        'Outcome_Of_Follow_Up_Visit', 'Prev_Test_Pos', 'Prev_Test_Pos_Date', 'Result_Test_Cure_Initial',
        'Result_Test_Cure_Followup', 'NoTOC_Other_Test', 'NoTOC_DatePerformed', 'NoTOC_Result_of_Test',
        'Patient_Compliance_Antibiotics', 'OtherDrugs_Specify', 'OtherDrugs_Dosage', 'OtherDrugs_Route',
        'OtherDrugs_Duration', 'Gonorrhea_Treatment', 'Treatment_Outcome', 'Primary_Antibiotic',
        'Primary_Abx_Other', 'Secondary_Antibiotic', 'Secondary_Abx_Other', 'Notes', 'Clinic_Staff',
        'Requesting_Physician', 'Telephone_Number', 'Email_Address', 'Date_Accomplished_Clinic',
        'Date_Requested_Clinic', 'Date_Specimen_Collection', 'Specimen_Code', 'Specimen_Type',
        'Specimen_Quality', 'Date_Of_Gram_Stain', 'Diagnosis_At_This_Visit', 'Gram_Neg_Intracellular',
        'Gram_Neg_Extracellular', 'Gs_Presence_Of_Pus_Cells', 'Presence_GN_Intracellular',
        'Presence_GN_Extracellular', 'GS_Pus_Cells', 'Epithelial_Cells', 'GS_Date_Released', 'GS_Others',
        'GS_Negative', 'Gs_Gram_neg_diplococcus', 'Gs_NoGram_neg_diplococcus', 'Gs_Not_performed',
        'Date_Received_in_lab', 'Positive_Culture_Date', 'Culture_Result', 'Growth', 'Growth_span',
        'Species_Identification', 'Other_species_ID', 'Specimen_Quality_Cs', 'Susceptibility_Testing_Date',
        'Retested_Mic', 'Confirmation_Ast_Date', 'NAAT_ng', 'NAAT_chl', 'Beta_Lactamase', 'PPng', 'TRng',
        'Date_Released', 'For_possible_WGS', 'Date_stocked', 'Location', 'abx_code', 'Laboratory_Staff',
        'Date_Accomplished_ARSP', 'ars_notes', 'ars_license', 'ars_designation', 'Validator_Pers',
        'Date_Validated_ARSP', 'val_license', 'val_designation', 'Date_Received_DMU', 'ars_dmu_encoder'
    ]

    # Write header
    header = static_fields[:]

    for abx in sorted_antibiotics:
        header.extend([
            f'{abx}_Val',
            f'{abx}_RIS',
            f'{abx}_RT_Val',
            f'{abx}_RT_RIS'
        ])

    writer.writerow(header)

    # Write rows
    for egasp in egasp_data_entries:
        row = [getattr(egasp, field, '') for field in static_fields]

        abx_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=egasp)

        abx_data = {}

        for ab in abx_entries:

            # Initial antibiotic result
            if ab.ab_Abx_code:
                code = ab.ab_Abx_code
                abx_data.setdefault(code, {})

                if not is_blank(ab.ab_Disk_value):
                    val = export_abx_value(ab.ab_Disk_value)

                elif not is_blank(ab.ab_MIC_value):
                    mic_operand = ab.ab_MIC_operand or ''
                    mic_value = export_abx_value(ab.ab_MIC_value)
                    val = f'{mic_operand}{mic_value}'

                else:
                    val = ''

                ris = ab.ab_Disk_RIS or ab.ab_MIC_RIS or ''

                if not is_blank(val) or not is_blank(ris):
                    abx_data[code].update({
                        '_Val': val,
                        '_RIS': ris,
                    })

            # Retest antibiotic result
            if ab.ab_Retest_Abx_code:
                code = ab.ab_Retest_Abx_code
                abx_data.setdefault(code, {})

                if not is_blank(ab.ab_Retest_DiskValue):
                    rt_val = export_abx_value(ab.ab_Retest_DiskValue)

                elif not is_blank(ab.ab_Retest_MICValue):
                    rt_mic_operand = ab.ab_Retest_MIC_operand or ''
                    rt_mic_value = export_abx_value(ab.ab_Retest_MICValue)
                    rt_val = f'{rt_mic_operand}{rt_mic_value}'

                else:
                    rt_val = ''

                rt_ris = ab.ab_Retest_Disk_RIS or ab.ab_Retest_MIC_RIS or ''

                if not is_blank(rt_val) or not is_blank(rt_ris):
                    abx_data[code].update({
                        'RT_Val': rt_val,
                        'RT_RIS': rt_ris,
                    })

        # Populate antibiotic columns
        for abx in sorted_antibiotics:
            data = abx_data.get(abx, {})

            val = export_abx_value(data.get('_Val', ''))
            ris = data.get('_RIS', '')

            rt_val = export_abx_value(data.get('RT_Val', ''))
            rt_ris = data.get('RT_RIS', '')

            row.extend([
                val,
                ris,
                rt_val,
                rt_ris
            ])

        writer.writerow(row)

    return response


# @login_required(login_url="/login/")
# #download combined table
# def download_combined_table(request):
#     egasp_data_entries = Egasp_Data.objects.all()

#     # Collect unique antibiotics from both abx and retest
#     unique_abx_codes = set()
#     for abx_code, rt_code in AntibioticEntry.objects.values_list('ab_Abx_code', 'ab_Retest_Abx_code').distinct():
#         if abx_code:
#             unique_abx_codes.add(abx_code)
#         if rt_code:
#             unique_abx_codes.add(rt_code)

#     sorted_antibiotics = sorted(unique_abx_codes)

#     # Pre-check which antibiotics are disk types
#     disk_abx_lookup = {
#         abx: BreakpointsTable.objects.filter(Whonet_Abx=abx, Disk_Abx=True).exists()
#         for abx in sorted_antibiotics
#     }

#     response = HttpResponse(content_type='text/csv; charset=utf-8')
#     response['Content-Disposition'] = 'attachment; filename="combined_table.csv"'
#     response.write('\ufeff')
#     writer = csv.writer(response)

#     # Static column headers
#     static_fields = [
#     'Date_of_Entry', 'ID_Number', 'Egasp_Id', 'PTIDCode', 'Laboratory', 'Clinic', 'Consult_Date',
#     'Consult_Type', 'Client_Type', 'Uic_Ptid', 'Clinic_Code', 'ClinicCodeGen', 'First_Name', 'Middle_Name',
#     'Last_Name', 'Suffix', 'Birthdate', 'Age', 'Sex', 'Gender_Identity', 'Gender_Identity_Other',
#     'Occupation', 'Civil_Status', 'Civil_Status_Other', 'Current_Province', 'Current_City', 'Current_Country',
#     'PermAdd_same_CurrAdd', 'Permanent_Province', 'Permanent_City', 'Permanent_Country', 'Other_Country',
#     'Nationality', 'Nationality_Other', 'Travel_History', 'Travel_History_Specify', 'Client_Group',
#     'Client_Group_Other', 'History_Of_Sex_Partner', 'Nationality_Sex_Partner', 'Date_of_Last_Sex',
#     'Nationality_Sex_Partner_Other', 'Number_Of_Sex_Partners', 'Relationship_to_Partners', 'SB_Urethral',
#     'SB_Vaginal', 'SB_Anal_Insertive', 'SB_Oral_Insertive', 'Sharing_of_Sex_Toys', 'SB_Oral_Receptive',
#     'SB_Anal_Receptive', 'SB_Others', 'Sti_None', 'Sti_Hiv', 'Sti_Hepatitis_B', 'Sti_Hepatitis_C',
#     'Sti_NGI', 'Sti_Syphilis', 'Sti_Chlamydia', 'Sti_Anogenital_Warts', 'Sti_Genital_Ulcer', 'Sti_Herpes',
#     'Sti_Other', 'Sti_Trichomoniasis', 'Sti_Mycoplasma_genitalium', 'Sti_Lymphogranuloma', 'Illicit_Drug_Use',
#     'Illicit_Drug_Specify', 'Abx_Use_Prescribed', 'Abx_Use_Prescribed_Specify', 'Abx_Use_Self_Medicated',
#     'Abx_Use_Self_Medicated_Specify', 'Abx_Use_None', 'Abx_Use_Other', 'Abx_Use_Other_Specify',
#     'Route_Oral', 'Route_Injectable_IV', 'Route_Dermal', 'Route_Suppository', 'Route_Other',
#     'Symp_With_Discharge', 'Symp_No', 'Symp_Discharge_Urethra', 'Symp_Discharge_Vagina',
#     'Symp_Discharge_Anus', 'Symp_Discharge_Oropharyngeal', 'Symp_Pain_Lower_Abdomen', 'Symp_Tender_Testicles',
#     'Symp_Painful_Urination', 'Symp_Painful_Intercourse', 'Symp_Rectal_Pain', 'Symp_Other',
#     'Outcome_Of_Follow_Up_Visit', 'Prev_Test_Pos', 'Prev_Test_Pos_Date', 'Result_Test_Cure_Initial',
#     'Result_Test_Cure_Followup', 'NoTOC_Other_Test', 'NoTOC_DatePerformed', 'NoTOC_Result_of_Test',
#     'Patient_Compliance_Antibiotics', 'OtherDrugs_Specify', 'OtherDrugs_Dosage', 'OtherDrugs_Route',
#     'OtherDrugs_Duration', 'Gonorrhea_Treatment', 'Treatment_Outcome', 'Primary_Antibiotic',
#     'Primary_Abx_Other', 'Secondary_Antibiotic', 'Secondary_Abx_Other', 'Notes', 'Clinic_Staff',
#     'Requesting_Physician', 'Telephone_Number', 'Email_Address', 'Date_Accomplished_Clinic',
#     'Date_Requested_Clinic', 'Date_Specimen_Collection', 'Specimen_Code', 'Specimen_Type',
#     'Specimen_Quality', 'Date_Of_Gram_Stain', 'Diagnosis_At_This_Visit', 'Gram_Neg_Intracellular',
#     'Gram_Neg_Extracellular', 'Gs_Presence_Of_Pus_Cells', 'Presence_GN_Intracellular',
#     'Presence_GN_Extracellular', 'GS_Pus_Cells', 'Epithelial_Cells', 'GS_Date_Released', 'GS_Others',
#     'GS_Negative', 'Gs_Gram_neg_diplococcus', 'Gs_NoGram_neg_diplococcus', 'Gs_Not_performed',
#     'Date_Received_in_lab', 'Positive_Culture_Date', 'Culture_Result', 'Growth', 'Growth_span',
#     'Species_Identification', 'Other_species_ID', 'Specimen_Quality_Cs', 'Susceptibility_Testing_Date',
#     'Retested_Mic', 'Confirmation_Ast_Date', 'NAAT_ng', 'NAAT_chl', 'Beta_Lactamase', 'PPng', 'TRng',
#     'Date_Released', 'For_possible_WGS', 'Date_stocked', 'Location', 'abx_code', 'Laboratory_Staff',
#     'Date_Accomplished_ARSP', 'ars_notes', 'ars_license', 'ars_designation', 'Validator_Pers',
#     'Date_Validated_ARSP', 'val_license', 'val_designation'
# ]

#     header = [
#         'Date_of_Entry', 'ID_Number', 'Egasp_Id', 'PTIDCode', 'Laboratory', 'Clinic', 'Consult_Date',
#         'Consult_Type', 'Client_Type', 'Uic_Ptid', 'Clinic_Code', 'ClinicCodeGen', 'First_Name', 'Middle_Name',
#         'Last_Name', 'Suffix', 'Birthdate', 'Age', 'Sex', 'Gender_Identity', 'Gender_Identity_Other',
#         'Occupation', 'Civil_Status', 'Civil_Status_Other', 'Current_Province', 'Current_City', 'Current_Country',
#         'PermAdd_same_CurrAdd', 'Permanent_Province', 'Permanent_City', 'Permanent_Country', 'Other_Country',
#         'Nationality', 'Nationality_Other', 'Travel_History', 'Travel_History_Specify', 'Client_Group',
#         'Client_Group_Other', 'History_Of_Sex_Partner', 'Nationality_Sex_Partner', 'Date_of_Last_Sex',
#         'Nationality_Sex_Partner_Other', 'Number_Of_Sex_Partners', 'Relationship_to_Partners', 'SB_Urethral',
#         'SB_Vaginal', 'SB_Anal_Insertive', 'SB_Oral_Insertive', 'Sharing_of_Sex_Toys', 'SB_Oral_Receptive',
#         'SB_Anal_Receptive', 'SB_Others', 'Sti_None', 'Sti_Hiv', 'Sti_Hepatitis_B', 'Sti_Hepatitis_C',
#         'Sti_NGI', 'Sti_Syphilis', 'Sti_Chlamydia', 'Sti_Anogenital_Warts', 'Sti_Genital_Ulcer', 'Sti_Herpes',
#         'Sti_Other', 'Sti_Trichomoniasis', 'Sti_Mycoplasma_genitalium', 'Sti_Lymphogranuloma', 'Illicit_Drug_Use',
#         'Illicit_Drug_Specify', 'Abx_Use_Prescribed', 'Abx_Use_Prescribed_Specify', 'Abx_Use_Self_Medicated',
#         'Abx_Use_Self_Medicated_Specify', 'Abx_Use_None', 'Abx_Use_Other', 'Abx_Use_Other_Specify',
#         'Route_Oral', 'Route_Injectable_IV', 'Route_Dermal', 'Route_Suppository', 'Route_Other',
#         'Symp_With_Discharge', 'Symp_No', 'Symp_Discharge_Urethra', 'Symp_Discharge_Vagina',
#         'Symp_Discharge_Anus', 'Symp_Discharge_Oropharyngeal', 'Symp_Pain_Lower_Abdomen', 'Symp_Tender_Testicles',
#         'Symp_Painful_Urination', 'Symp_Painful_Intercourse', 'Symp_Rectal_Pain', 'Symp_Other',
#         'Outcome_Of_Follow_Up_Visit', 'Prev_Test_Pos', 'Prev_Test_Pos_Date', 'Result_Test_Cure_Initial',
#         'Result_Test_Cure_Followup', 'NoTOC_Other_Test', 'NoTOC_DatePerformed', 'NoTOC_Result_of_Test',
#         'Patient_Compliance_Antibiotics', 'OtherDrugs_Specify', 'OtherDrugs_Dosage', 'OtherDrugs_Route',
#         'OtherDrugs_Duration', 'Gonorrhea_Treatment', 'Treatment_Outcome', 'Primary_Antibiotic',
#         'Primary_Abx_Other', 'Secondary_Antibiotic', 'Secondary_Abx_Other', 'Notes', 'Clinic_Staff',
#         'Requesting_Physician', 'Telephone_Number', 'Email_Address', 'Date_Accomplished_Clinic',
#         'Date_Requested_Clinic', 'Date_Specimen_Collection', 'Specimen_Code', 'Specimen_Type',
#         'Specimen_Quality', 'Date_Of_Gram_Stain', 'Diagnosis_At_This_Visit', 'Gram_Neg_Intracellular',
#         'Gram_Neg_Extracellular', 'Gs_Presence_Of_Pus_Cells', 'Presence_GN_Intracellular',
#         'Presence_GN_Extracellular', 'GS_Pus_Cells', 'Epithelial_Cells', 'GS_Date_Released', 'GS_Others',
#         'GS_Negative', 'Gs_Gram_neg_diplococcus', 'Gs_NoGram_neg_diplococcus', 'Gs_Not_performed',
#         'Date_Received_in_lab', 'Positive_Culture_Date', 'Culture_Result', 'Growth', 'Growth_span',
#         'Species_Identification', 'Other_species_ID', 'Specimen_Quality_Cs', 'Susceptibility_Testing_Date',
#         'Retested_Mic', 'Confirmation_Ast_Date', 'NAAT_ng', 'NAAT_chl', 'Beta_Lactamase', 'PPng', 'TRng',
#         'Date_Released', 'For_possible_WGS', 'Date_stocked', 'Location', 'abx_code', 'Laboratory_Staff',
#         'Date_Accomplished_ARSP', 'ars_notes', 'ars_license', 'ars_designation', 'Validator_Pers',
#         'Date_Validated_ARSP', 'val_license', 'val_designation'
#     ]

#     for abx in sorted_antibiotics:
#         if not disk_abx_lookup[abx]:
#             header.append(f'{abx}_Op')
#         header.append(f'{abx}_Val')
#         header.append(f'{abx}_RIS')
#         if not disk_abx_lookup[abx]:
#             header.append(f'{abx}_RT_Op')
#         header.append(f'{abx}_RT_Val')
#         header.append(f'{abx}_RT_RIS')

#     writer.writerow(header)

#     for egasp in egasp_data_entries:
#         row = [getattr(egasp, field, '') for field in static_fields]


#         # Collect antibiotic results
#         abx_entries = AntibioticEntry.objects.filter(ab_idNumber_egasp=egasp)
#         abx_data = {}

#         for ab in abx_entries:
#             # Initial
#             if ab.ab_Abx_code:
#                 code = ab.ab_Abx_code
#                 if code not in abx_data:
#                     abx_data[code] = {}
#                 abx_data[code].update({
#                     '_Val': ab.ab_Disk_value or ab.ab_MIC_value,
#                     '_RIS': ab.ab_Disk_RIS or ab.ab_MIC_RIS,
#                     '_Op': ab.ab_MIC_operand or '',
#                 })

#             # Retest
#             if ab.ab_Retest_Abx_code:
#                 code = ab.ab_Retest_Abx_code
#                 if code not in abx_data:
#                     abx_data[code] = {}
#                 abx_data[code].update({
#                     'RT_Val': ab.ab_Retest_DiskValue or ab.ab_Retest_MICValue,
#                     'RT_RIS': ab.ab_Retest_Disk_RIS or ab.ab_Retest_MIC_RIS,
#                     'RT_Op': ab.ab_Retest_MIC_operand or '',
#                 })

#         # Add antibiotic data to row
#         for abx in sorted_antibiotics:
#             is_disk = disk_abx_lookup[abx]
#             data = abx_data.get(abx, {})
#             if not is_disk:
#                 row.append(data.get('_Op', ''))
#             val = data.get('_Val', '')
#             if isinstance(val, (int, float)):
#                 val = format(val, '.3f')
#             row.append(val)
#             row.append(data.get('_RIS', ''))
#             if not is_disk:
#                 row.append(data.get('RT_Op', ''))
#             rt_val = data.get('RT_Val', '')
#             if isinstance(rt_val, (int, float)):
#                 rt_val = format(rt_val, '.3f')
#             row.append(rt_val)
#             row.append(data.get('RT_RIS', ''))

#         writer.writerow(row)

#     return response



#upload egasp data

def get_fk_province(name):
    """Returns Province object or None."""
    if not name or name.strip() in ["", "n/a", "NA", None]:
        return None
    return Province.objects.filter(provincename__iexact=name.strip()).first()


def get_fk_city(name, province_obj=None):
    """Returns City object or None. Optionally filter by Province."""
    if not name or name.strip() in ["", "n/a", "NA", None]:
        return None
    
    qs = City.objects.filter(cityname__iexact=name.strip())
    if province_obj:
        qs = qs.filter(province=province_obj)
    return qs.first()


# def upload_egasp(request):
#     if request.method == "POST":
#         form = EgaspUploadForm(request.POST, request.FILES)
#         if form.is_valid():
#             file = request.FILES['file']

#             decoded = file.read().decode("utf-8").splitlines()
#             reader = csv.DictReader(decoded)

#             count = 0
#             errors = 0

#             for row in reader:
#                 try:
#                     # ------------------------------------
#                     #   AUTO-MAP PROVINCE & CITY FK
#                     # ------------------------------------
#                     current_province_fk = get_fk_province(row.get("Current_Province"))
#                     permanent_province_fk = get_fk_province(row.get("Permanent_Province"))

#                     current_city_fk = get_fk_city(
#                         row.get("Current_City"), 
#                         province_obj=current_province_fk
#                     )

#                     permanent_city_fk = get_fk_city(
#                         row.get("Permanent_City"),
#                         province_obj=permanent_province_fk
#                     )

#                     # ------------------------------------
#                     #   CREATE EGASP DATA ENTRY
#                     # ------------------------------------
#                     entry = Egasp_Data(

#                         # --- BASIC INFORMATION ---
#                         # Date_of_Entry is auto_now=True → DO NOT SET IT
#                         ID_Number = row.get("ID_Number") or "",
#                         Egasp_Id = row.get("Egasp_Id") or "",
#                         PTIDCode = row.get("PTIDCode") or "",
#                         Laboratory = row.get("Laboratory") or "Research Institute for Tropical Medicine",
#                         Clinic = row.get("Clinic") or "",
#                         Consult_Date = clean_date(row.get("Consult_Date")),
#                         Consult_Type = row.get("Consult_Type") or "",
#                         Client_Type = row.get("Client_Type") or "",
#                         Uic_Ptid = row.get("Uic_Ptid") or "",
#                         Clinic_Code = row.get("Clinic_Code") or "",
#                         ClinicCodeGen = row.get("ClinicCodeGen") or "",

#                         # --- PATIENT DETAILS ---
#                         First_Name = row.get("First_Name") or "",
#                         Middle_Name = row.get("Middle_Name") or "",
#                         Last_Name = row.get("Last_Name") or "",
#                         Suffix = row.get("Suffix") or "",
#                         Birthdate = clean_date(row.get("Birthdate")),
#                         Age = row.get("Age") or "",
#                         Sex = row.get("Sex") or "",
#                         Gender_Identity = row.get("Gender_Identity") or "",
#                         Gender_Identity_Other = row.get("Gender_Identity_Other") or "n/a",
#                         Occupation = row.get("Occupation") or "",
#                         Civil_Status = row.get("Civil_Status") or "",
#                         Civil_Status_Other = row.get("Civil_Status_Other") or "n/a",

#                         # --- ADDRESS ---
#                         Current_Province = row.get("Current_Province") or "",
#                         Current_City = row.get("Current_City") or "",
#                         Permanent_Province = row.get("Permanent_Province") or "",
#                         Permanent_City = row.get("Permanent_City") or "",

#                         Current_Province_fk = current_province_fk,
#                         Current_City_fk = current_city_fk,
#                         Permanent_Province_fk = permanent_province_fk,
#                         Permanent_City_fk = permanent_city_fk,

#                         Permanent_Country = row.get("Permanent_Country") or "Philippines",
#                         Current_Country = row.get("Current_Country") or "Philippines",
#                         PermAdd_same_CurrAdd = row.get("PermAdd_same_CurrAdd") in ["True", "1", "true"],

#                         Other_Country = row.get("Other_Country") or "n/a",
#                         Nationality = row.get("Nationality") or "",
#                         Nationality_Other = row.get("Nationality_Other") or "n/a",

#                         # --- TRAVEL HISTORY ---
#                         Travel_History = row.get("Travel_History") or "",
#                         Travel_History_Specify = row.get("Travel_History_Specify") or "n/a",

#                         # --- CLIENT GROUP ---
#                         Client_Group = row.get("Client_Group") or "",
#                         Client_Group_Other = row.get("Client_Group_Other") or "n/a",

#                         # --- SEXUAL HISTORY ---
#                         History_Of_Sex_Partner = row.get("History_Of_Sex_Partner") or "",
#                         Nationality_Sex_Partner = row.get("Nationality_Sex_Partner") or "",
#                         Date_of_Last_Sex = clean_date(row.get("Date_of_Last_Sex")),
#                         Nationality_Sex_Partner_Other = row.get("Nationality_Sex_Partner_Other") or "n/a",
#                         Number_Of_Sex_Partners = row.get("Number_Of_Sex_Partners") or "",
#                         Relationship_to_Partners = row.get("Relationship_to_Partners") or "",

#                         SB_Urethral = row.get("SB_Urethral") or "",
#                         SB_Vaginal = row.get("SB_Vaginal") or "",
#                         SB_Anal_Insertive = row.get("SB_Anal_Insertive") or "",
#                         SB_Anal_Receptive = row.get("SB_Anal_Receptive") or "",
#                         SB_Oral_Insertive = row.get("SB_Oral_Insertive") or "",
#                         SB_Oral_Receptive = row.get("SB_Oral_Receptive") or "",
#                         Sharing_of_Sex_Toys = row.get("Sharing_of_Sex_Toys") or "",
#                         SB_Others = row.get("SB_Others") or "n/a",

#                         # --- STI HISTORY ---
#                         Sti_None = row.get("Sti_None") or "",
#                         Sti_Hiv = row.get("Sti_Hiv") or "",
#                         Sti_Hepatitis_B = row.get("Sti_Hepatitis_B") or "",
#                         Sti_Hepatitis_C = row.get("Sti_Hepatitis_C") or "",
#                         Sti_NGI = row.get("Sti_NGI") or "",
#                         Sti_Syphilis = row.get("Sti_Syphilis") or "",
#                         Sti_Chlamydia = row.get("Sti_Chlamydia") or "",
#                         Sti_Anogenital_Warts = row.get("Sti_Anogenital_Warts") or "",
#                         Sti_Genital_Ulcer = row.get("Sti_Genital_Ulcer") or "",
#                         Sti_Herpes = row.get("Sti_Herpes") or "",
#                         Sti_Other = row.get("Sti_Other") or "n/a",
#                         Sti_Trichomoniasis = row.get("Sti_Trichomoniasis") or "",
#                         Sti_Mycoplasma_genitalium = row.get("Sti_Mycoplasma_genitalium") or "",
#                         Sti_Lymphogranuloma = row.get("Sti_Lymphogranuloma") or "",

#                         # --- DRUG USE ---
#                         Illicit_Drug_Use = row.get("Illicit_Drug_Use") or "",
#                         Illicit_Drug_Specify = row.get("Illicit_Drug_Specify") or "n/a",

#                         # --- ANTIBIOTIC USE ---
#                         Abx_Use_Prescribed = row.get("Abx_Use_Prescribed") or "",
#                         Abx_Use_Prescribed_Specify = row.get("Abx_Use_Prescribed_Specify") or "n/a",
#                         Abx_Use_Self_Medicated = row.get("Abx_Use_Self_Medicated") or "",
#                         Abx_Use_Self_Medicated_Specify = row.get("Abx_Use_Self_Medicated_Specify") or "n/a",
#                         Abx_Use_None = row.get("Abx_Use_None") or "",
#                         Abx_Use_Other = row.get("Abx_Use_Other") or "",
#                         Abx_Use_Other_Specify = row.get("Abx_Use_Other_Specify") or "n/a",

#                         # --- ROUTE OF ADMIN ---
#                         Route_Oral = row.get("Route_Oral") or "",
#                         Route_Injectable_IV = row.get("Route_Injectable_IV") or "",
#                         Route_Dermal = row.get("Route_Dermal") or "",
#                         Route_Suppository = row.get("Route_Suppository") or "",
#                         Route_Other = row.get("Route_Other") or "n/a",

#                         # --- SYMPTOMS ---
#                         Symp_With_Discharge = row.get("Symp_With_Discharge") or "",
#                         Symp_No = row.get("Symp_No") or "",
#                         Symp_Discharge_Urethra = row.get("Symp_Discharge_Urethra") or "",
#                         Symp_Discharge_Vagina = row.get("Symp_Discharge_Vagina") or "",
#                         Symp_Discharge_Anus = row.get("Symp_Discharge_Anus") or "",
#                         Symp_Discharge_Oropharyngeal = row.get("Symp_Discharge_Oropharyngeal") or "",
#                         Symp_Pain_Lower_Abdomen = row.get("Symp_Pain_Lower_Abdomen") or "",
#                         Symp_Tender_Testicles = row.get("Symp_Tender_Testicles") or "",
#                         Symp_Painful_Urination = row.get("Symp_Painful_Urination") or "",
#                         Symp_Painful_Intercourse = row.get("Symp_Painful_Intercourse") or "",
#                         Symp_Rectal_Pain = row.get("Symp_Rectal_Pain") or "",
#                         Symp_Other = row.get("Symp_Other") or "n/a",

#                         # --- FOLLOW-UP ---
#                         Outcome_Of_Follow_Up_Visit = row.get("Outcome_Of_Follow_Up_Visit") or "",
#                         Prev_Test_Pos = row.get("Prev_Test_Pos") or "",
#                         Prev_Test_Pos_Date = clean_date(row.get("Prev_Test_Pos_Date")),
#                         Result_Test_Cure_Initial = row.get("Result_Test_Cure_Initial") or "",
#                         Result_Test_Cure_Followup = row.get("Result_Test_Cure_Followup") or "",
#                         NoTOC_Other_Test = row.get("NoTOC_Other_Test") or "n/a",
#                         NoTOC_DatePerformed = clean_date(row.get("NoTOC_DatePerformed")),
#                         NoTOC_Result_of_Test = row.get("NoTOC_Result_of_Test") or "",
#                         Patient_Compliance_Antibiotics = row.get("Patient_Compliance_Antibiotics") or "",

#                         OtherDrugs_Specify = row.get("OtherDrugs_Specify") or "",
#                         OtherDrugs_Dosage = row.get("OtherDrugs_Dosage") or "",
#                         OtherDrugs_Route = row.get("OtherDrugs_Route") or "",
#                         OtherDrugs_Duration = row.get("OtherDrugs_Duration") or "",

#                         # --- TREATMENT ---
#                         Gonorrhea_Treatment = row.get("Gonorrhea_Treatment") or "",
#                         Treatment_Outcome = row.get("Treatment_Outcome") or "",
#                         Treatment_Outcome_Other = row.get("Treatment_Outcome_Other") or "n/a",
#                         Primary_Antibiotic = row.get("Primary_Antibiotic") or "None",
#                         Primary_Abx_Other = row.get("Primary_Abx_Other") or "n/a",
#                         Secondary_Antibiotic = row.get("Secondary_Antibiotic") or "None",
#                         Secondary_Abx_Other = row.get("Secondary_Abx_Other") or "n/a",
#                         Notes = row.get("Notes") or "",

#                         Clinic_Staff = row.get("Clinic_Staff") or "",
#                         Requesting_Physician = row.get("Requesting_Physician") or "",
#                         Telephone_Number = row.get("Telephone_Number") or "",
#                         Email_Address = row.get("Email_Address") or "",

#                         # --- LABORATORY ---
#                         Date_Accomplished_Clinic = clean_date(row.get("Date_Accomplished_Clinic")),
#                         Date_Requested_Clinic = clean_date(row.get("Date_Requested_Clinic")),
#                         Date_Specimen_Collection = clean_date(row.get("Date_Specimen_Collection")),
#                         Specimen_Code = row.get("Specimen_Code") or "",
#                         Specimen_Type = row.get("Specimen_Type") or "Genital Male Urethral",
#                         Specimen_Quality = row.get("Specimen_Quality") or "",
#                         Date_Of_Gram_Stain = clean_date(row.get("Date_Of_Gram_Stain")),
#                         Diagnosis_At_This_Visit = row.get("Diagnosis_At_This_Visit") or "",

#                         Gram_Neg_Intracellular = row.get("Gram_Neg_Intracellular") or "n/a",
#                         Gram_Neg_Extracellular = row.get("Gram_Neg_Extracellular") or "n/a",
#                         Gs_Presence_Of_Pus_Cells = row.get("Gs_Presence_Of_Pus_Cells") or "",
#                         Presence_GN_Intracellular = row.get("Presence_GN_Intracellular") or "",
#                         Presence_GN_Extracellular = row.get("Presence_GN_Extracellular") or "",
#                         GS_Pus_Cells = row.get("GS_Pus_Cells") or "n/a",
#                         Epithelial_Cells = row.get("Epithelial_Cells") or "n/a",
#                         GS_Date_Released = clean_date(row.get("GS_Date_Released")),
#                         GS_Others = row.get("GS_Others") or "",
#                         GS_Negative = row.get("GS_Negative") or "",
#                         Gs_Gram_neg_diplococcus = row.get("Gs_Gram_neg_diplococcus") or "",
#                         Gs_NoGram_neg_diplococcus = row.get("Gs_NoGram_neg_diplococcus") or "",
#                         Gs_Not_performed = row.get("Gs_Not_performed") or "",

#                         Date_Received_in_lab = clean_date(row.get("Date_Received_in_lab")),
#                         Positive_Culture_Date = clean_date(row.get("Positive_Culture_Date")),
#                         Culture_Result = row.get("Culture_Result") or "n/a",
#                         Growth = row.get("Growth") or "",
#                         Growth_span = row.get("Growth_span") or "",
#                         Growth_span_other = row.get("Growth_span_other") or "",

#                         Species_Identification = row.get("Species_Identification") or "n/a",
#                         Other_species_ID = row.get("Other_species_ID") or "n/a",
#                         Specimen_Quality_Cs = row.get("Specimen_Quality_Cs") or "n/a",
#                         Susceptibility_Testing_Date = clean_date(row.get("Susceptibility_Testing_Date")),
#                         Retested_Mic = row.get("Retested_Mic") or "",
#                         Confirmation_Ast_Date = clean_date(row.get("Confirmation_Ast_Date")),
#                         NAAT_ng = row.get("NAAT_ng") or "n/a",
#                         NAAT_chl = row.get("NAAT_chl") or "n/a",
#                         Beta_Lactamase = row.get("Beta_Lactamase") or "n/a",
#                         PPng = row.get("PPng") or "n/a",
#                         TRng = row.get("TRng") or "n/a",

#                         Date_Released = clean_date(row.get("Date_Released")),
#                         For_possible_WGS = row.get("For_possible_WGS") or "n/a",
#                         Date_stocked = clean_date(row.get("Date_stocked")),
#                         Location = row.get("Location") or "",
#                         abx_code = row.get("abx_code") or "",

#                         Laboratory_Staff = row.get("Laboratory_Staff") or "",
#                         Date_Accomplished_ARSP = clean_date(row.get("Date_Accomplished_ARSP")),
#                         ars_notes = row.get("ars_notes") or "",
#                         ars_contact = row.get("ars_contact") or "",
#                         ars_email = row.get("ars_email") or "",
#                         ars_license = row.get("ars_license") or "",
#                         ars_designation = row.get("ars_designation") or "",

#                         Validator_Pers = row.get("Validator_Pers") or "",
#                         Date_Validated_ARSP = clean_date(row.get("Date_Validated_ARSP")),
#                         val_contact = row.get("val_contact") or "",
#                         val_email = row.get("val_email") or "",
#                         val_license = row.get("val_license") or "",
#                         val_designation = row.get("val_designation") or "",

#                     )

#                     entry.save()
#                     count += 1

#                 except Exception as e:
#                     errors += 1
#                     print(f"[ERROR ROW {count+errors}] {e}")
#                     continue

#             messages.success(request, f"Upload complete: {count} rows saved, {errors} skipped.")
#             return redirect("show_data")

#     else:
#         form = EgaspUploadForm()

#     return render(request, "sidenav.html", {"form": form})






def upload_egasp(request):
    if request.method == "POST":
        form = EgaspUploadForm(request.POST, request.FILES)
        if form.is_valid():
            file = request.FILES['file']

            decoded = file.read().decode("utf-8-sig").splitlines()
            reader = csv.DictReader(decoded)

            count = 0
            errors = 0

                
            for row in reader:
                try:

                    # ------------------------------------
                    #   AUTO-MAP PROVINCE & CITY FK
                    # ------------------------------------
                    current_province_fk = get_fk_province(row.get("Current_Province"))
                    permanent_province_fk = get_fk_province(row.get("Permanent_Province"))

                    current_city_fk = get_fk_city(
                        row.get("Current_City"), 
                        province_obj=current_province_fk
                    )

                    permanent_city_fk = get_fk_city(
                        row.get("Permanent_City"),
                        province_obj=permanent_province_fk
                    )

                    # ------------------------------------
                    #   CREATE EGASP DATA ENTRY
                    # ------------------------------------
                    egasp_id = (row.get("Egasp_Id") or "").strip()

                    if not egasp_id:
                        errors += 1
                        continue

                    entry, created = Egasp_Data.objects.update_or_create(
                        Egasp_Id=egasp_id,   # 🔑 UNIQUE LOOKUP
                        defaults={
                           
                        # =========================
                        # BASIC INFORMATION
                        # =========================
                        "ID_Number": row.get("ID_Number") or "",
                        "PTIDCode": row.get("PTIDCode") or "",
                        "Laboratory": row.get("Laboratory") or "Research Institute for Tropical Medicine",
                        "Clinic": row.get("Clinic") or "",
                        "Consult_Date": clean_date(row.get("Consult_Date")),
                        "Consult_Type": row.get("Consult_Type") or "",
                        "Client_Type": row.get("Client_Type") or "",
                        "Uic_Ptid": row.get("Uic_Ptid") or "",
                        "Clinic_Code": row.get("Clinic_Code") or "",
                        "ClinicCodeGen": row.get("ClinicCodeGen") or "",

                        # =========================
                        # PATIENT DETAILS
                        # =========================
                        "First_Name": row.get("First_Name") or "",
                        "Middle_Name": row.get("Middle_Name") or "",
                        "Last_Name": row.get("Last_Name") or "",
                        "Suffix": row.get("Suffix") or "",
                        "Birthdate": clean_date(row.get("Birthdate")),
                        "Age": row.get("Age") or "",
                        "Sex": row.get("Sex") or "",
                        "Gender_Identity": row.get("Gender_Identity") or "",
                        "Gender_Identity_Other": row.get("Gender_Identity_Other") or "n/a",
                        "Occupation": row.get("Occupation") or "",
                        "Civil_Status": row.get("Civil_Status") or "",
                        "Civil_Status_Other": row.get("Civil_Status_Other") or "n/a",

                        # =========================
                        # ADDRESS
                        # =========================
                        "Current_Province": row.get("Current_Province") or "",
                        "Current_City": row.get("Current_City") or "",
                        "Permanent_Province": row.get("Permanent_Province") or "",
                        "Permanent_City": row.get("Permanent_City") or "",

                        "Current_Province_fk": current_province_fk,
                        "Current_City_fk": current_city_fk,
                        "Permanent_Province_fk": permanent_province_fk,
                        "Permanent_City_fk": permanent_city_fk,

                        "Permanent_Country": row.get("Permanent_Country") or "Philippines",
                        "Current_Country": row.get("Current_Country") or "Philippines",
                        "PermAdd_same_CurrAdd": row.get("PermAdd_same_CurrAdd") in ["True", "1", "true"],
                        "Other_Country": row.get("Other_Country") or "n/a",
                        "Nationality": row.get("Nationality") or "",
                        "Nationality_Other": row.get("Nationality_Other") or "n/a",

                        # =========================
                        # TRAVEL HISTORY
                        # =========================
                        "Travel_History": row.get("Travel_History") or "",
                        "Travel_History_Specify": row.get("Travel_History_Specify") or "n/a",

                        # =========================
                        # CLIENT GROUP
                        # =========================
                        "Client_Group": row.get("Client_Group") or "",
                        "Client_Group_Other": row.get("Client_Group_Other") or "n/a",

                        # =========================
                        # SEXUAL HISTORY
                        # =========================
                        "History_Of_Sex_Partner": row.get("History_Of_Sex_Partner") or "",
                        "Nationality_Sex_Partner": row.get("Nationality_Sex_Partner") or "",
                        "Date_of_Last_Sex": clean_date(row.get("Date_of_Last_Sex")),
                        "Nationality_Sex_Partner_Other": row.get("Nationality_Sex_Partner_Other") or "n/a",
                        "Number_Of_Sex_Partners": row.get("Number_Of_Sex_Partners") or "",
                        "Relationship_to_Partners": row.get("Relationship_to_Partners") or "",

                        "SB_Urethral": row.get("SB_Urethral") or "",
                        "SB_Vaginal": row.get("SB_Vaginal") or "",
                        "SB_Anal_Insertive": row.get("SB_Anal_Insertive") or "",
                        "SB_Anal_Receptive": row.get("SB_Anal_Receptive") or "",
                        "SB_Oral_Insertive": row.get("SB_Oral_Insertive") or "",
                        "SB_Oral_Receptive": row.get("SB_Oral_Receptive") or "",
                        "Sharing_of_Sex_Toys": row.get("Sharing_of_Sex_Toys") or "",
                        "SB_Others": row.get("SB_Others") or "n/a",

                        # =========================
                        # STI HISTORY
                        # =========================
                        "Sti_None": row.get("Sti_None") or "",
                        "Sti_Hiv": row.get("Sti_Hiv") or "",
                        "Sti_Hepatitis_B": row.get("Sti_Hepatitis_B") or "",
                        "Sti_Hepatitis_C": row.get("Sti_Hepatitis_C") or "",
                        "Sti_NGI": row.get("Sti_NGI") or "",
                        "Sti_Syphilis": row.get("Sti_Syphilis") or "",
                        "Sti_Chlamydia": row.get("Sti_Chlamydia") or "",
                        "Sti_Anogenital_Warts": row.get("Sti_Anogenital_Warts") or "",
                        "Sti_Genital_Ulcer": row.get("Sti_Genital_Ulcer") or "",
                        "Sti_Herpes": row.get("Sti_Herpes") or "",
                        "Sti_Other": row.get("Sti_Other") or "n/a",
                        "Sti_Trichomoniasis": row.get("Sti_Trichomoniasis") or "",
                        "Sti_Mycoplasma_genitalium": row.get("Sti_Mycoplasma_genitalium") or "",
                        "Sti_Lymphogranuloma": row.get("Sti_Lymphogranuloma") or "",

                        # =========================
                        # DRUG USE
                        # =========================
                        "Illicit_Drug_Use": row.get("Illicit_Drug_Use") or "",
                        "Illicit_Drug_Specify": row.get("Illicit_Drug_Specify") or "n/a",

                        # =========================
                        # ANTIBIOTIC USE
                        # =========================
                        "Abx_Use_Prescribed": row.get("Abx_Use_Prescribed") or "",
                        "Abx_Use_Prescribed_Specify": row.get("Abx_Use_Prescribed_Specify") or "n/a",
                        "Abx_Use_Self_Medicated": row.get("Abx_Use_Self_Medicated") or "",
                        "Abx_Use_Self_Medicated_Specify": row.get("Abx_Use_Self_Medicated_Specify") or "n/a",
                        "Abx_Use_None": row.get("Abx_Use_None") or "",
                        "Abx_Use_Other": row.get("Abx_Use_Other") or "",
                        "Abx_Use_Other_Specify": row.get("Abx_Use_Other_Specify") or "n/a",

                        # =========================
                        # ROUTE OF ADMIN
                        # =========================
                        "Route_Oral": row.get("Route_Oral") or "",
                        "Route_Injectable_IV": row.get("Route_Injectable_IV") or "",
                        "Route_Dermal": row.get("Route_Dermal") or "",
                        "Route_Suppository": row.get("Route_Suppository") or "",
                        "Route_Other": row.get("Route_Other") or "n/a",

                        # =========================
                        # SYMPTOMS
                        # =========================
                        "Symp_With_Discharge": row.get("Symp_With_Discharge") or "",
                        "Symp_No": row.get("Symp_No") or "",
                        "Symp_Discharge_Urethra": row.get("Symp_Discharge_Urethra") or "",
                        "Symp_Discharge_Vagina": row.get("Symp_Discharge_Vagina") or "",
                        "Symp_Discharge_Anus": row.get("Symp_Discharge_Anus") or "",
                        "Symp_Discharge_Oropharyngeal": row.get("Symp_Discharge_Oropharyngeal") or "",
                        "Symp_Pain_Lower_Abdomen": row.get("Symp_Pain_Lower_Abdomen") or "",
                        "Symp_Tender_Testicles": row.get("Symp_Tender_Testicles") or "",
                        "Symp_Painful_Urination": row.get("Symp_Painful_Urination") or "",
                        "Symp_Painful_Intercourse": row.get("Symp_Painful_Intercourse") or "",
                        "Symp_Rectal_Pain": row.get("Symp_Rectal_Pain") or "",
                        "Symp_Other": row.get("Symp_Other") or "n/a",

                        # =========================
                        # FOLLOW-UP
                        # =========================
                        "Outcome_Of_Follow_Up_Visit": row.get("Outcome_Of_Follow_Up_Visit") or "",
                        "Prev_Test_Pos": row.get("Prev_Test_Pos") or "",
                        "Prev_Test_Pos_Date": clean_date(row.get("Prev_Test_Pos_Date")),
                        "Result_Test_Cure_Initial": row.get("Result_Test_Cure_Initial") or "",
                        "Result_Test_Cure_Followup": row.get("Result_Test_Cure_Followup") or "",
                        "NoTOC_Other_Test": row.get("NoTOC_Other_Test") or "n/a",
                        "NoTOC_DatePerformed": clean_date(row.get("NoTOC_DatePerformed")),
                        "NoTOC_Result_of_Test": row.get("NoTOC_Result_of_Test") or "",
                        "Patient_Compliance_Antibiotics": row.get("Patient_Compliance_Antibiotics") or "",
                        "Patient_Compliance_Comment": row.get("Patient_Compliance_Comment") or "",

                        # =========================
                        # TREATMENT
                        # =========================
                        "OtherDrugs_Specify": row.get("OtherDrugs_Specify") or "",
                        "OtherDrugs_Dosage": row.get("OtherDrugs_Dosage") or "",
                        "OtherDrugs_Route": row.get("OtherDrugs_Route") or "",
                        "OtherDrugs_Duration": row.get("OtherDrugs_Duration") or "",

                        "Gonorrhea_Treatment": row.get("Gonorrhea_Treatment") or "",
                        "Treatment_Outcome": row.get("Treatment_Outcome") or "",
                        "Treatment_Outcome_Other": row.get("Treatment_Outcome_Other") or "n/a",
                        "Primary_Antibiotic": row.get("Primary_Antibiotic") or "None",
                        "Primary_Abx_Other": row.get("Primary_Abx_Other") or "n/a",
                        "Secondary_Antibiotic": row.get("Secondary_Antibiotic") or "None",
                        "Secondary_Abx_Other": row.get("Secondary_Abx_Other") or "n/a",
                        "Notes": row.get("Notes") or "",

                        # =========================
                        # STAFF & CONTACT
                        # =========================
                        "Clinic_Staff": row.get("Clinic_Staff") or "",
                        "Requesting_Physician": row.get("Requesting_Physician") or "",
                        "Telephone_Number": row.get("Telephone_Number") or "",
                        "Email_Address": row.get("Email_Address") or "",

                        # =========================
                        # LABORATORY
                        # =========================
                        "Date_Accomplished_Clinic": clean_date(row.get("Date_Accomplished_Clinic")),
                        "Date_Requested_Clinic": clean_date(row.get("Date_Requested_Clinic")),
                        "Date_Specimen_Collection": clean_date(row.get("Date_Specimen_Collection")),
                        "Specimen_Code": row.get("Specimen_Code") or "",
                        "Specimen_Type": row.get("Specimen_Type") or "Genital Male Urethral",
                        "Specimen_Quality": row.get("Specimen_Quality") or "",
                        "Date_Of_Gram_Stain": clean_date(row.get("Date_Of_Gram_Stain")),
                        "Diagnosis_At_This_Visit": row.get("Diagnosis_At_This_Visit") or "",

                        "Gram_Neg_Intracellular": row.get("Gram_Neg_Intracellular") or "n/a",
                        "Gram_Neg_Extracellular": row.get("Gram_Neg_Extracellular") or "n/a",
                        "Gs_Presence_Of_Pus_Cells": row.get("Gs_Presence_Of_Pus_Cells") or "",
                        "Presence_GN_Intracellular": row.get("Presence_GN_Intracellular") or "",
                        "Presence_GN_Extracellular": row.get("Presence_GN_Extracellular") or "",
                        "GS_Pus_Cells": row.get("GS_Pus_Cells") or "n/a",
                        "Epithelial_Cells": row.get("Epithelial_Cells") or "n/a",
                        "GS_Date_Released": clean_date(row.get("GS_Date_Released")),
                        "GS_Others": row.get("GS_Others") or "",
                        "GS_Negative": row.get("GS_Negative") or "",
                        "Gs_Gram_neg_diplococcus": row.get("Gs_Gram_neg_diplococcus") or "",
                        "Gs_NoGram_neg_diplococcus": row.get("Gs_NoGram_neg_diplococcus") or "",
                        "Gs_Not_performed": row.get("Gs_Not_performed") or "",

                        "Date_Received_in_lab": clean_date(row.get("Date_Received_in_lab")),
                        "Positive_Culture_Date": clean_date(row.get("Positive_Culture_Date")),
                        "Culture_Result": row.get("Culture_Result") or "n/a",
                        "Growth": row.get("Growth") or "",
                        "Growth_span": row.get("Growth_span") or "",
                        "Growth_span_other": row.get("Growth_span_other") or "",

                        "Species_Identification": row.get("Species_Identification") or "n/a",
                        "Other_species_ID": row.get("Other_species_ID") or "n/a",
                        "Specimen_Quality_Cs": row.get("Specimen_Quality_Cs") or "n/a",
                        "Susceptibility_Testing_Date": clean_date(row.get("Susceptibility_Testing_Date")),
                        "Retested_Mic": row.get("Retested_Mic") or "",
                        "Confirmation_Ast_Date": clean_date(row.get("Confirmation_Ast_Date")),
                        "NAAT_ng": row.get("NAAT_ng") or "n/a",
                        "NAAT_chl": row.get("NAAT_chl") or "n/a",
                        "Beta_Lactamase": row.get("Beta_Lactamase") or "n/a",
                        "PPng": row.get("PPng") or "n/a",
                        "TRng": row.get("TRng") or "n/a",

                        "Date_Released": clean_date(row.get("Date_Released")),
                        "For_possible_WGS": row.get("For_possible_WGS") or "n/a",
                        "Date_stocked": clean_date(row.get("Date_stocked")),
                        "Location": row.get("Location") or "",
                        "abx_code": row.get("abx_code") or "",

                        "Laboratory_Staff": row.get("Laboratory_Staff") or "",
                        "Date_Accomplished_ARSP": clean_date(row.get("Date_Accomplished_ARSP")),
                        "ars_notes": row.get("ars_notes") or "",
                        "ars_contact": row.get("ars_contact") or "",
                        "ars_email": row.get("ars_email") or "",
                        "ars_license": row.get("ars_license") or "",
                        "ars_designation": row.get("ars_designation") or "",

                        "Validator_Pers": row.get("Validator_Pers") or "",
                        "Date_Validated_ARSP": clean_date(row.get("Date_Validated_ARSP")),
                        "val_contact": row.get("val_contact") or "",
                        "val_email": row.get("val_email") or "",
                        "val_license": row.get("val_license") or "",
                        "val_designation": row.get("val_designation") or "",


                        }
                    )


                    entry.save()
                    count += 1

                except Exception as e:
                    errors += 1
                    print(f"[ERROR ROW {count+errors}] {e}")
                    continue

            messages.success(request, f"Upload complete: {count} rows saved, {errors} skipped.")
            return redirect("show_data")

    else:
        form = EgaspUploadForm()

    return render(request, "sidenav.html", {"form": form})





@login_required(login_url="/login/")
@admin_required
@require_POST
def delete_all_egasp(request):

    # Delete all antibiotic entries first (avoids FK issues)
    AntibioticEntry.objects.all().delete()

    # Then delete EGASP records
    Egasp_Data.objects.all().delete()

    messages.success(request, "All EGASP and Antibiotic records were deleted successfully.")

    return redirect('show_data')




# @login_required(login_url="/login/")
# def upload_antibiotic_entries(request):

#     if request.method == "POST":
#         form = UploadAntibioticForm(request.POST, request.FILES)

#         if form.is_valid():
#             csv_file = request.FILES["File_uploadAbx"]

#             decoded_file = csv_file.read().decode("utf-8-sig").splitlines()
#             reader = csv.DictReader(decoded_file)

#             success = 0
#             failed = 0

#             for row in reader:
#                 try:
#                     egasp_id = (row.get("ab_EgaspId") or "").strip()
#                     abx_code = (row.get("ab_Abx_code") or "").strip()

#                     if not egasp_id or not abx_code:
#                         failed += 1
#                         continue

#                     # ---------- EGASP lookup ----------
#                     try:
#                         egasp_obj = Egasp_Data.objects.get(
#                             Egasp_Id__iexact=egasp_id
#                         )
#                     except Egasp_Data.DoesNotExist:
#                         print(f"Skipping — EGASP ID not found: {egasp_id}")
#                         failed += 1
#                         continue

#                     # ---------- Breakpoint lookup ----------
#                     bp = (
#                         BreakpointsTable.objects.filter(
#                             Whonet_Abx__iexact=abx_code,
#                             Show=True
#                         )
#                         .first()
#                     )

#                     # ---------- Helpers ----------
#                     def parse_bool(val):
#                         return str(val).strip().lower() in {"1", "true", "yes"}

#                     def parse_int(val):
#                         return int(val) if str(val).isdigit() else None

#                     def parse_decimal(val):
#                         try:
#                             return float(val) if val not in ("", None) else None
#                         except (TypeError, ValueError):
#                             return None

#                     # ---------- Defaults ----------
#                     defaults = {
#                         "ab_EgaspId": egasp_id,
#                         "ab_Antibiotic": row.get("ab_Antibiotic") or "",
#                         "ab_Abx": row.get("ab_Abx") or "",

#                         "ab_Disk_value": parse_int(row.get("ab_Disk_value")),
#                         "ab_Disk_RIS": row.get("ab_Disk_RIS") or "",

#                         "ab_MIC_operand": row.get("ab_MIC_operand") or "",
#                         "ab_MIC_value": parse_decimal(row.get("ab_MIC_value")),
#                         "ab_MIC_RIS": row.get("ab_MIC_RIS") or "",

#                         "ab_AlertMIC": parse_bool(row.get("ab_AlertMIC")),
#                         "ab_Alert_val": row.get("ab_Alert_val") or "",

#                         # ---- RETEST ----
#                         "ab_Retest_Antibiotic": row.get("ab_Retest_Antibiotic") or "",
#                         "ab_Retest_Abx_code": row.get("ab_Retest_Abx_code") or "",
#                         "ab_Retest_Abx": row.get("ab_Retest_Abx") or "",
#                         "ab_Retest_DiskValue": parse_int(row.get("ab_Retest_DiskValue")),
#                         "ab_Retest_Disk_RIS": row.get("ab_Retest_Disk_RIS") or "",
#                         "ab_Retest_MIC_operand": row.get("ab_Retest_MIC_operand") or "",
#                         "ab_Retest_MICValue": parse_decimal(row.get("ab_Retest_MICValue")),
#                         "ab_Retest_MIC_RIS": row.get("ab_Retest_MIC_RIS") or "",
#                         "ab_Retest_AlertMIC": parse_bool(row.get("ab_Retest_AlertMIC")),
#                         "ab_Retest_Alert_val": row.get("ab_Retest_Alert_val") or "",
#                     }

#                     # ---------- Apply breakpoints ONLY if present ----------
#                     if bp:
#                         defaults.update({
#                             "ab_R_breakpoint": bp.R_val,
#                             "ab_I_breakpoint": bp.I_val,
#                             "ab_SDD_breakpoint": bp.SDD_val,
#                             "ab_S_breakpoint": bp.S_val,
#                             "ab_Ret_R_breakpoint": bp.R_val,
#                             "ab_Ret_I_breakpoint": bp.I_val,
#                             "ab_Ret_SDD_breakpoint": bp.SDD_val,
#                             "ab_Ret_S_breakpoint": bp.S_val,
#                         })

#                     AntibioticEntry.objects.update_or_create(
#                         ab_idNumber_egasp=egasp_obj,
#                         ab_Abx_code=abx_code,
#                         defaults=defaults,
#                     )

#                     success += 1

#                 except Exception as e:
#                     failed += 1
#                     print(f"ERROR row={egasp_id}: {e}")

#             messages.success(
#                 request,
#                 f"Antibiotic Upload Complete — {success} saved, {failed} skipped."
#             )

#             return redirect("show_data")

#     else:
#         form = UploadAntibioticForm()

#     return render(request, "sidenav.html", {"form": form})



# ---------- Helper Functions ----------
def safe_float(value):
    """Return float or None."""
    try:
        if value is None:
            return None
        s_val = str(value).strip()
        if s_val == "" or s_val.lower() == "none":
            return None
        return float(s_val)
    except (ValueError, TypeError):
        return None




ANTIBIOTIC_REQUIRED_COLUMNS = ("ab_EgaspId", "ab_Abx_code")


def _clean_import_value(value):
    return "" if value is None else str(value).strip()


def _clean_optional_import_value(value):
    cleaned = _clean_import_value(value)
    return cleaned or None


def _read_antibiotic_rows(uploaded_file):
    extension = os.path.splitext(uploaded_file.name)[1].lower()

    if extension == ".csv":
        try:
            lines = uploaded_file.read().decode("utf-8-sig").splitlines()
        except UnicodeDecodeError as exc:
            raise ValueError("The CSV file must use UTF-8 encoding.") from exc
        reader = csv.DictReader(lines)
        return list(reader), reader.fieldnames or []

    if extension == ".xlsx":
        try:
            workbook = load_workbook(uploaded_file, read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError("The Excel file could not be read.") from exc

        sheet = workbook.active
        values = sheet.iter_rows(values_only=True)
        header_row = next(values, ())
        headers = [_clean_import_value(value) for value in header_row]
        rows = [dict(zip(headers, row)) for row in values]
        workbook.close()
        return rows, headers

    raise ValueError("File must be a CSV or Excel (.xlsx) file.")


def _parse_import_bool(value):
    return _clean_import_value(value).lower() in {"1", "true", "yes"}


def _parse_import_int(value):
    cleaned = _clean_import_value(value)
    if not cleaned:
        return None
    try:
        number = Decimal(cleaned)
        return int(number) if number == number.to_integral_value() else None
    except (ValueError, TypeError, ArithmeticError):
        return None


def _parse_import_decimal(value):
    cleaned = _clean_import_value(value)
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except (ValueError, TypeError, ArithmeticError):
        return None


@login_required(login_url="/login/")
@require_POST
def upload_antibiotic_entries(request):
    form = UploadAntibioticForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, " ".join(
            error for errors in form.errors.values() for error in errors
        ))
        return redirect("show_data")

    try:
        rows, headers = _read_antibiotic_rows(form.cleaned_data["File_uploadAbx"])
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("show_data")

    missing_columns = [
        column for column in ANTIBIOTIC_REQUIRED_COLUMNS if column not in headers
    ]
    if missing_columns:
        messages.error(
            request,
            f"Missing required columns: {', '.join(missing_columns)}",
        )
        return redirect("show_data")

    egasp_by_id = {
        item.Egasp_Id.casefold(): item
        for item in Egasp_Data.objects.only("id", "Egasp_Id")
        if item.Egasp_Id
    }
    breakpoint_by_code = {}
    for breakpoint in BreakpointsTable.objects.all():
        code = _clean_import_value(breakpoint.Whonet_Abx).casefold()
        if code and code not in breakpoint_by_code:
            breakpoint_by_code[code] = breakpoint

    created_count = 0
    updated_count = 0
    skipped_count = 0
    missing_egasp_ids = set()
    row_errors = []

    for row_number, row in enumerate(rows, start=2):
        egasp_id = _clean_import_value(row.get("ab_EgaspId"))
        abx_code = _clean_import_value(row.get("ab_Abx_code"))

        if not egasp_id or not abx_code:
            skipped_count += 1
            row_errors.append(f"row {row_number}: missing EGASP ID or antibiotic code")
            continue

        egasp_obj = egasp_by_id.get(egasp_id.casefold())
        if egasp_obj is None:
            skipped_count += 1
            missing_egasp_ids.add(egasp_id)
            continue

        breakpoint = breakpoint_by_code.get(abx_code.casefold())
        defaults = {
            "ab_EgaspId": egasp_obj.Egasp_Id,
            "ab_Antibiotic": _clean_import_value(row.get("ab_Antibiotic")),
            "ab_Abx": _clean_import_value(row.get("ab_Abx")),
            "ab_Disk_value": _parse_import_int(row.get("ab_Disk_value")),
            "ab_Disk_RIS": _clean_import_value(row.get("ab_Disk_RIS")),
            "ab_MIC_operand": _clean_import_value(row.get("ab_MIC_operand")),
            "ab_MIC_value": _parse_import_decimal(row.get("ab_MIC_value")),
            "ab_MIC_RIS": _clean_import_value(row.get("ab_MIC_RIS")),
            "ab_AlertMIC": _parse_import_bool(row.get("ab_AlertMIC")),
            "ab_Alert_val": _clean_import_value(row.get("ab_Alert_val")),
            "ab_Retest_Antibiotic": _clean_import_value(row.get("ab_Retest_Antibiotic")),
            "ab_Retest_Abx_code": _clean_import_value(row.get("ab_Retest_Abx_code")),
            "ab_Retest_Abx": _clean_import_value(row.get("ab_Retest_Abx")),
            "ab_Retest_DiskValue": _parse_import_int(row.get("ab_Retest_DiskValue")),
            "ab_Retest_Disk_RIS": _clean_import_value(row.get("ab_Retest_Disk_RIS")),
            "ab_Retest_MIC_operand": _clean_import_value(row.get("ab_Retest_MIC_operand")),
            "ab_Retest_MICValue": _parse_import_decimal(row.get("ab_Retest_MICValue")),
            "ab_Retest_MIC_RIS": _clean_import_value(row.get("ab_Retest_MIC_RIS")),
            "ab_Retest_AlertMIC": _parse_import_bool(row.get("ab_Retest_AlertMIC")),
            "ab_Retest_Alert_val": _clean_import_value(row.get("ab_Retest_Alert_val")),
            "ab_R_breakpoint": _clean_optional_import_value(row.get("ab_R_breakpoint")),
            "ab_I_breakpoint": _clean_optional_import_value(row.get("ab_I_breakpoint")),
            "ab_SDD_breakpoint": _clean_optional_import_value(row.get("ab_SDD_breakpoint")),
            "ab_S_breakpoint": _clean_optional_import_value(row.get("ab_S_breakpoint")),
            "ab_Ret_R_breakpoint": _clean_optional_import_value(row.get("ab_Ret_R_breakpoint")),
            "ab_Ret_I_breakpoint": _clean_optional_import_value(row.get("ab_Ret_I_breakpoint")),
            "ab_Ret_SDD_breakpoint": _clean_optional_import_value(row.get("ab_Ret_SDD_breakpoint")),
            "ab_Ret_S_breakpoint": _clean_optional_import_value(row.get("ab_Ret_S_breakpoint")),
        }

        if breakpoint:
            defaults.update({
                "ab_R_breakpoint": breakpoint.R_val,
                "ab_I_breakpoint": breakpoint.I_val,
                "ab_SDD_breakpoint": breakpoint.SDD_val,
                "ab_S_breakpoint": breakpoint.S_val,
                "ab_Ret_R_breakpoint": breakpoint.R_val,
                "ab_Ret_I_breakpoint": breakpoint.I_val,
                "ab_Ret_SDD_breakpoint": breakpoint.SDD_val,
                "ab_Ret_S_breakpoint": breakpoint.S_val,
            })

        try:
            with transaction.atomic():
                entry, created = AntibioticEntry.objects.update_or_create(
                    ab_idNumber_egasp=egasp_obj,
                    ab_Abx_code=abx_code,
                    defaults=defaults,
                )
                if breakpoint:
                    entry.ab_breakpoints_id.set([breakpoint])
                    entry.save()
            if created:
                created_count += 1
            else:
                updated_count += 1
        except Exception as exc:
            skipped_count += 1
            row_errors.append(f"row {row_number}: {exc}")

    messages.success(
        request,
        "Antibiotic upload complete: "
        f"{created_count} created, {updated_count} updated, {skipped_count} skipped.",
    )
    if missing_egasp_ids:
        messages.warning(
            request,
            f"Missing EGASP IDs: {', '.join(sorted(missing_egasp_ids))}. "
            "Upload those EGASP records first, then upload the antibiotic file again.",
        )
    if row_errors:
        preview = "; ".join(row_errors[:5])
        remainder = len(row_errors) - 5
        if remainder > 0:
            preview += f"; and {remainder} more"
        messages.warning(request, f"Skipped row details: {preview}.")

    return redirect("show_data")



def check_egasp_id(request):

    egasp_id = request.GET.get('egasp_id', '').strip()

    exists = Egasp_Data.objects.filter(
        Egasp_Id=egasp_id
    ).exists()

    return JsonResponse({
        'exists': exists
    })


########### gemerate by dialoag boxes ############
# @login_required(login_url="/login/")
# def generate_arsp_report_by_ids(request):
#     """
#     Generate the normal ARSP-style workbook using comma-separated
#     EGASP IDs.
#     """

#     if request.method != "POST":
#         return HttpResponse(
#             "POST request required.",
#             status=405,
#         )

#     raw_ids = request.POST.get("egasp_ids", "")

#     egasp_ids = _parse_egasp_ids(raw_ids)

#     if not egasp_ids:
#         return HttpResponse(
#             "Enter at least one EGASP ID.",
#             status=400,
#         )

#     queryset = _get_egasp_queryset_in_order(
#         egasp_ids
#     )

#     if not queryset.exists():
#         return HttpResponse(
#             "None of the entered EGASP IDs were found.",
#             status=404,
#         )

#     rows = rows_from_queryset(queryset)

#     payload = build_report_workbook(rows)

#     timestamp = timezone.localtime().strftime(
#         "%Y%m%d_%H%M%S"
#     )

#     response = HttpResponse(
#         payload,
#         content_type=(
#             "application/vnd.openxmlformats-officedocument."
#             "spreadsheetml.sheet"
#         ),
#     )

#     response["Content-Disposition"] = (
#         f'attachment; '
#         f'filename="EGASP_selected_ids_ars_{timestamp}.xlsx"'
#     )

#     return response


# @login_required(login_url="/login/")
# def generate_eb_report_by_ids(request):
#     """
#     Generate the EB-style workbook using comma-separated
#     EGASP IDs.
#     """

#     if request.method != "POST":
#         return HttpResponse(
#             "POST request required.",
#             status=405,
#         )

#     raw_ids = request.POST.get("egasp_ids", "")

#     egasp_ids = _parse_egasp_ids(raw_ids)

#     if not egasp_ids:
#         return HttpResponse(
#             "Enter at least one EGASP ID.",
#             status=400,
#         )

#     queryset = _get_egasp_queryset_in_order(
#         egasp_ids
#     )

#     if not queryset.exists():
#         return HttpResponse(
#             "None of the entered EGASP IDs were found.",
#             status=404,
#         )

#     rows = rows_from_queryset_eb(queryset)

#     payload = build_eb_report_workbook(rows)

#     timestamp = timezone.localtime().strftime(
#         "%Y%m%d_%H%M%S"
#     )

#     response = HttpResponse(
#         payload,
#         content_type=(
#             "application/vnd.openxmlformats-officedocument."
#             "spreadsheetml.sheet"
#         ),
#     )

#     response["Content-Disposition"] = (
#         f'attachment; '
#         f'filename="EGASP_selected_ids_eb_{timestamp}.xlsx"'
#     )

#     return response



@login_required(login_url="/login/")
def generate_arsp_report_by_ids(request):

    if request.method != "POST":
        return HttpResponse(
            "POST request required.",
            status=405,
        )

    raw_ids = request.POST.get("egasp_ids", "")
    egasp_ids = _parse_egasp_ids(raw_ids)

    if not egasp_ids:
        return HttpResponse(
            "Enter at least one EGASP ID.",
            status=400,
        )

    # Match the entered IDs against the DATABASE
    queryset = Egasp_Data.objects.filter(
        Egasp_Id__in=egasp_ids
    )

    if not queryset.exists():
        messages.error(
            request,
            "None of the entered EGASP IDs were found in the database."
        )

        return redirect(
            f"{reverse('monthly_report')}?open_egasp_modal=1"
        )

    # Generate normal ARSP rows
    rows = rows_from_queryset(queryset)

    # ARSP workbook:
    # ARS Data + Summary + MIC Summary
    payload = build_report_workbook(rows)

    timestamp = timezone.localtime().strftime(
        "%Y%m%d_%H%M%S"
    )

    response = HttpResponse(
        payload,
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )

    response["Content-Disposition"] = (
        f'attachment; filename="'
        f'EGASP_selected_ids_ars_{timestamp}.xlsx"'
    )

    return response


@login_required(login_url="/login/")
def generate_eb_report_by_ids(request):

    if request.method != "POST":
        return HttpResponse(
            "POST request required.",
            status=405,
        )

    raw_ids = request.POST.get("egasp_ids", "")
    egasp_ids = _parse_egasp_ids(raw_ids)

    if not egasp_ids:
        return HttpResponse(
            "Enter at least one EGASP ID.",
            status=400,
        )

    # Match the entered IDs against the DATABASE
    queryset = Egasp_Data.objects.filter(
        Egasp_Id__in=egasp_ids
    )

    if not queryset.exists():
        messages.error(
            request,
            "None of the entered EGASP IDs were found in the database."
        )

        return redirect(
            f"{reverse('monthly_report')}?open_egasp_modal=1"
        )

    # Generate EB-specific rows
    rows = rows_from_queryset_eb(queryset)

    # EB workbook:
    # EB Data sheet ONLY
    payload = build_eb_report_workbook(rows)

    timestamp = timezone.localtime().strftime(
        "%Y%m%d_%H%M%S"
    )

    response = HttpResponse(
        payload,
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )

    response["Content-Disposition"] = (
        f'attachment; filename="'
        f'EGASP_selected_ids_eb_{timestamp}.xlsx"'
    )

    return response
