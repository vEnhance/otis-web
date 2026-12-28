import itertools
from decimal import Decimal
from typing import Any, ClassVar

from django import forms
from django.contrib.auth.models import User
from django.core.files import File
from django.db.models.query_utils import Q
from django.forms.forms import BaseForm

from core.models import EMAIL_PREFERENCE_FIELDS, Semester, Unit
from dashboard.models import PSet
from otisweb.utils import UPLOAD_SIZE_ATTRS, validate_upload_size
from roster.models import Student, StudentRegistration, UnitPetition
from roster.us_states import US_STATE_CHOICES


class UnitChoiceBoundField(forms.BoundField):
    @property
    def subject(self) -> str:
        first_unit_pair = self.field.choices[0]  # type: ignore
        first_unit_code = first_unit_pair[1]
        return first_unit_code[1]


class UnitChoiceField(forms.TypedMultipleChoiceField):
    def get_bound_field(self, form: BaseForm, field_name: str):
        return UnitChoiceBoundField(form, self, field_name)


class CurriculumForm(forms.Form):
    """A form which takes a list of units
    and puts together a form letting you pick a curriculum.

    units: the list of units
    original: a list of unit PK's
    """

    def __init__(self, *args: Any, **kwargs: Any):
        units = kwargs.pop("units")
        original = kwargs.pop("original", [])
        enabled = kwargs.pop("enabled", False)

        super().__init__(*args, **kwargs)

        for n, (name, group_iter) in enumerate(
            itertools.groupby(units, lambda u: u.group.name)
        ):
            group = list(group_iter)
            field_name = f"group-{n!s}"
            chosen_units = [unit for unit in group if unit.pk in original]

            form_kwargs: dict[str, Any] = {
                "label": name,
                "choices": tuple((unit.pk, unit.code) for unit in group),
                "help_text": " ".join([unit.code for unit in group]),
                "required": False,
                "label_suffix": "aoeu",
                "widget": forms.SelectMultiple(
                    attrs={"data-placeholder": "Search for a unit..."}
                ),
                "coerce": int,
                "empty_value": None,
                "disabled": not enabled,
                "initial": [unit.pk for unit in chosen_units],
            }
            self.fields[field_name] = UnitChoiceField(**form_kwargs)


class AdvanceUnitChoiceField(forms.ModelMultipleChoiceField):
    def __init__(self, *args: Any, **kwargs: Any):
        widget = kwargs.pop(
            "widget",
            forms.SelectMultiple(
                attrs={
                    "class": "otis-select",
                    "data-placeholder": "Search for a unit...",
                }
            ),
        )
        required = kwargs.pop("required", False)
        super().__init__(*args, widget=widget, required=required, **kwargs)


class FinalizeForm(forms.Form):
    MAX_TO_UNLOCK = 3

    def __init__(self, *args: Any, **kwargs: Any):
        student: Student = kwargs.pop("student")
        super().__init__(*args, **kwargs)
        self.fields["units_to_unlock"] = forms.ModelMultipleChoiceField(
            queryset=student.curriculum.select_related("group"),
            widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
            label="Units to unlock",
        )

    def clean_units_to_unlock(self):
        units = self.cleaned_data["units_to_unlock"]
        if len(units) > self.MAX_TO_UNLOCK:
            raise forms.ValidationError(
                f"Please pick at most {self.MAX_TO_UNLOCK} units to start with."
            )
        return units


class AdvanceForm(forms.Form):
    def __init__(self, *args: Any, **kwargs: Any):
        student = kwargs.pop("student")
        super().__init__(*args, **kwargs)

        self.fields["units_to_unlock"] = AdvanceUnitChoiceField(
            label="Unlock",
            queryset=(
                student.curriculum.exclude(
                    pk__in=student.unlocked_units.values_list("pk")
                ).exclude(
                    pk__in=PSet.objects.filter(student=student).values_list("unit__pk"),
                )
                if not args
                else Unit.objects.all()
            ),
            help_text="Units to unlock, already in curriculum.",
        )
        self.fields["units_to_open"] = AdvanceUnitChoiceField(
            label="Open",
            queryset=(
                Unit.objects.exclude(pk__in=student.unlocked_units.values_list("pk"))
                if not args
                else Unit.objects.all()
            ),
            help_text="Units to open (add and unlock).",
        )
        self.fields["units_to_add"] = AdvanceUnitChoiceField(
            label="Add",
            queryset=(
                Unit.objects.exclude(pk__in=student.curriculum.values_list("pk"))
                if not args
                else Unit.objects.all()
            ),
            help_text="Units to add without unlocking.",
        )
        self.fields["units_to_lock"] = AdvanceUnitChoiceField(
            label="Lock",
            queryset=student.unlocked_units.all() if not args else Unit.objects.all(),
            help_text="Units to remove from unlocked set.",
        )
        self.fields["units_to_drop"] = AdvanceUnitChoiceField(
            label="Drop",
            queryset=student.curriculum.all() if not args else Unit.objects.all(),
            help_text="Units to remove altogether.",
        )


class CompletedUnitChoiceField(forms.ModelChoiceField):
    completed_pks: frozenset[int] = frozenset()

    def label_from_instance(self, obj: Unit) -> str:
        label = super().label_from_instance(obj)
        return f"✔ {label}" if obj.pk in self.completed_pks else label


class PetitionForm(forms.ModelForm):
    unit = CompletedUnitChoiceField(queryset=Unit.objects.all())

    def __init__(self, *args: Any, **kwargs: Any):
        student: Student = kwargs.pop("student")
        super().__init__(*args, **kwargs)
        self.fields["unit"].completed_pks = frozenset(  # type: ignore
            PSet.objects.filter(student__user=student.user, status="A").values_list(
                "unit_id", flat=True
            )
        )
        # TODO this breaks ordering, might want to fix
        curriculum_pks = student.curriculum.all().values_list("pk", flat=True)
        queryset = Unit.objects.filter(
            Q(group__hidden=False) | Q(pk__in=curriculum_pks)
        )
        self.fields["unit"].queryset = queryset  # type: ignore
        self.fields["unit"].empty_label = "Search for a unit..."  # type: ignore

    class Meta:
        model = UnitPetition
        fields = ("unit", "action_type", "explanation")
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "explanation": forms.Textarea(attrs={"cols": 40, "rows": 3}),
        }


class DecisionForm(forms.ModelForm):
    given_name = forms.CharField(
        label="First name (given name)",
        max_length=128,
        help_text="Your given (first) name, can be more than one. Please use a real name.",
    )
    surname = forms.CharField(
        label="Last name (surname)",
        max_length=128,
        help_text="Your family (last) name. Please use a real name.",
    )
    email_address = forms.EmailField(
        label="Your email address (one you check)",
        help_text="The email you want Evan to contact you with",
    )
    passcode = forms.CharField(
        max_length=128,
        label="Invitation passcode",
        help_text="This is provided in your acceptance letter and registration instructions on apply.evanchen.cc.",
    )
    gender = forms.ChoiceField(
        choices=StudentRegistration.GENDER_CHOICES,
        widget=forms.RadioSelect(),
    )

    email_on_announcement = forms.BooleanField(
        label="Receive emails for announcements",
        help_text="Receive all-student announcements. If this is set to False, announcements will only appear on OTIS-WEB.",
        required=False,
    )
    email_on_petition_complete = forms.BooleanField(
        label="Receive email on petition processed",
        help_text="Receive an email when your petition has been processed.",
        required=False,
    )
    email_on_pset_complete = forms.BooleanField(
        label="Receive email on completed problem set",
        help_text="Receive an email when your problem sets are checked off.",
        required=False,
    )
    email_on_suggestion_processed = forms.BooleanField(
        label="Receive email on suggestion processed",
        help_text="Receive an email when your problem suggestion status is updated.",
        required=False,
    )

    class Meta:
        model = StudentRegistration
        fields = (
            "given_name",
            "surname",
            "email_address",
            "gender",
            "graduation_year",
            "school_name",
            "country",
            "us_state",
            "aops_username",
            "agreement_form",
            "passcode",
            "parent_email",
        ) + EMAIL_PREFERENCE_FIELDS
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "agreement_form": forms.ClearableFileInput(attrs=UPLOAD_SIZE_ATTRS)
        }

    def clean_agreement_form(self) -> File:
        agreement_form = self.cleaned_data["agreement_form"]
        validate_upload_size(agreement_form)
        return agreement_form


class BackfillUSStateForm(forms.Form):
    """Just the state dropdown, rendered inline in the portal alert."""

    us_state = forms.ChoiceField(
        choices=(("", "Choose your state..."),) + US_STATE_CHOICES,
        label="Your state",
        widget=forms.Select(attrs={"class": "form-select", "aria-label": "Your state"}),
    )


class UserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")


class LinkAssistantForm(forms.Form):
    student = forms.ModelChoiceField(
        queryset=Student.objects.filter(
            semester__active=True,
            assistants__isnull=True,
        ),
        empty_label="Search for a student...",
        label="Student to claim",
    )


class UserLookupForm(forms.Form):
    query = forms.CharField(
        label="Search query",
        help_text="Email, Django username, social account username, or real name.",
    )


class UserMergeForm(forms.Form):
    """Folds a duplicate account (the impostor)
    into the account which is kept (the crewmate)."""

    impostor = forms.ModelChoiceField(
        queryset=User.objects.all(),
        widget=forms.NumberInput,
        label="Impostor's user PK",
        help_text="Sus. This account is deactivated and emptied out.",
    )
    crewmate = forms.ModelChoiceField(
        queryset=User.objects.all(),
        widget=forms.NumberInput,
        label="Crewmate's user PK",
        help_text="The genuine account, which inherits everything.",
    )
    # Set only by the confirmation page; a bare submission is a dry run.
    confirmed = forms.BooleanField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args: Any, **kwargs: Any):
        # On the confirmation page the two PK's are settled already,
        # so they ride along as hidden inputs instead of editable boxes.
        hide_users = kwargs.pop("hide_users", False)
        super().__init__(*args, **kwargs)
        if hide_users:
            self.fields["impostor"].widget = forms.HiddenInput()
            self.fields["crewmate"].widget = forms.HiddenInput()

    def clean(self) -> dict[str, Any]:
        cleaned_data: dict[str, Any] = super().clean() or {}
        impostor: User | None = cleaned_data.get("impostor")
        crewmate: User | None = cleaned_data.get("crewmate")
        if impostor is None or crewmate is None:
            return cleaned_data
        if impostor == crewmate:
            raise forms.ValidationError(
                "The impostor and the crewmate need to be distinct accounts."
            )
        if impostor.is_superuser or impostor.is_staff:
            raise forms.ValidationError(
                f"Refusing to deactivate {impostor.username}, who is staff. "
                "Merge this one by hand."
            )
        # Student has unique_together (user, semester), so a shared semester
        # would make the move blow up; bail out rather than merge halfway.
        clashes = Semester.objects.filter(student__user=impostor).filter(
            student__user=crewmate
        )
        if clashes.exists():
            names = ", ".join(str(semester) for semester in clashes)
            raise forms.ValidationError(
                f"Both accounts have a student for {names}. "
                "Delete the redundant student(s) first."
            )
        return cleaned_data


class MassLateFeeForm(forms.Form):
    """Charges a late fee to every invoice with an overdue payment."""

    amount = forms.DecimalField(
        initial=60,
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.01"),
        label="Late fee",
        help_text="Added to the extras field of each invoice listed below.",
    )
    confirmed = forms.BooleanField(
        label="I have looked over the preview",
        help_text="Nothing is charged until this box is checked.",
    )
