# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

from typing import cast

from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ObjectDoesNotExist
from django.template.defaultfilters import pluralize
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from birds import models
from birds.models import (
    Animal,
    Color,
    Event,
    Location,
    Measurement,
    Pairing,
    Plumage,
    Sample,
    Species,
    Status,
    Tag,
)


def choice_field(form: forms.BaseForm, name: str) -> forms.ModelChoiceField:
    """The form's model choice field `name`, to set its queryset"""
    return cast(forms.ModelChoiceField, form.fields[name])


def get_status_or_error(name: str):
    try:
        return Status.objects.get(name=name)
    except ObjectDoesNotExist as err:
        raise forms.ValidationError(
            _("No %(name)s status type - add one in admin"),
            params={"name": name},
        ) from err


class EventForm(forms.ModelForm):
    date = forms.DateField()
    location = forms.ModelChoiceField(
        queryset=Location.objects.filter(active=True), required=False
    )
    description = forms.CharField(widget=forms.Textarea, required=False)
    entered_by = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))

    class Meta:
        model = Event
        fields = ["date", "status", "location", "description", "entered_by"]


class MeasurementForm(forms.ModelForm):
    value = forms.FloatField(required=False)

    class Meta:
        model = Measurement
        fields = ["type", "value"]


class SampleForm(forms.ModelForm):
    class Meta:
        model = Sample
        fields = ["type", "source", "location", "comments", "date", "collected_by"]


class NewPairingForm(forms.Form):
    # the parent querysets depend on today's date, so they are set in __init__
    sire = forms.ModelChoiceField(queryset=Animal.objects.none())
    dam = forms.ModelChoiceField(queryset=Animal.objects.none())
    began_on = forms.DateField()
    purpose = forms.CharField(widget=forms.Textarea, required=False)
    entered_by = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))
    location = forms.ModelChoiceField(
        queryset=Location.objects.filter(nest=True), required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Animal.objects.with_dates().alive().order_by("band_color", "band_number")
        choice_field(self, "sire").queryset = qs.filter(sex=Animal.Sex.MALE)
        choice_field(self, "dam").queryset = qs.filter(sex=Animal.Sex.FEMALE)

    def clean_began_on(self):
        began_on = self.cleaned_data["began_on"]
        if began_on > timezone.localdate():
            raise forms.ValidationError(_("Start date cannot be in the future"))
        return began_on

    def clean(self):
        super().clean()
        data = self.cleaned_data
        # if began_on is missing or invalid, the field error is shown instead of
        # checking for overlapping pairings
        began_on = data.get("began_on")
        sire = data.get("sire")
        if sire is None:
            raise forms.ValidationError(_("Must provide a sire"))
        if sire.sex != Animal.Sex.MALE:
            raise forms.ValidationError(_("Sire is not male"))
        if sire.history.age_group() != models.ADULT_ANIMAL_NAME:
            raise forms.ValidationError(_("Sire is not an adult"))
        if not sire.history.is_alive():
            raise forms.ValidationError(_("Sire is not alive"))
        if sire.pairings().filter(ended_on__isnull=True).count():
            raise forms.ValidationError(_("Sire is already in an active pairing"))
        if began_on is not None:
            # the new pairing is open, so it overlaps any pairing that ends on
            # or after its start
            sire_overlaps = sire.pairings().filter(ended_on__gte=began_on)
            if sire_overlaps.count() > 0:
                raise forms.ValidationError(
                    _(
                        "Start date %(began_on)s overlaps with an existing pairing for sire: %(prev)s"
                    ),
                    code="invalid",
                    params=data | {"prev": sire_overlaps.first()},
                )
        dam = data.get("dam")
        if dam is None:
            raise forms.ValidationError(_("Must provide a dam"))
        if dam.sex != Animal.Sex.FEMALE:
            raise forms.ValidationError(_("Dam is not female"))
        if dam.history.age_group() != models.ADULT_ANIMAL_NAME:
            raise forms.ValidationError(_("Dam is not an adult"))
        if not dam.history.is_alive():
            raise forms.ValidationError(_("Dam is not alive"))
        if dam.pairings().filter(ended_on__isnull=True).count():
            raise forms.ValidationError(_("Dam is in an active pairing"))
        if began_on is not None:
            # the new pairing is open, so it overlaps any pairing that ends on
            # or after its start
            dam_overlaps = dam.pairings().filter(ended_on__gte=began_on)
            if dam_overlaps.count() > 0:
                raise forms.ValidationError(
                    _(
                        "Start date %(began_on)s overlaps with an existing pairing for dam: %(prev)s"
                    ),
                    code="invalid",
                    params=data | {"prev": dam_overlaps.first()},
                )
        return data


class EndPairingForm(forms.Form):
    ended_on = forms.DateField(required=True)
    location = forms.ModelChoiceField(queryset=Location.objects.all(), required=False)
    entered_by = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))
    comment = forms.CharField(widget=forms.Textarea, required=False)
    remove_unhatched = forms.BooleanField(required=False)

    def clean_ended_on(self):
        ended_on = self.cleaned_data["ended_on"]
        if ended_on > timezone.localdate():
            raise forms.ValidationError(_("End date cannot be in the future"))
        return ended_on


class BreedingCheckForm(forms.Form):
    # this should be active() only but it may be causing some weird and
    # difficult to replicate form validation errors
    pairing = forms.ModelChoiceField(
        queryset=Pairing.objects.all(), widget=forms.HiddenInput()
    )
    location = forms.ModelChoiceField(
        queryset=Location.objects.all(), widget=forms.HiddenInput()
    )
    eggs = forms.IntegerField(label="eggs", min_value=0)
    chicks = forms.IntegerField(label="chicks", min_value=0)

    def clean(self):
        super().clean()
        data = self.cleaned_data
        # skip the form-level checks until the field errors are fixed. This
        # includes an infrequent but difficult to reproduce condition where the
        # parent class has an error validating the "pairing" field.
        if self.errors:
            return data
        pairing = data["pairing"]
        initial_chicks = pairing.eggs().alive()
        initial_eggs = pairing.eggs().unhatched().existing().order_by("created_at")
        initial_eggs_count = initial_eggs.count()
        delta_chicks = data["chicks"] - initial_chicks.count()
        delta_eggs = data["eggs"] - initial_eggs_count + delta_chicks
        if delta_chicks < 0:
            raise forms.ValidationError(
                _("Lost chicks need to be removed manually by adding an event")
            )
        if delta_chicks > initial_eggs_count:
            raise forms.ValidationError(
                _("Not enough eggs to make %(chicks)d new chick%(plural)s"),
                params={"chicks": delta_chicks, "plural": pluralize(delta_chicks)},
            )
        data["hatch_status"] = get_status_or_error(models.BIRTH_EVENT_NAME)
        data["laid_status"] = get_status_or_error(models.UNBORN_CREATION_EVENT_NAME)
        data["lost_status"] = get_status_or_error(models.BAD_EGG_EVENT_NAME)

        data["hatched_eggs"] = initial_eggs[:delta_chicks]
        if delta_eggs < 0:
            data["added_eggs"] = 0
            data["lost_eggs"] = initial_eggs[delta_chicks : (delta_chicks - delta_eggs)]
        else:
            data["added_eggs"] = delta_eggs
            data["lost_eggs"] = []

        return data

    def change_summary(self):
        data = self.cleaned_data
        changes = []
        for _i in range(data["added_eggs"]):
            changes.append("laid an egg")
        for hatched_egg in data["hatched_eggs"]:
            changes.append(f"{hatched_egg} hatched")
        for lost_egg in data["lost_eggs"]:
            changes.append(f"{lost_egg} lost")
        if len(changes) == 0:
            return ["no changes"]
        else:
            return changes


class NestCheckUser(forms.Form):
    confirmed = forms.BooleanField()
    entered_by = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))
    comments = forms.CharField(widget=forms.Textarea, required=False)


class NewBandForm(forms.Form):
    """Form to assign a band to an existing bird, optionally updating sex and plumage"""

    banding_date = forms.DateField()
    band_color = forms.ModelChoiceField(
        queryset=Color.objects.filter(kind=Color.BandType.AVAILABLE), required=False
    )
    band_number = forms.IntegerField(min_value=1)
    sex = forms.ChoiceField(choices=Animal.Sex.choices, required=True)
    plumage = forms.ModelChoiceField(queryset=Plumage.objects.all(), required=False)
    location = forms.ModelChoiceField(
        queryset=Location.objects.filter(active=True), required=False
    )
    user = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))

    def clean(self):
        super().clean()
        data = self.cleaned_data
        # skip the form-level checks until the field errors are fixed
        if self.errors:
            return data
        data["band_status"] = get_status_or_error(models.BANDED_EVENT_NAME)
        if Animal.objects.filter(
            band_color=data.get("band_color"), band_number=data["band_number"]
        ).exists():
            raise forms.ValidationError(
                _(
                    "A bird already exists with band color %(band_color)s and number %(band_number)d."
                ),
                code="invalid",
                params=data,
            )
        return data


class TagChangeForm(forms.Form):
    """Form to update tags on an animal.

    Adding and removing tags happens through an HTMX view, so this form just
    handles the date and user comments used to generate an event logging the
    changes.

    """

    date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        help_text="Date of tag changes (defaults to today)",
        required=True,
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Optional comment about these tag changes...",
            }
        ),
        help_text="Optional comment to log with these changes",
    )
    entered_by = forms.ModelChoiceField(
        queryset=User.objects.filter(is_active=True),
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    def clean(self):
        super().clean()
        data = self.cleaned_data
        data["status"] = get_status_or_error(models.RESERVATION_EVENT_NAME)
        return data


class TagCreateForm(forms.ModelForm):
    description = forms.CharField(
        required=True,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Description of this tag",
            }
        ),
    )

    class Meta:
        model = Tag
        fields = (
            "name",
            "description",
        )


class SexForm(forms.Form):
    """Form to update an existing bird's sex"""

    date = forms.DateField()
    sex = forms.ChoiceField(choices=Animal.Sex.choices, required=True)
    description = forms.CharField(widget=forms.Textarea, required=False)
    entered_by = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))

    def clean(self):
        super().clean()
        data = self.cleaned_data
        data["status"] = get_status_or_error(models.NOTE_EVENT_NAME)
        return data


class NewAnimalForm(forms.Form):
    acq_status = forms.ModelChoiceField(
        queryset=Status.objects.filter(adds__isnull=False)
    )
    acq_date = forms.DateField()
    sex = forms.ChoiceField(
        choices=Animal.Sex.choices, initial=Animal.Sex.UNKNOWN_SEX, required=True
    )
    plumage = forms.ModelChoiceField(queryset=Plumage.objects.all(), required=False)
    # the parent querysets depend on today's date, so they are set in __init__
    sire = forms.ModelChoiceField(queryset=Animal.objects.none(), required=False)
    dam = forms.ModelChoiceField(queryset=Animal.objects.none(), required=False)
    species = forms.ModelChoiceField(queryset=Species.objects.all(), required=False)
    banding_date = forms.DateField()
    band_color = forms.ModelChoiceField(
        queryset=Color.objects.filter(kind=Color.BandType.AVAILABLE), required=False
    )
    band_number = forms.IntegerField(min_value=1)
    location = forms.ModelChoiceField(queryset=Location.objects.filter(active=True))
    comments = forms.CharField(widget=forms.Textarea, required=False)
    user = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Animal.objects.alive()
        choice_field(self, "sire").queryset = qs.filter(sex__exact="M")
        choice_field(self, "dam").queryset = qs.filter(sex__exact="F")

    def clean(self):
        super().clean()
        data = self.cleaned_data
        # skip the form-level checks until the field errors are fixed
        if self.errors:
            return data
        _status = get_status_or_error(models.BANDED_EVENT_NAME)
        if "acq_status" in data and data["acq_status"].name == models.BIRTH_EVENT_NAME:
            dam = data.get("dam")
            sire = data.get("sire")
            if dam is None or sire is None:
                raise forms.ValidationError(_("Parents required for hatched birds"))
            if dam.species != sire.species:
                raise forms.ValidationError(_("Parents must be the same species"))
            data["species"] = dam.species
        else:
            if data.get("species") is None:
                raise forms.ValidationError(
                    _("Species required for non-hatch acquisition")
                )
            data["dam"] = None
            data["sire"] = None
        if Animal.objects.filter(
            band_color=data.get("band_color"), band_number=data["band_number"]
        ).exists():
            raise forms.ValidationError(
                _(
                    "A bird already exists with band color %(band_color)s and number %(band_number)d."
                ),
                code="invalid",
                params=data,
            )
        return data


class NewEggForm(forms.Form):
    date = forms.DateField()
    user = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))
    comments = forms.CharField(widget=forms.Textarea, required=False)
