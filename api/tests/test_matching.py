from riskbase_api.extraction.matching import DocumentText, contains_date, contains_number, find_quote, normalize

COVER = normalize("Udbudsmateriale for Strømmen 3A, udarbejdet af sælger i 2024 med bilag og kort.")
TERMS = normalize(
    "Ejendommen er beliggende i landzone ifølge kommune-\nplanen. Mindsteprisen er fastsat til kr. 12.500.000 "
    "ekskl. moms. Overtagelse sker den 1. september 2026."
)
DOC = DocumentText(pages=[COVER, TERMS])
WITH_SCAN = DocumentText(pages=[COVER, ""], scanned=[False, True])


def test_quote_on_the_cited_page_is_verified_despite_line_break_hyphenation():
    match = find_quote("Ejendommen er beliggende i landzone ifølge kommuneplanen.", 2, DOC, 90)
    assert match.verified and match.page == 2


def test_wrong_page_number_is_corrected():
    match = find_quote("Mindsteprisen er fastsat til kr. 12.500.000 ekskl. moms.", 1, DOC, 90)
    assert match.verified and match.page == 2


def test_invented_quote_is_not_found():
    assert find_quote("Ejendommen er beliggende i byzone og kan bebygges frit.", 2, DOC, 90).verified is False


def test_quote_that_may_be_on_a_scanned_page_is_unverifiable():
    match = find_quote("Tekst som kun står på den scannede side og ikke andre steder.", 2, WITH_SCAN, 90)
    assert match.verified is None and match.page == 2


def test_numbers_in_danish_and_english_notation():
    assert contains_number("kr. 12.500.000 ekskl. moms", 12_500_000)
    assert contains_number("12,5 mio. kr.", 12_500_000)
    assert contains_number("bebyggelsesprocent på 40,5", 40.5)
    assert not contains_number("kr. 12.500.000", 13_000_000)


def test_dates_in_written_and_numeric_form():
    assert contains_date("overtagelse sker den 1. september 2026", "2026-09-01")
    assert contains_date("overtagelse 01.09.2026", "2026-09-01")
    assert not contains_date("den 1. september 2026", "2026-10-01")
