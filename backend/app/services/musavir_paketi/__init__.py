"""Müşavir aylık paketi: the month-end workbook an accountant asks a company for every month.

One action for the owner ("Ay sonu paketini hazırla") for a chosen month, producing one Excel workbook of what
the accountant actually requests, read from what Tiphys already holds and nothing else:

* `banka`    bank movements of the month per account and currency, with opening and closing where proven
* `kalemler` open receivables and payables as of the month end with ageing, per currency; cheques and notes
* `takvim`   the month's and next month's statutory deadlines, each with its rule's verified flag and source
* `eksikler` what the system could not determine: the accountant's most useful sheet
* `paket`    puts them together (`hazirla`) and states the cover facts
* `excel`    writes the workbook (deterministic bytes, formula-injection-safe cells)

Principles kept here: a figure is never summed across currencies; a missing figure is said to be missing, never
written as zero; no tax amount is stated (the sheet says "hesaplanmadı"); the sheets say what they rest on.
"""
