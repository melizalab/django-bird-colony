# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

import datetime
import importlib
import types
import warnings
from collections import Counter
from contextlib import contextmanager
from unittest import mock

import pytest
from django.forms import formset_factory

from birds import forms as birds_forms
from birds import models
from birds.forms import (
    BreedingCheckForm,
    EndPairingForm,
    NewAnimalForm,
    NewBandForm,
    NewPairingForm,
    SexForm,
    TagChangeForm,
)
from birds.models import (
    Animal,
    Color,
    Event,
    Location,
    Pairing,
    Plumage,
    Species,
    Status,
)

warnings.filterwarnings("error")


def today() -> datetime.date:
    return datetime.date.today()


def dt_days(days: int) -> datetime.timedelta:
    return datetime.timedelta(days=days)


@contextmanager
def forms_imported_on(day: datetime.date):
    """Reload birds.forms as if the server had been started on `day`"""

    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return day

    fake = types.SimpleNamespace(
        **{k: v for k, v in vars(datetime).items() if not k.startswith("__")}
    )
    fake.date = FakeDate
    try:
        with mock.patch.object(models, "datetime", fake):
            module = importlib.reload(birds_forms)
        yield module
    finally:
        importlib.reload(birds_forms)


@pytest.mark.django_db
class TestSexForm:
    def test_without_note_status(self):
        user = models.get_sentinel_user()
        form = SexForm({"date": today(), "sex": "M", "entered_by": user})
        assert not form.is_valid()

    def test_with_note_status(self):
        _ = Status.objects.get_or_create(name=models.NOTE_EVENT_NAME)
        user = models.get_sentinel_user()
        form = SexForm({"date": today(), "sex": "M", "entered_by": user})
        assert form.is_valid()


@pytest.mark.django_db
class TestTagChangeForm:
    def test_without_reservation_status(self):
        user = models.get_sentinel_user()
        form = TagChangeForm({"date": today(), "entered_by": user})
        assert not form.is_valid()

    def test_with_reservation_status(self):
        _ = Status.objects.get_or_create(name=models.RESERVATION_EVENT_NAME)
        user = models.get_sentinel_user()
        form = TagChangeForm({"date": today(), "entered_by": user})
        assert form.is_valid()


class TestNewBandForm:
    @pytest.fixture(autouse=True)
    def setup_data(self, db):
        species = Species.objects.create(
            common_name="eurasian magpie", genus="pica", species="pica", code="EUMA"
        )
        self.plumage = Plumage.objects.create(name="standard")
        self.color = Color.objects.create(name="blue", abbrv="bl", kind="available")
        self.historical_color = Color.objects.create(
            name="old", abbrv="ol", kind=Color.BandType.HISTORICAL
        )
        self.external_color = Color.objects.create(
            name="other", abbrv="ot", kind=Color.BandType.EXTERNAL
        )
        self.location = Location.objects.create(name="home")
        self.animal = Animal.objects.create(
            species=species,
            sex=Animal.Sex.MALE,
            band_color=self.color,
            plumage=self.plumage,
            band_number=20,
        )

    def test_without_banded_status(self):
        user = models.get_sentinel_user()
        form = NewBandForm(
            {
                "banding_date": today(),
                "band_number": 10,
                "sex": "M",
                "user": user,
            }
        )
        assert not form.is_valid()

    def test_with_banded_status(self):
        _ = Status.objects.get_or_create(name=models.BANDED_EVENT_NAME)
        user = models.get_sentinel_user()
        form = NewBandForm(
            {
                "banding_date": today(),
                "band_number": 10,
                "sex": "M",
                "user": user,
            }
        )
        assert form.is_valid()

    def test_band_already_exists(self):
        _ = Status.objects.get_or_create(name=models.BANDED_EVENT_NAME)
        user = models.get_sentinel_user()
        form = NewBandForm(
            {
                "banding_date": today(),
                "band_color": self.color,
                "band_number": 20,
                "sex": "M",
                "user": user,
            }
        )
        assert not form.is_valid()

    def test_with_all_fields(self):
        _ = Status.objects.get_or_create(name=models.BANDED_EVENT_NAME)
        user = models.get_sentinel_user()
        form = NewBandForm(
            {
                "banding_date": today(),
                "band_color": self.color,
                "plumage": self.plumage,
                "location": self.location,
                "band_number": 40,
                "sex": "F",
                "user": user,
            }
        )
        assert form.is_valid()

    def test_band_color_options_exclude_historical_and_external(self):
        form = NewBandForm()
        assert Counter(form.fields["band_color"].queryset) == Counter([self.color])
        html = str(form["band_color"])
        assert self.color.name in html
        assert self.historical_color.name not in html
        assert self.external_color.name not in html

    @pytest.mark.parametrize("color_attr", ["historical_color", "external_color"])
    def test_historical_and_external_band_colors_rejected(self, color_attr):
        _ = Status.objects.get_or_create(name=models.BANDED_EVENT_NAME)
        user = models.get_sentinel_user()
        color = getattr(self, color_attr)
        form = NewBandForm(
            {
                "banding_date": today(),
                "band_color": color.pk,
                "band_number": 10,
                "sex": "M",
                "user": user,
            }
        )
        assert not form.is_valid()
        assert "band_color" in form.errors


class TestNewAnimalForm:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        status = models.get_birth_event_type()
        birthday = today() - dt_days(365)
        self.user = models.get_sentinel_user()
        self.location = Location.objects.get(pk=2)
        self.species = Species.objects.get(pk=1)
        self.color = Color.objects.create(name="teal", abbrv="tl")
        self.historical_color = Color.objects.create(
            name="old", abbrv="ol", kind=Color.BandType.HISTORICAL
        )
        self.external_color = Color.objects.create(
            name="other", abbrv="ot", kind=Color.BandType.EXTERNAL
        )
        self.sire = Animal.objects.create_with_event(
            species=self.species,
            status=status,
            date=birthday,
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=self.species,
            status=status,
            date=birthday,
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.FEMALE,
        )

    def test_add_by_transfer(self):
        acq_on = today() - dt_days(10)
        acq_status = Status.objects.get(name="transferred in")
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": acq_on,
                "banding_date": today(),
                "sex": "M",
                "species": self.species,
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert form.is_valid()

    def test_band_color_options_exclude_historical_and_external(self):
        form = NewAnimalForm()
        options = form.fields["band_color"].queryset
        assert self.color in options
        assert self.historical_color not in options
        assert self.external_color not in options
        html = str(form["band_color"])
        assert self.color.name in html
        assert self.historical_color.name not in html
        assert self.external_color.name not in html

    def test_default_band_color_kind_is_available(self):
        assert self.color.kind == Color.BandType.AVAILABLE

    @pytest.mark.parametrize("color_attr", ["historical_color", "external_color"])
    def test_historical_and_external_band_colors_rejected(self, color_attr):
        acq_status = Status.objects.get(name="transferred in")
        color = getattr(self, color_attr)
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": today() - dt_days(10),
                "banding_date": today(),
                "sex": "M",
                "species": self.species,
                "band_color": color.pk,
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert not form.is_valid()
        assert "band_color" in form.errors

    def test_available_band_color_accepted(self):
        acq_status = Status.objects.get(name="transferred in")
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": today() - dt_days(10),
                "banding_date": today(),
                "sex": "M",
                "species": self.species,
                "band_color": self.color.pk,
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert form.is_valid(), form.errors

    def test_add_by_transfer_requires_species(self):
        acq_on = today() - dt_days(10)
        acq_status = Status.objects.get(name="transferred in")
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": acq_on,
                "banding_date": today(),
                "sex": "M",
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert not form.is_valid()

    def test_add_from_parents(self):
        acq_on = today() - dt_days(10)
        acq_status = models.get_birth_event_type()
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": acq_on,
                "banding_date": today(),
                "sex": "U",
                "sire": self.sire,
                "dam": self.dam,
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert form.is_valid()

    def test_add_from_one_parent(self):
        acq_on = today() - dt_days(10)
        acq_status = models.get_birth_event_type()
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": acq_on,
                "banding_date": today(),
                "sex": "U",
                "sire": self.sire,
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert not form.is_valid()

    def test_add_from_mismatched_parent(self):
        acq_on = today() - dt_days(10)
        acq_status = models.get_birth_event_type()
        species = Species.objects.create(
            common_name="eurasian magpie", genus="pica", species="pica", code="EUMA"
        )
        wrong_dam = Animal.objects.create_with_event(
            species=species,
            status=acq_status,
            date=today() - dt_days(10),
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.MALE,
        )
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": acq_on,
                "banding_date": today(),
                "sex": "U",
                "sire": self.sire,
                "dam": wrong_dam,
                "band_number": 100,
                "location": self.location,
                "user": self.user,
            }
        )
        assert not form.is_valid()

    def test_band_already_exists(self):
        acq_on = today() - dt_days(10)
        acq_status = Status.objects.get(name="transferred in")
        form = NewAnimalForm(
            {
                "acq_status": acq_status,
                "acq_date": acq_on,
                "banding_date": today(),
                "sex": "M",
                "species": self.species,
                "band_number": 1,
                "location": self.location,
                "user": self.user,
            }
        )
        assert not form.is_valid()


class TestNewPairingForm:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        birthday = today() - dt_days(365)
        self.status = models.get_birth_event_type()
        self.user = models.get_sentinel_user()
        self.location = Location.objects.get(pk=2)
        self.species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=self.species,
            status=self.status,
            date=birthday,
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=self.species,
            status=self.status,
            date=birthday,
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.FEMALE,
        )

    def test_create_new_pairing(self):
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert form.is_valid()

    def test_wrong_sex(self):
        form = NewPairingForm(
            {
                "sire": self.dam,
                "dam": self.sire,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert not form.is_valid()

    def test_not_alive(self):
        dead_sire = Animal.objects.create(species=self.species, sex=Animal.Sex.MALE)
        form = NewPairingForm(
            {
                "sire": dead_sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert not form.is_valid()
        dead_dam = Animal.objects.create(species=self.species, sex=Animal.Sex.FEMALE)
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": dead_dam,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert not form.is_valid()

    def test_not_adults(self):
        invalid_sire = Animal.objects.create_with_event(
            species=self.species,
            status=self.status,
            date=today() - dt_days(5),
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        form = NewPairingForm(
            {
                "sire": invalid_sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert not form.is_valid()
        invalid_dam = Animal.objects.create_with_event(
            species=self.species,
            status=self.status,
            date=today() - dt_days(5),
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.FEMALE,
            band_number=1,
        )
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": invalid_dam,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert not form.is_valid()

    def test_in_active_pairing(self):
        _pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
        )
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today(),
            }
        )
        assert not form.is_valid()
        assert "already in an active pairing" in str(form.non_field_errors())

    def test_overlaps_pairing(self):
        _pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(50),
            ended_on=today() - dt_days(5),
        )
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today() - dt_days(10),
            }
        )
        assert not form.is_valid()
        assert "overlaps with an existing pairing for sire" in str(
            form.non_field_errors()
        )

    def test_rejects_missing_began_on(self):
        form = NewPairingForm(
            {"sire": self.sire.pk, "dam": self.dam.pk, "entered_by": self.user.pk}
        )
        assert not form.is_valid()
        assert "began_on" in form.errors

    def test_rejects_began_on_in_future(self):
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today() + dt_days(1),
            }
        )
        assert not form.is_valid()
        assert "cannot be in the future" in str(form.errors["began_on"])

    def test_accepts_began_on_in_past(self):
        form = NewPairingForm(
            {
                "sire": self.sire,
                "dam": self.dam,
                "entered_by": self.user,
                "began_on": today() - dt_days(100),
            }
        )
        assert form.is_valid()


@pytest.mark.django_db
class TestEndPairingForm:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.user = models.get_sentinel_user()

    @pytest.mark.parametrize("days_ago", [0, 100])
    def test_accepts_ended_on_today_or_earlier(self, days_ago):
        form = EndPairingForm(
            {"ended_on": today() - dt_days(days_ago), "entered_by": self.user}
        )
        assert form.is_valid()

    def test_rejects_ended_on_in_future(self):
        form = EndPairingForm(
            {"ended_on": today() + dt_days(1), "entered_by": self.user}
        )
        assert not form.is_valid()
        assert "cannot be in the future" in str(form.errors["ended_on"])


class TestBreedingCheckForm:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        self.user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=self.user,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=self.user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )
        self.nest = Location.objects.filter(nest=True).first()
        self.pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="testing",
            entered_by=self.user,
            location=self.nest,
        )

    def test_nest_check_no_change(self):
        _egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        child = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        _event = Event.objects.create(
            animal=child,
            date=today(),
            status=models.get_birth_event_type(),
            entered_by=self.user,
        )
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 1, "chicks": 1},
        )
        assert form.is_valid()
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter(["no changes"])

    def test_nest_check_add_egg(self):
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 1, "chicks": 0}
        )
        assert form.is_valid()
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 1
        assert Counter(form.change_summary()) == Counter(["laid an egg"])

    def test_nest_check_hatch_egg(self):
        egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 0, "chicks": 1},
        )
        assert form.is_valid()
        assert Counter(form.cleaned_data["hatched_eggs"]) == Counter([egg])
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter([f"{egg} hatched"])

    def test_nest_check_hatch_egg_from_many(self):
        egg_1 = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        _egg_2 = self.pairing.create_egg(today() - dt_days(4), entered_by=self.user)
        _egg_3 = self.pairing.create_egg(today() - dt_days(3), entered_by=self.user)
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 2, "chicks": 1},
        )
        assert form.is_valid()
        assert Counter(form.cleaned_data["hatched_eggs"]) == Counter([egg_1])
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter([f"{egg_1} hatched"])

    def test_nest_check_lose_egg(self):
        egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 0, "chicks": 0},
        )
        assert form.is_valid()
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert Counter(form.cleaned_data["lost_eggs"]) == Counter([egg])
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter([f"{egg} lost"])

    def test_nest_check_hatch_egg_lose_egg(self):
        egg_1 = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        egg_2 = self.pairing.create_egg(today() - dt_days(4), entered_by=self.user)
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 0, "chicks": 1},
        )
        assert form.is_valid()
        assert Counter(form.cleaned_data["hatched_eggs"]) == Counter([egg_1])
        assert Counter(form.cleaned_data["lost_eggs"]) == Counter([egg_2])
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter(
            [f"{egg_1} hatched", f"{egg_2} lost"]
        )

    def test_nest_check_dead_chicks_not_counted(self):
        _egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        child = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        _event = Event.objects.create(
            animal=child,
            date=today() - dt_days(4),
            status=models.get_birth_event_type(),
            entered_by=self.user,
        )
        _event = Event.objects.create(
            animal=child,
            date=today(),
            status=models.get_death_event_type(),
            entered_by=self.user,
        )
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 1, "chicks": 0},
        )
        assert form.is_valid(), "Dead chick was counted as alive"
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0

    def test_nest_check_lost_eggs_not_counted(self):
        egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        _event = Event.objects.create(
            animal=egg,
            date=today() - dt_days(2),
            status=Status.objects.get(name=models.BAD_EGG_EVENT_NAME),
            entered_by=self.user,
        )
        form = BreedingCheckForm(
            {"pairing": self.pairing, "location": self.nest, "eggs": 0, "chicks": 0},
        )
        assert form.is_valid()
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0

    def test_nest_check_cannot_hatch_without_egg(self):
        _egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        form = BreedingCheckForm({"pairing": self.pairing, "eggs": 0, "chicks": 2})
        assert not form.is_valid()

    def test_nest_check_cannot_lose_chick(self):
        chick = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        _event = Event.objects.create(
            animal=chick,
            date=today(),
            status=models.get_birth_event_type(),
            entered_by=self.user,
        )
        form = BreedingCheckForm({"pairing": self.pairing, "eggs": 0, "chicks": 0})
        assert not form.is_valid()

    def test_nest_check_formset(self):
        _egg = self.pairing.create_egg(today() - dt_days(5), entered_by=self.user)
        BreedingCheckFormSet = formset_factory(BreedingCheckForm, extra=0)
        formset = BreedingCheckFormSet(
            {
                "form-TOTAL_FORMS": 1,
                "form-INITIAL_FORMS": 1,
                "form-0-pairing": self.pairing,
                "form-0-location": self.nest,
                "form-0-eggs": 1,
                "form-0-chicks": 1,
            },
        )
        assert formset.is_valid()


class TestBreedingCheckNewPairingForm:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        self.user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=self.user,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=self.user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )
        self.nest = Location.objects.filter(nest=True).first()

    def test_nest_check_same_day(self):
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today(),
            purpose="testing",
            entered_by=self.user,
            location=self.nest,
        )
        form = BreedingCheckForm(
            {"pairing": pairing, "location": self.nest, "eggs": 0, "chicks": 0},
        )
        assert form.is_valid()
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter(["no changes"])

    @pytest.mark.skip(reason="no longer checked in validation")
    def test_nest_check_inactive_pair(self):
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="testing",
            entered_by=self.user,
            location=self.nest,
        )
        pairing.close(ended_on=today(), entered_by=self.user)
        form = BreedingCheckForm(
            {"pairing": pairing, "location": self.nest, "eggs": 0, "chicks": 0},
        )
        assert not form.is_valid()


class TestParentChoicesDate:
    """Parent choices have to be calculated when a form is created, not when the
    module is imported, or birds that arrive after a long-running server has
    started are not offered until the server is restarted (#97)"""

    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        arrival = today() - dt_days(5)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)
        species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=arrival,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=arrival,
            entered_by=user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )

    def check_choices(self, form_name):
        # the server was started before the birds arrived
        with forms_imported_on(today() - dt_days(10)) as module:
            form = getattr(module, form_name)()
            assert self.sire in form.fields["sire"].queryset
            assert self.dam in form.fields["dam"].queryset
            assert self.dam not in form.fields["sire"].queryset

    def test_new_pairing_form_choices_follow_the_date(self):
        self.check_choices("NewPairingForm")

    def test_new_animal_form_choices_follow_the_date(self):
        self.check_choices("NewAnimalForm")


class TestFormPinnedBugs:
    """Form behavior that looks wrong. Each test asserts what the code does now;
    the BUG comment says what it probably should do."""

    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        status = models.get_birth_event_type()
        self.user = models.get_sentinel_user()
        self.location = Location.objects.get(pk=2)
        self.species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=self.species,
            status=status,
            date=today() - dt_days(365),
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=self.species,
            status=status,
            date=today() - dt_days(365),
            entered_by=self.user,
            location=self.location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )

    def closed_pairing(self, began_on, ended_on):
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=began_on,
            purpose="testing",
            entered_by=self.user,
            location=self.location,
        )
        pairing.close(ended_on, entered_by=self.user)
        return pairing

    @pytest.mark.pinned_bug(
        "NewPairingForm treats ended_on as inclusive, unlike Pairing.active()"
    )
    def test_new_pairing_on_day_previous_pairing_ended(self):
        ended_on = today() - dt_days(1)
        pairing = self.closed_pairing(today() - dt_days(30), ended_on)
        assert not pairing.active(on_date=ended_on)
        form = NewPairingForm(
            {
                "sire": self.sire.pk,
                "dam": self.dam.pk,
                "entered_by": self.user.pk,
                "began_on": ended_on,
            }
        )
        # BUG: the old pairing is not active on ended_on, so a new pairing
        # starting that day should be allowed
        assert not form.is_valid()
        assert "overlaps" in str(form.non_field_errors())

    @pytest.mark.pinned_bug(
        "NewPairingForm misses an open-ended pairing starting before an old one"
    )
    def test_new_pairing_backdated_before_previous_pairing(self):
        self.closed_pairing(today() - dt_days(30), today() - dt_days(1))
        form = NewPairingForm(
            {
                "sire": self.sire.pk,
                "dam": self.dam.pk,
                "entered_by": self.user.pk,
                "began_on": today() - dt_days(60),
            }
        )
        # BUG: an open-ended pairing from 60 days ago overlaps the closed one
        assert form.is_valid()

    @pytest.mark.pinned_bug("NewAnimalForm.clean() raises KeyError on an invalid band")
    def test_new_animal_with_invalid_band_number(self):
        form = NewAnimalForm(
            {
                "acq_status": Status.objects.get(name="transferred in").pk,
                "acq_date": today(),
                "banding_date": today(),
                "sex": "M",
                "species": self.species.pk,
                "band_number": 0,
                "location": self.location.pk,
                "user": self.user.pk,
            }
        )
        # BUG: should be invalid with a field error (min_value=1), not raise
        with pytest.raises(KeyError, match="band_number"):
            form.is_valid()

    @pytest.mark.pinned_bug("NewBandForm.clean() raises KeyError on an invalid band")
    def test_new_band_with_invalid_band_number(self):
        form = NewBandForm(
            {
                "banding_date": today(),
                "band_number": 0,
                "sex": "M",
                "user": self.user.pk,
            }
        )
        # BUG: should be invalid with a field error (min_value=1), not raise
        with pytest.raises(KeyError, match="band_number"):
            form.is_valid()

    @pytest.mark.pinned_bug(
        "BreedingCheckForm.clean() raises KeyError on a negative count"
    )
    @pytest.mark.parametrize("field", ["eggs", "chicks"])
    def test_breeding_check_with_negative_count(self, field):
        pairing = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=today() - dt_days(10)
        )
        data = {"pairing": pairing.pk, "location": self.location.pk, "eggs": 0}
        data |= {"chicks": 0, field: -1}
        form = BreedingCheckForm(data)
        # BUG: should be invalid with a field error (min_value=0), not raise
        with pytest.raises(KeyError, match=field):
            form.is_valid()

    @pytest.mark.pinned_bug(
        "TagChangeForm's initial date is a bound method, not a date"
    )
    def test_tag_change_form_initial_date(self):
        initial = TagChangeForm()["date"].initial
        # BUG: the initial lambda returns timezone.now().date without calling it
        assert not isinstance(initial, datetime.date)
        assert callable(initial)
