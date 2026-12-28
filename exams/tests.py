import datetime
import zoneinfo

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.messages.storage.cookie import CookieStorage
from django.core.exceptions import ValidationError
from django.http.request import HttpRequest
from django.test.client import RequestFactory
from django.test.utils import override_settings
from django.utils import timezone
from freezegun import freeze_time

from core.factories import SemesterFactory, UserFactory
from exams.admin import PracticeExamAdmin
from exams.calculator import expr_compute
from exams.factories import PracticeExamFactory, QuizFactory
from exams.models import ExamAttempt, PracticeExam, expr_validator
from roster.factories import StudentFactory
from roster.models import Student, StudentStanding

UTC = datetime.UTC


def check_calculator(expr: str, out: float):
    v = expr_compute(expr)
    assert v is not None
    assert v == pytest.approx(out)


@pytest.mark.django_db
def test_arithmetic():
    check_calculator("1/3^4", 1 / 81)
    check_calculator("(2*sqrt(2))^2 - 4^(3/2)", 0)
    check_calculator("16900/4*pi", 13273.2289614)


@pytest.mark.django_db
def test_unary_minus_precedence():
    # a minus binds looser than the exponent above it
    check_calculator("-2^2", -4)
    check_calculator("-2^3^2", -512)
    check_calculator("-(2+3)^2", -25)
    check_calculator("3-2^2", -1)
    check_calculator("(-2)^2", 4)

    # ... but the exponent itself may still be signed
    check_calculator("2^-2", 0.25)
    check_calculator("-2^-2", -0.25)
    check_calculator("4^-1^2", 0.25)

    check_calculator("--2", 2)
    check_calculator("-+-2", 2)
    check_calculator("3*-2", -6)
    check_calculator("2--3", 5)


@pytest.mark.django_db
def test_huge_exponents():
    # answers that are merely large should still evaluate exactly
    check_calculator("2^1000", 4**500)
    check_calculator("2^1000 - 4^500", 0)
    check_calculator("10^999", 10**999)

    # ... but anything past the cap must bail out rather than hang the server
    for expr in ("9^9^9", "10^1001", "(-3)^10^500", "(10^600)^10", "2^(10^100)"):
        with pytest.raises(OverflowError):
            expr_compute(expr)

    # these are harmless: Python falls back to floats and answers immediately
    check_calculator("9^(-9^9)", 0)
    check_calculator("0.5^(9^9)", 0)
    check_calculator("1^(9^9)", 1)

    with pytest.raises(ValidationError):
        expr_validator("9^9^9")


@pytest.mark.django_db
def test_quiz_deadline_without_due_date():
    assert QuizFactory.create(due_date=None).deadline is None


@pytest.mark.django_db
@pytest.mark.parametrize("viewer", ["Asia/Manila", "America/Los_Angeles"])
def test_quiz_dates_ignore_active_timezone(viewer):
    quiz = QuizFactory.create(
        start_date=datetime.date(2021, 7, 1), due_date=datetime.date(2021, 7, 31)
    )
    with timezone.override(zoneinfo.ZoneInfo(viewer)):
        with freeze_time("2021-06-30T09:59:59Z"):
            assert not quiz.started
        with freeze_time("2021-06-30T10:00:00Z"):
            assert quiz.started
        with freeze_time("2021-07-22T11:59:59Z"):
            assert not quiz.was_extended
        with freeze_time("2021-07-22T12:00:00Z"):
            assert quiz.was_extended
        with freeze_time("2021-08-01T11:59:59Z"):
            assert not quiz.overdue
        with freeze_time("2021-08-01T12:00:00Z"):
            assert quiz.overdue


@pytest.mark.django_db
def test_pdf():
    pass


@pytest.fixture
def exam_setup():
    semester = SemesterFactory(active=True, exam_family="Waltz")
    semester_old = SemesterFactory(active=False, exam_family="Waltz")
    alice = StudentFactory.create(
        user__username="alice",
        semester=semester,
        user__first_name="Alice",
        user__last_name="Aardvark",
    )
    bob = StudentFactory.create(
        user__username="bob",
        semester=semester_old,
        user__first_name="Bob",
        user__last_name="Beta",
    )
    dead = StudentFactory.create(
        user__username="dead",
        standing=StudentStanding.DROPPED,
        semester=semester,
        user__first_name="Dead",
        user__last_name="Derp",
    )

    with override_settings(TESTING_NEEDS_MOCK_MEDIA=True):
        for factory in (PracticeExamFactory, QuizFactory):
            for family in ("Waltz", "Foxtrot"):
                factory.create(
                    start_date=datetime.datetime(2020, 1, 1, tzinfo=UTC),
                    due_date=datetime.datetime(2020, 12, 31, tzinfo=UTC),
                    family=family,
                    number=1,
                )
    PracticeExam.objects.filter(is_test=False).update(
        answer1=1000,
        answer2=2000,
        answer3=3000,
        answer4=4000,
        answer5=5000,
    )

    return {
        "semester": semester,
        "semester_old": semester_old,
        "alice": alice,
        "bob": bob,
        "dead": dead,
    }


@pytest.mark.django_db
def test_exam_pdf(otis, exam_setup):
    exam_waltz = PracticeExam.objects.get(family="Waltz", is_test=True)
    exam_foxtrot = PracticeExam.objects.get(family="Foxtrot", is_test=True)

    with freeze_time("2018-01-01", tz_offset=0):
        otis.login("alice")
        otis.get_denied("exam-pdf", exam_waltz.pk)
        otis.get_denied("exam-pdf", exam_foxtrot.pk)
    with freeze_time("2020-06-05", tz_offset=0):
        otis.login("alice")
        otis.get_20x("exam-pdf", exam_waltz.pk)
        otis.get_denied("exam-pdf", exam_foxtrot.pk)
    with freeze_time("2022-12-31", tz_offset=0):
        otis.login("alice")
        otis.get_20x("exam-pdf", exam_waltz.pk)
        otis.get_denied("exam-pdf", exam_foxtrot.pk)

    with freeze_time("2020-06-05", tz_offset=0):
        otis.login("dead")
        otis.get_denied("exam-pdf", exam_waltz.pk)
        otis.get_denied("exam-pdf", exam_foxtrot.pk)

    staff = UserFactory.create(is_staff=True)
    with freeze_time("2018-01-01", tz_offset=0):
        otis.login(staff)
        otis.get_20x("exam-pdf", exam_waltz.pk)
        otis.get_20x("exam-pdf", exam_foxtrot.pk)
    with freeze_time("2020-06-05", tz_offset=0):
        otis.login(staff)
        otis.get_20x("exam-pdf", exam_waltz.pk)
        otis.get_20x("exam-pdf", exam_foxtrot.pk)
    with freeze_time("2022-12-31", tz_offset=0):
        otis.login(staff)
        otis.get_20x("exam-pdf", exam_waltz.pk)
        otis.get_20x("exam-pdf", exam_foxtrot.pk)


@pytest.mark.django_db
def test_quiz(otis, exam_setup):
    alice = exam_setup["alice"]
    quiz_waltz = PracticeExam.objects.get(family="Waltz", is_test=False)
    quiz_foxtrot = PracticeExam.objects.get(family="Foxtrot", is_test=False)
    test_waltz = PracticeExam.objects.get(family="Waltz", is_test=True)
    test_foxtrot = PracticeExam.objects.get(family="Foxtrot", is_test=True)

    with freeze_time("2018-01-01", tz_offset=0):
        otis.login("alice")
        otis.get_denied("quiz", alice.pk, quiz_waltz.pk)
        otis.get_denied("quiz", alice.pk, test_waltz.pk)
        otis.get_denied("quiz", alice.pk, test_foxtrot.pk)
        otis.get_denied("quiz", alice.pk, quiz_foxtrot.pk)
    with freeze_time("2020-06-05", tz_offset=0):
        otis.login("dead")
        otis.get_denied(
            "quiz", Student.objects.get(user__username="dead").pk, quiz_waltz.pk
        )
        otis.login("alice")
        otis.get_denied("quiz", alice.pk, test_waltz.pk)
        otis.get_denied("quiz", alice.pk, test_foxtrot.pk)
        otis.get_denied("quiz", alice.pk, quiz_foxtrot.pk)

        # OK, now actually take a quiz, lol
        resp_before_submit = otis.get_20x("quiz", alice.pk, quiz_waltz.pk)
        # the submit form is offered only while there is no attempt yet
        assert resp_before_submit.context.get("attempt") is None

        # submit quiz improperly
        resp_after_improper = otis.post_20x(
            "quiz",
            alice.pk,
            quiz_waltz.pk,
            data={
                "guess1": r"$@#%$@#\^__meow__^%&*(==",
                "guess2": "2000",
            },
        )
        # the malformed guess fails validation, so nothing was recorded
        assert resp_after_improper.context.get("attempt") is None

        # submit quiz properly
        resp_after_submit = otis.post_20x(
            "quiz",
            alice.pk,
            quiz_waltz.pk,
            data={
                "guess1": "1337",
                "guess2": "2000",
                "guess3": "30+100",  # pretend it's a typo for 30 x 100 I guess
                "guess4": "2^5*5^3",
            },
        )
        # 2000 matches outright; 2^5*5^3 evaluates to 4000; 30+100 does not
        # reach 3000, and an empty guess never scores
        rows = resp_after_submit.context["rows"]
        assert [r["correct"] for r in rows] == [False, True, False, True, False]
        assert [r["accepted"] for r in rows] == ["1000", "2000", "3000", "4000", "5000"]
        assert resp_after_submit.context["attempt"].score == 2

        # verify that the attempt is saved properly
        a = ExamAttempt.objects.get(student__user__username="alice")
        assert a.score == 2
        assert a.guess1 == "1337"
        assert a.guess2 == "2000"
        assert a.guess3 == "30+100"
        assert a.guess4 == "2^5*5^3"
        assert a.guess5 == ""

        # refresh the page
        resp_after_refresh = otis.get_ok("quiz", alice.pk, quiz_waltz.pk)
        assert resp_after_submit.content.decode() == resp_after_refresh.content.decode()

        # Try to resubmit the quiz (despite existing submission); should fail
        otis.post_denied("quiz", alice.pk, quiz_waltz.pk, data={"guess1": "7*191"})

        bob = Student.objects.get(user__username="bob")
        otis.login("bob")
        otis.post_denied("quiz", bob.pk, quiz_waltz.pk, data={"answer1": 1337})

    with freeze_time("2022-12-31", tz_offset=0):
        a.delete()  # make sure we can't resubmit
        otis.login("alice")
        otis.post_denied("quiz", alice.pk, quiz_waltz.pk, data={"answer1": 1337})


@pytest.mark.django_db
def test_admin_postpone_two_years():
    with override_settings(TESTING_NEEDS_MOCK_MEDIA=False):
        shifted = PracticeExamFactory.create(
            start_date=datetime.date(2020, 2, 29),
            due_date=datetime.date(2020, 12, 31),
        )
        no_dates = PracticeExamFactory.create(start_date=None, due_date=None)
        untouched = PracticeExamFactory.create(
            start_date=datetime.date(2020, 1, 1),
            due_date=datetime.date(2020, 6, 1),
        )

    admin = PracticeExamAdmin(PracticeExam, AdminSite())
    request: HttpRequest = RequestFactory().get("/")
    request._messages = CookieStorage(request)
    admin.postpone_two_years(request, PracticeExam.objects.exclude(pk=untouched.pk))

    shifted.refresh_from_db()
    assert shifted.start_date == datetime.date(2022, 2, 28)  # 2022 isn't a leap year
    assert shifted.due_date == datetime.date(2022, 12, 31)

    no_dates.refresh_from_db()
    assert no_dates.start_date is None
    assert no_dates.due_date is None

    untouched.refresh_from_db()
    assert untouched.start_date == datetime.date(2020, 1, 1)
    assert untouched.due_date == datetime.date(2020, 6, 1)
