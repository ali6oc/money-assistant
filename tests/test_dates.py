from datetime import date

from money_assistant.dates import bill_dates, day_in_month, every_n_days, monthly_paydays


def test_31st_becomes_the_last_day_of_short_months():
    assert day_in_month(2026, 2, 31) == date(2026, 2, 28)
    assert day_in_month(2028, 2, 31) == date(2028, 2, 29)
    assert day_in_month(2026, 4, 31) == date(2026, 4, 30)


def test_weekend_bills_are_taken_on_monday():
    # 15 August 2026 is a Saturday.
    assert bill_dates(15, date(2026, 8, 1), date(2026, 8, 31)) == [date(2026, 8, 17)]


def test_weekend_pay_arrives_on_friday():
    assert monthly_paydays(15, date(2026, 8, 1), date(2026, 8, 31)) == [date(2026, 8, 14)]


def test_bill_from_last_month_can_be_taken_this_month():
    # 31 October 2026 is a Saturday, so that bill is taken on 2 November.
    assert bill_dates(31, date(2026, 11, 1), date(2026, 11, 29)) == [date(2026, 11, 2)]


def test_pay_due_next_month_can_arrive_this_month():
    # 1 November 2026 is a Sunday, so that pay arrives on Friday 30 October.
    assert monthly_paydays(1, date(2026, 10, 15), date(2026, 10, 31)) == [date(2026, 10, 30)]


def test_both_ends_of_the_range_count():
    assert bill_dates(1, date(2026, 12, 1), date(2027, 1, 1)) == [
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_weekly_dates_line_up_with_a_known_payday():
    first = date(2025, 1, 3)
    expected = [date(2026, 12, 4), date(2026, 12, 11)]
    assert every_n_days(first, 7, date(2026, 12, 1), date(2026, 12, 11)) == expected


def test_nothing_is_paid_before_the_first_payday():
    first = date(2026, 12, 4)
    assert every_n_days(first, 7, date(2026, 11, 1), date(2026, 12, 5)) == [first]
