"""Write the To repay, Transactions, and Repay summary workbook."""

from __future__ import annotations

from datetime import date

import xlsxwriter

from boekje.extract import ReportRow

REPAY_HEADERS = ("Date", "What", "Amount")
HEADERS = ("Date", "Raw description", "What", "Amount", "Include for repay")


def write_report(
    path: str,
    rows: list[ReportRow],
    start: date,
    end: date,
) -> None:
    rows = [row for row in rows if not row.incoming]
    repay_rows = [row for row in rows if row.include == "Yes"]
    repay_count = len(repay_rows)
    repay_total = round(sum(row.amount for row in repay_rows), 2)

    workbook = xlsxwriter.Workbook(path)
    header_fmt = workbook.add_format({"bold": True, "bg_color": "#1F4E79", "font_color": "white"})
    date_fmt = workbook.add_format({"num_format": "dd/mm/yyyy"})
    euro_fmt = workbook.add_format({"num_format": "€#,##0.00"})
    wrap_fmt = workbook.add_format({"text_wrap": True, "valign": "top"})
    label_fmt = workbook.add_format({"bold": True})
    total_fmt = workbook.add_format({"num_format": "€#,##0.00", "bold": True})

    repay_sheet = workbook.add_worksheet("To repay")
    repay_sheet.freeze_panes(1, 0)
    repay_sheet.set_column(0, 0, 12)
    repay_sheet.set_column(1, 1, 42)
    repay_sheet.set_column(2, 2, 12)
    for col, header in enumerate(REPAY_HEADERS):
        repay_sheet.write(0, col, header, header_fmt)
    for index, row in enumerate(repay_rows, start=1):
        repay_sheet.write_datetime(index, 0, row.date, date_fmt)
        repay_sheet.write_string(index, 1, row.what)
        repay_sheet.write_number(index, 2, row.amount, euro_fmt)
    if repay_rows:
        repay_sheet.autofilter(0, 0, len(repay_rows), 2)

    sheet = workbook.add_worksheet("Transactions")
    sheet.freeze_panes(1, 0)
    sheet.set_column(0, 0, 12)
    sheet.set_column(1, 1, 70)
    sheet.set_column(2, 2, 42)
    sheet.set_column(3, 3, 12)
    sheet.set_column(4, 4, 18)

    for col, header in enumerate(HEADERS):
        sheet.write(0, col, header, header_fmt)

    last_data_row = max(len(rows), 1)
    sheet.data_validation(
        1,
        4,
        last_data_row,
        4,
        {"validate": "list", "source": ["Yes", "No"], "error_type": "stop"},
    )

    for index, row in enumerate(rows, start=1):
        sheet.write_datetime(index, 0, row.date, date_fmt)
        sheet.write_string(index, 1, row.description, wrap_fmt)
        sheet.write_string(index, 2, row.what)
        sheet.write_number(index, 3, row.amount, euro_fmt)
        sheet.write_string(index, 4, row.include)

    if rows:
        sheet.autofilter(0, 0, len(rows), 4)

    summary = workbook.add_worksheet("Repay summary")
    summary.set_column(0, 0, 22)
    summary.set_column(1, 1, 18)
    summary.write(0, 0, "Period start", label_fmt)
    summary.write_datetime(0, 1, start, date_fmt)
    summary.write(1, 0, "Period end", label_fmt)
    summary.write_datetime(1, 1, end, date_fmt)
    summary.write(3, 0, "Rows marked Yes", label_fmt)
    summary.write_number(3, 1, repay_count)
    summary.write(4, 0, "Total to repay", label_fmt)
    summary.write_number(4, 1, repay_total, total_fmt)

    workbook.close()
