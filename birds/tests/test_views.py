# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

import datetime
import uuid
import warnings
from collections import Counter
from operator import itemgetter

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import FieldError
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.timezone import make_aware
from pytest_django.asserts import assertContains, assertRedirects, assertTemplateUsed

from birds import models
from birds.models import (
    Animal,
    Color,
    Event,
    Location,
    Measure,
    Measurement,
    NestCheck,
    Pairing,
    Sample,
    SampleLocation,
    SampleType,
    Species,
    Status,
    Tag,
)

warnings.filterwarnings("error")


def today() -> datetime.date:
    return datetime.date.today()


def dt_days(days: int) -> datetime.timedelta:
    return datetime.timedelta(days=days)


class BaseColonyTest:
    """Base class for tests that need a pre-populated colony"""

    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit, client):
        self.client = client
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        species = Species.objects.get(pk=1)
        band_color = Color.objects.get(pk=1)
        measure = Measure.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=Location.objects.get(pk=1),
            sex=Animal.Sex.MALE,
            band_color=band_color,
            band_number=1,
        )
        self.sire.add_measurements([(measure, 15.0)], today(), user)
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=Location.objects.get(pk=1),
            sex=Animal.Sex.FEMALE,
            band_color=band_color,
            band_number=2,
        )
        self.n_children = 10
        self.n_eggs = 5
        self.nest = Location.objects.filter(nest=True)[0]
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=birthday + dt_days(80),
            purpose="old pairing",
            entered_by=user,
            location=self.nest,
        )
        pairing.close(
            ended_on=birthday + dt_days(120),
            entered_by=user,
            location=Location.objects.get(pk=1),
            comment="ended old pairing",
        )
        for i in range(self.n_children):
            _child = Animal.objects.create_from_parents(
                sire=self.sire,
                dam=self.dam,
                date=birthday + datetime.timedelta(days=90 + i),
                status=status,
                entered_by=user,
                location=self.nest,
                description="for unto us a child is born",
                sex=Animal.Sex.UNKNOWN_SEX,
                band_color=band_color,
                band_number=10 + i,
            )
        self.pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(20),
            purpose="new pairing",
            entered_by=user,
            location=self.nest,
        )
        status = models.get_unborn_creation_event_type()
        for i in range(self.n_eggs):
            _child = Animal.objects.create_from_parents(
                sire=self.sire,
                dam=self.dam,
                date=today() - datetime.timedelta(days=i),
                status=status,
                entered_by=user,
                location=self.nest,
                description=f"egg {i} laid",
                sex=Animal.Sex.UNKNOWN_SEX,
            )


class TestMiscellaneousView:
    @pytest.fixture(autouse=True)
    def setup(self, db, client):
        self.client = client

    def test_index(self):
        response = self.client.get(reverse("birds:index"))
        assert response.status_code == 200


class TestAnimalView(BaseColonyTest):
    def test_list_view_url_exists_at_desired_location(self):
        response = self.client.get("/birds/animals/")
        assert response.status_code == 200

    def test_list_view_contains_all_animals(self):
        response = self.client.get(reverse("birds:animals"))
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 2 + self.n_children + self.n_eggs

    def test_living_list_view(self):
        response = self.client.get(reverse("birds:animals") + "?living=True")
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 2 + self.n_children
        assert response.context["query"] == {"living": ["True"]}

    def test_list_view_filter_by_band_color(self):
        response = self.client.get(reverse("birds:animals") + "?color=blue")
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 2 + self.n_children
        response = self.client.get(reverse("birds:animals") + "?color=red")
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 0

    def test_list_view_filter_by_band_abbrv(self):
        response = self.client.get(reverse("birds:animals") + "?color=B")
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 2 + self.n_children
        response = self.client.get(reverse("birds:animals") + "?color=R")
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 0

    def test_bird_detail_404_invalid_bird_id(self):
        id = uuid.uuid4()
        response = self.client.get(reverse("birds:animal", args=[id]))
        assert response.status_code == 404

    def test_parent_detail_view_url_exists_at_desired_location(self):
        url = f"/birds/animals/{self.sire.uuid}/"
        response = self.client.get(url)
        assert response.status_code == 200

    def test_parent_detail_view_contains_all_related_objects(self):
        response = self.client.get(reverse("birds:animal", args=[self.sire.uuid]))
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == self.n_children
        # one hatch, old pairing started and ended, new pairing started, measurement
        assert len(response.context["event_list"]) == 5
        assert len(response.context["pairing_list"]) == 2
        assert len(response.context["animal_measurements"]) == 1

    def test_child_detail_view_contains_all_related_objects(self):
        child = self.sire.children.first()
        response = self.client.get(reverse("birds:animal", args=[child.uuid]))
        assert response.status_code == 200
        assert len(response.context["animal_list"]) == 0
        # one event for hatch, no pairings, no measurements
        assert len(response.context["event_list"]) == 1
        assert len(response.context["pairing_list"]) == 0
        assert len(response.context["animal_measurements"]) == 0

    def test_child_detail_view_links_birth_pairing(self):
        # the children that hatched were born during the old (closed) pairing
        child = self.sire.children.hatched().first()
        old_pairing = Pairing.objects.get(sire=self.sire, ended_on__isnull=False)
        response = self.client.get(reverse("birds:animal", args=[child.uuid]))
        assertContains(
            response,
            f'<a href="{reverse("birds:pairing", args=[old_pairing.pk])}">'
            f"{date_format(old_pairing.began_on)} - {date_format(old_pairing.ended_on)}</a>",
            html=True,
        )

    @pytest.mark.parametrize("band_number", [None, 0])
    def test_detail_view_offers_banding_only_if_unbanded(self, band_number):
        child = self.sire.children.hatched().first()
        child.band_number = band_number
        child.save()
        response = self.client.get(reverse("birds:animal", args=[child.uuid]))
        band_link = reverse("birds:new_band", args=[child.uuid])
        assert (band_link in response.content.decode()) == (band_number is None)


class TestEventView(BaseColonyTest):
    def test_event_view_url_exists_at_desired_location(self):
        response = self.client.get("/birds/events/")
        assert response.status_code == 200

    def test_event_view_contains_all_events(self):
        response = self.client.get(reverse("birds:events"))
        assert response.status_code == 200
        # one event per animal + 3 events per parent for pairing start/end + 1
        # event for sire measurement
        #
        assert (
            len(response.context["event_list"])
            == 2 + self.n_children + self.n_eggs + 6 + 1
        )

    def test_bird_events_404_invalid_bird_id(self):
        id = uuid.uuid4()
        response = self.client.get(reverse("birds:events", args=[id]))
        assert response.status_code == 404

    def test_parent_event_list_at_correct_url(self):
        url = f"/birds/animals/{self.sire.uuid}/events/"
        response = self.client.get(url)
        assert response.status_code == 200

    def test_animal_event_view_contains_all_related_objects(self):
        response = self.client.get(reverse("birds:events", args=[self.sire.uuid]))
        assert response.status_code == 200
        assert len(response.context["event_list"]) == 5
        response = self.client.get(reverse("birds:events", args=[self.dam.uuid]))
        assert response.status_code == 200
        assert len(response.context["event_list"]) == 4

    def test_location_event_view(self):
        response = self.client.get(reverse("birds:events", args=[self.nest.id]))
        assert response.status_code == 200
        assert len(response.context["event_list"]) == 19


class TestMeasurementView(BaseColonyTest):
    def test_measurement_view_url_exists_at_desired_location(self):
        response = self.client.get("/birds/measurements/")
        assert response.status_code == 200

    def test_measurement_view_contains_all_events(self):
        response = self.client.get(reverse("birds:measurements"))
        assert response.status_code == 200
        # one event for sire, none for dam
        assert len(response.context["measurement_list"]) == 1

    def test_bird_measurements_404_invalid_bird_id(self):
        id = uuid.uuid4()
        response = self.client.get(reverse("birds:measurements", args=[id]))
        assert response.status_code == 404

    def test_parent_measurement_list_at_correct_url(self):
        url = f"/birds/animals/{self.sire.uuid}/measurements/"
        response = self.client.get(url)
        assert response.status_code == 200

    def test_animal_measurement_view_contains_all_related_objects(self):
        response = self.client.get(reverse("birds:measurements", args=[self.sire.uuid]))
        assert response.status_code == 200
        assert len(response.context["measurement_list"]) == 1


class TestPairingView(BaseColonyTest):
    def test_pairing_list_url_exists_at_desired_location(self):
        response = self.client.get("/birds/pairings/")
        assert response.status_code == 200

    def test_pairing_list_contains_all_pairings(self):
        response = self.client.get(reverse("birds:pairings"))
        assert response.status_code == 200
        assert len(response.context["pairing_list"]) == 2

    def test_active_pairing_list_url_exists_at_desired_location(self):
        response = self.client.get("/birds/pairings/active/")
        assert response.status_code == 200

    def test_active_pairing_list_contains_only_active_pairings(self):
        response = self.client.get(reverse("birds:pairings_active"))
        assert response.status_code == 200
        assert len(response.context["pairing_list"]) == 1

    def test_pairing_detail_404_invalid_id(self):
        n_pairings = Pairing.objects.count()
        response = self.client.get(reverse("birds:pairing", args=[n_pairings + 1]))
        assert response.status_code == 404

    def test_pairing_detail_view_url_exists_at_desired_location(self):
        pairing_id = self.pairing.id
        url = f"/birds/pairings/{pairing_id}/"
        response = self.client.get(url)
        assert response.status_code == 200


class TestLocationView(BaseColonyTest):
    def test_location_list_url_exists_at_desired_location(self):
        response = self.client.get("/birds/locations/")
        assert response.status_code == 200

    def test_location_list_contains_all_locations(self):
        response = self.client.get(reverse("birds:locations"))
        assert response.status_code == 200
        room_groups = response.context["room_groups"]
        assert len(room_groups) == 1
        assert len(room_groups[0]["locations"]) == 2

    def test_location_detail_404_invalid_id(self):
        response = self.client.get(reverse("birds:location", args=[99]))
        assert response.status_code == 404

    def test_location_detail_view_contains_all_living_birds(self):
        response = self.client.get(reverse("birds:location", args=[self.nest.id]))
        assert len(response.context["animal_list"]) == 2 + self.n_children


class TestTagView(BaseColonyTest):
    @pytest.fixture(autouse=True)
    def setup(self, setup_data):
        self.test_tag = Tag.objects.create(
            name="testtag", description="a test tag, for testing"
        )

    def test_tag_list_url_exists_at_desired_location(self):
        response = self.client.get("/birds/tags/")
        assert response.status_code == 200

    def test_tag_list_contains_all_tags(self):
        response = self.client.get(reverse("birds:tags"))
        assert response.status_code == 200
        assert Counter(response.context["tag_list"]) == Counter([self.test_tag])

    def test_tag_detail_404_invalid_id(self):
        response = self.client.get(reverse("birds:tag", args=[100223]))
        assert response.status_code == 404

    def test_tag_detail_view_contains_all_tagged_birds(self):
        species = Species.objects.get(pk=1)
        animal = Animal.objects.create(species=species)
        animal.tags.set([self.test_tag])
        animal.save()
        response = self.client.get(reverse("birds:tag", args=[self.test_tag.id]))
        assert Counter(response.context["animal_list"]) == Counter([animal])


class TestTagToggleView(BaseColonyTest):
    @pytest.fixture(autouse=True)
    def setup(self, setup_data):
        species = Species.objects.get(pk=1)
        self.tag1 = Tag.objects.create(
            name="testtag", description="a test tag, for testing"
        )
        self.tag2 = Tag.objects.create(
            name="testtag2", description="another test tag, for testing"
        )
        self.animal = Animal.objects.create(species=species)
        self.animal.tags.add(self.tag1)
        self.animal.save()
        self.user = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )

    def test_toggle_requires_login(self):
        response = self.client.post(
            reverse("birds:toggle_tag", args=[self.animal.uuid, self.tag1.id]), {}
        )
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_tag_toggle_404_invalid_animal(self):
        id = uuid.uuid4()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:toggle_tag", args=[id, self.tag1.id]), {}
        )
        assert response.status_code == 404

    def test_tag_toggle_404_invalid_tag(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:toggle_tag", args=[self.animal.uuid, 2000]), {}
        )
        assert response.status_code == 404

    def test_tag_toggle_off(self):
        assert self.tag1 in self.animal.tags.all()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:toggle_tag", args=[self.animal.uuid, self.tag1.id]), {}
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/partials/tag_list.html")
        assert self.tag1 not in self.animal.tags.all()

    def test_tag_toggle_on(self):
        assert self.tag2 not in self.animal.tags.all()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:toggle_tag", args=[self.animal.uuid, self.tag2.id]), {}
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/partials/tag_list.html")
        assert self.tag2 in self.animal.tags.all()

    def test_tag_create_requires_login(self):
        response = self.client.post(
            reverse("birds:create_tag", args=[self.animal.uuid]), {}
        )
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_tag_create_404_invalid_animal(self):
        id = uuid.uuid4()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(reverse("birds:create_tag", args=[id]), {})
        assert response.status_code == 404

    def test_tag_create(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:create_tag", args=[self.animal.uuid]),
            {"name": "testtag3", "description": "a new tag"},
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/partials/tag_list.html")
        assert response.context["animal"] == self.animal
        assert len(response.context["all_tags"]) == 3
        assert self.animal.tags.filter(name="testtag3").exists()


class TestBreedingReport(BaseColonyTest):
    def test_breeding_report_url_exists_at_desired_location(self):
        response = self.client.get("/birds/summary/breeding/")
        assert response.status_code == 200

    def test_breeding_report_default_dates(self):
        response = self.client.get(reverse("birds:breeding-summary"))
        assert response.status_code == 200
        dates = response.context["dates"]
        assert len(dates) == 5
        assert dates[0] == today() - dt_days(4)
        assert dates[-1] == today()

    def test_nest_check_list(self):
        nest_check = NestCheck.objects.create(
            entered_by=models.get_sentinel_user(),
            datetime=make_aware(datetime.datetime.now()),
            comments="much nesting",
        )
        response = self.client.get(reverse("birds:breeding-summary"))
        assert response.status_code == 200
        assert Counter(response.context["checks"]) == Counter([nest_check])

    def test_nest_report_bird_counts(self):
        response = self.client.get(reverse("birds:breeding-summary"))
        pairing = response.context["pairs"][0]
        assert pairing["pair"] == self.pairing
        for i, day in enumerate(pairing["counts"]):
            assert day == {"egg": i + 1}

    def test_closed_pairing_shows_where_it_was(self):
        user = models.get_sentinel_user()
        aviary = Location.objects.get(pk=1)
        other_nest = Location.objects.create(name="Nest 2", nest=True)
        # close the pairing within the report window, moving the birds to the
        # aviary, then move the dam to another nest (e.g. for a new pairing)
        self.pairing.close(today() - dt_days(2), entered_by=user, location=aviary)
        Event.objects.create(
            animal=self.dam,
            status=Status.objects.get(name=models.MOVED_EVENT_NAME),
            date=today(),
            entered_by=user,
            location=other_nest,
        )
        response = self.client.get(reverse("birds:breeding-summary"))
        pairs = {p["pair"]: p for p in response.context["pairs"]}
        assert pairs[self.pairing]["location"] == self.nest


class TestEventSummary:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit, client):
        self.client = client
        # can't use BaseColonyTest because we need to make sure the events land
        # in specific months
        date = today()
        start_of_this_month = datetime.date(date.year, date.month, 1)
        end_of_last_month = start_of_this_month - dt_days(1)
        start_of_last_month = datetime.date(
            end_of_last_month.year, end_of_last_month.month, 1
        )
        laid_status = models.get_unborn_creation_event_type()
        hatch_status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        self.species = Species.objects.get(pk=1)
        birthday = date - dt_days(365)
        self.sire = Animal.objects.create_with_event(
            species=self.species,
            status=hatch_status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=self.species,
            status=hatch_status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )
        # move the parents in at the start of last month
        Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=start_of_last_month,
            purpose="pairing",
            entered_by=user,
            location=location,
        )
        # add some eggs last month
        for i in range(4):
            _child = Animal.objects.create_from_parents(
                sire=self.sire,
                dam=self.dam,
                date=end_of_last_month - datetime.timedelta(days=i),
                status=laid_status,
                entered_by=user,
                location=location,
                description="behold the egg",
                sex=Animal.Sex.UNKNOWN_SEX,
                band_number=10 + i,
            )
        # make the eggs hatch this month
        for child in self.sire.children.all():
            Event.objects.create(
                animal=child,
                status=hatch_status,
                date=start_of_this_month,
                entered_by=user,
            )

    def test_event_summary_url_exists_at_desired_location(self):
        date = today()
        response = self.client.get(f"/birds/summary/events/{date.year}/{date.month}/")
        assert response.status_code == 200

    def test_event_summary_404_at_nonsense_dates(self):
        date = today()
        response = self.client.get(f"/birds/summary/events/{date.year}/13/")
        assert response.status_code == 404
        response = self.client.get(f"/birds/summary/events/{date.year}/0/")
        assert response.status_code == 404

    def test_event_summary_previous_month(self):
        date = today()
        start_of_this_month = datetime.date(date.year, date.month, 1)
        end_of_last_month = start_of_this_month - dt_days(1)
        response = self.client.get(
            reverse(
                "birds:event_summary",
                args=[end_of_last_month.year, end_of_last_month.month],
            )
        )
        assert response.status_code == 200
        by_status = itemgetter("status__name")
        assert sorted(response.context["event_totals"], key=by_status) == sorted(
            [
                {"status__name": "moved", "count": 2},
                {"status__name": "laid", "count": 4},
            ],
            key=by_status,
        )
        assert len(response.context["bird_counts"]) == 1
        zf_counts = response.context["bird_counts"][0]
        assert zf_counts[0] == self.species.common_name
        assert zf_counts[1] == [("adult", {"M": 1, "F": 1})]

    def test_event_summary_current_month(self):
        date = today()
        response = self.client.get(
            reverse(
                "birds:event_summary",
                args=[date.year, date.month],
            )
        )
        assert response.status_code == 200
        assert list(response.context["event_totals"]) == [
            {"status__name": "hatched", "count": 4},
        ]
        assert len(response.context["bird_counts"]) == 1
        zf_counts = response.context["bird_counts"][0]
        assert zf_counts[0] == self.species.common_name
        # the chicks age group will depend on how many days it's been since the
        # start of the month
        chick_age_group = self.species.age_set.filter(min_days__lt=date.day).first()
        assert chick_age_group is not None
        expected_chick_age_group = chick_age_group.name
        assert zf_counts[1] == [
            ("adult", {"M": 1, "F": 1}),
            (expected_chick_age_group, {"U": 4}),
        ]


class TestSampleView:
    # fixture gives us a couple sample types and a sample location
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit, client):
        self.client = client
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        band_color = Color.objects.get(pk=1)
        self.bird = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
            band_color=band_color,
            band_number=1,
        )
        self.sample = Sample.objects.create(
            type=SampleType.objects.get(pk=1),
            animal=self.bird,
            location=SampleLocation.objects.get(pk=1),
            attributes={"for testing": True},
            date=today(),
            collected_by=user,
        )

    @pytest.fixture(autouse=True)
    def setup(self, setup_data):
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()

    def test_sample_type_list_view(self):
        response = self.client.get(reverse("birds:sampletypes"))
        assert response.status_code == 200

    def test_sample_list_view(self):
        response = self.client.get(reverse("birds:samples"))
        assert response.status_code == 200
        all_samples = response.context["sample_list"]
        response = self.client.get(reverse("birds:samples", args=[self.bird.uuid]))
        assert response.status_code == 200
        assert Counter(all_samples) == Counter(response.context["sample_list"])

    def test_sample_list_404_invalid_bird_id(self):
        id = uuid.uuid4()
        response = self.client.get(reverse("birds:samples", args=[id]))
        assert response.status_code == 404

    def test_detail_404_invalid_sample_id(self):
        id = uuid.uuid4()
        response = self.client.get(reverse("birds:sample", args=[id]))
        assert response.status_code == 404

    def test_new_sample_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("birds:new_sample", args=[self.bird.uuid]))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_new_sample_initial_values(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:new_sample", args=[self.bird.uuid]))
        assert response.status_code == 200
        assert response.context["form"].initial["collected_by"] == self.test_user1

    def test_new_sample(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:new_sample", args=[self.bird.uuid]),
            {
                "date": today() - dt_days(1),
                "location": self.sample.location.id,
                "type": self.sample.type.id,
                "collected_by": self.test_user1.id,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.bird.uuid]))
        assert self.bird.sample_set.count() == 2
        assert self.sample.type.sample_set.count() == 2


class TestNewAnimalFormView:
    @pytest.fixture(autouse=True)
    def setup(self, starter_kit, client):
        self.client = client
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("birds:new_animal"))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:new_animal"))
        assert response.status_code == 200
        # only status types that add an animal should be given as options
        options = response.context["form"].fields["acq_status"].queryset
        assert Counter(options) == Counter(Status.objects.filter(adds__isnull=False))
        assert Status.objects.get(name=models.NOTE_EVENT_NAME) not in options

    def test_transfer_creates_bird_and_events(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        status = Status.objects.get(name="transferred in")
        species = Species.objects.get(pk=1)
        location = Location.objects.get(pk=1)
        response = self.client.post(
            reverse("birds:new_animal"),
            {
                "acq_status": status.pk,
                "acq_date": today() - dt_days(10),
                "sex": "M",
                "species": species.pk,
                "banding_date": today(),
                "band_number": 10,
                "location": location.pk,
                "user": self.test_user1.pk,
            },
        )
        assert response.status_code == 302
        animal = Animal.objects.get(band_number=10)
        assert animal.life_history.is_alive()
        # one event for transfer and one for banding
        assert animal.event_set.count() == 2
        assertRedirects(response, reverse("birds:animal", args=[animal.uuid]))

    def test_hatch_creates_bird_and_events(self):
        status = models.get_birth_event_type()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=today() - dt_days(100),
            entered_by=self.test_user1,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=today() - dt_days(100),
            entered_by=self.test_user1,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:new_animal"),
            {
                "acq_status": status.pk,
                "acq_date": today() - dt_days(10),
                "sex": "U",
                "sire": sire.pk,
                "dam": dam.pk,
                "banding_date": today(),
                "band_number": 10,
                "location": location.pk,
                "user": self.test_user1.pk,
            },
        )
        assert response.status_code == 302
        animal = Animal.objects.get(band_number=10)
        assert animal.life_history.is_alive()
        # one event for transfer and one for banding
        assert animal.event_set.count() == 2
        assertRedirects(response, reverse("birds:animal", args=[animal.uuid]))


class TestNewBandFormView:
    @pytest.fixture(autouse=True)
    def setup(self, starter_kit, client):
        self.client = client
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()
        # Create an unbanded animal
        species = Species.objects.get(pk=1)
        self.animal = Animal.objects.create(species=species)

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("birds:new_band", args=[self.animal.uuid]))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:new_band", args=[self.animal.uuid]))
        assert response.status_code == 200

    def test_update_band(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:new_band", args=[self.animal.uuid]),
            {
                "banding_date": today(),
                "sex": "M",
                "band_number": 10,
                "user": self.test_user1.pk,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        animal = Animal.objects.get(band_number=10)
        assert animal.sex == "M"
        assert animal.event_set.count() == 1


class TestUpdateSexFormView:
    @pytest.fixture(autouse=True)
    def setup(self, starter_kit, client):
        self.client = client
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()
        # Create an unsexed animal
        species = Species.objects.get(pk=1)
        self.animal = Animal.objects.create(species=species)

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("birds:set_sex", args=[self.animal.uuid]))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:set_sex", args=[self.animal.uuid]))
        assert response.status_code == 200

    def test_404_invalid_bird_id(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        id = uuid.uuid4()
        response = self.client.get(reverse("birds:set_sex", args=[id]))
        assert response.status_code == 404

    def test_set_sex(self):
        assert self.animal.sex == "U"
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:set_sex", args=[self.animal.uuid]),
            {
                "date": today(),
                "sex": "M",
                "entered_by": self.test_user1.pk,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        animal = Animal.objects.first()
        assert animal is not None
        assert animal.sex == "M"
        assert animal.event_set.count() == 1


class TestEventFormView:
    @pytest.fixture(autouse=True)
    def setup(self, starter_kit, client):
        self.client = client
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()
        self.animal = Animal.objects.create_with_event(
            species=Species.objects.get(pk=1),
            status=models.get_birth_event_type(),
            date=today() - dt_days(365),
            entered_by=models.get_sentinel_user(),
            location=Location.objects.get(pk=1),
            sex=Animal.Sex.MALE,
            band_color=Color.objects.get(pk=1),
            band_number=1,
        )

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(
            reverse("birds:event_entry", args=[self.animal.uuid])
        )
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_cannot_edit_event_without_login(self):
        event = self.animal.event_set.first()
        url = reverse("birds:event_entry", args=[event.id])
        response = self.client.get(url)
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")
        response = self.client.post(
            url,
            {
                "date": event.date,
                "status": event.status.pk,
                "location": event.location.pk,
                "entered_by": self.test_user1.pk,
                "description": "edited anonymously",
            },
        )
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")
        event.refresh_from_db()
        assert event.description != "edited anonymously"

    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(
            reverse("birds:event_entry", args=[self.animal.uuid])
        )
        assert response.status_code == 200

    def test_add_event(self):
        animal = Animal.objects.get(pk=self.animal.pk)
        assert animal.event_set.count() == 1
        assert animal.history.is_alive()
        status = Status.objects.get(name=models.DEATH_EVENT_NAME)
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[self.animal.uuid]),
            {
                "date": today(),
                "status": status.pk,
                "location": 1,
                "entered_by": self.test_user1.pk,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        assert self.animal.event_set.count() == 2
        animal = Animal.objects.get(pk=self.animal.pk)
        assert not animal.history.is_alive()

    def test_add_event_with_measurements(self):
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 0
        status = Status.objects.get(name=models.NOTE_EVENT_NAME)
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[self.animal.uuid]),
            {
                "date": today(),
                "status": status.pk,
                "location": 1,
                "entered_by": self.test_user1.pk,
                "measurements-TOTAL_FORMS": 1,
                "measurements-INITIAL_FORMS": 1,
                "measurements-0-type": 1,
                "measurements-0-value": 20.0,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        assert self.animal.event_set.count() == 2
        assert (
            self.animal.measurements().count() == 1
        ), "wrong number of latest measurements for the animal"
        event = self.animal.event_set.latest()
        assert (
            event.measurements.count() == 1
        ), "wrong number of measurements associated with the event"
        assert (
            event.measurements.first().value == 20.0
        ), "not the expected measurement value"

    def test_edit_event(self):
        event = self.animal.event_set.first()
        new_date = today()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[event.id]),
            {
                "date": new_date,
                "status": event.status.pk,
                "location": event.location.pk,
                "entered_by": self.test_user1.pk,
                "description": "updated",
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        event = self.animal.event_set.first()
        assert event.date == new_date
        assert event.description == "updated"

    def test_add_measurement_to_event(self):
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 0
        event = self.animal.event_set.first()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[event.id]),
            {
                "date": event.date,
                "status": event.status.pk,
                "location": event.location.pk,
                "entered_by": self.test_user1.pk,
                "measurements-TOTAL_FORMS": 1,
                "measurements-INITIAL_FORMS": 1,
                "measurements-0-type": 1,
                "measurements-0-value": 20.0,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 1
        assert self.animal.event_set.first().measurements.first().value == 20.0

    def test_remove_measurement_from_event(self):
        event = self.animal.event_set.first()
        measure = Measure.objects.get(pk=1)
        _ = Measurement.objects.create(event=event, type=measure, value=15.0)
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 1
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[event.id]),
            {
                "date": event.date,
                "status": event.status.pk,
                "location": event.location.pk,
                "entered_by": self.test_user1.pk,
                "measurements-TOTAL_FORMS": 1,
                "measurements-INITIAL_FORMS": 1,
                "measurements-0-type": 1,
                "measurements-0-value": "",
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:animal", args=[self.animal.uuid]))
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 0

    def test_rejects_invalid_event_form(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[self.animal.uuid]),
            {
                "date": "",
                "status": models.get_birth_event_type().pk,
                "measurements-TOTAL_FORMS": 1,
                "measurements-INITIAL_FORMS": 1,
                "measurements-0-type": 1,
                "measurements-0-value": 20.0,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/event_entry.html")
        assert "date" in response.context["form"].errors
        # the measurements are shown as entered
        assert response.context["measurements"].forms[0]["value"].value() == "20.0"
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 0

    def test_rejects_invalid_event_form_without_measurements(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[self.animal.uuid]),
            {"date": "", "status": models.get_birth_event_type().pk},
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/event_entry.html")
        assert "date" in response.context["form"].errors
        assert self.animal.event_set.count() == 1

    def test_rejects_invalid_measurement(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[self.animal.uuid]),
            {
                "date": today(),
                "status": Status.objects.get(name=models.NOTE_EVENT_NAME).pk,
                "entered_by": self.test_user1.pk,
                "measurements-TOTAL_FORMS": 1,
                "measurements-INITIAL_FORMS": 1,
                "measurements-0-type": 1,
                "measurements-0-value": "not a number",
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/event_entry.html")
        assert "value" in response.context["measurements"].forms[0].errors
        assert self.animal.event_set.count() == 1
        assert self.animal.measurements().count() == 0

    def test_cannot_edit_event_with_invalid_measurement(self):
        event = self.animal.event_set.first()
        measure = Measure.objects.get(pk=1)
        _ = Measurement.objects.create(event=event, type=measure, value=15.0)
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:event_entry", args=[event.id]),
            {
                "date": event.date,
                "status": event.status.pk,
                "location": event.location.pk,
                "entered_by": self.test_user1.pk,
                "description": "edited with a bad measurement",
                "measurements-TOTAL_FORMS": 1,
                "measurements-INITIAL_FORMS": 1,
                "measurements-0-type": 1,
                "measurements-0-value": "not a number",
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/event_entry.html")
        assert "value" in response.context["measurements"].forms[0].errors
        event.refresh_from_db()
        assert event.description != "edited with a bad measurement"
        assert event.measurements.get().value == 15.0


class BasePairingTest:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit, client):
        self.client = client
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        band_color = Color.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
            band_color=band_color,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_color=band_color,
            band_number=2,
        )
        self.pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=birthday + dt_days(80),
            purpose="old pairing",
            entered_by=user,
            location=location,
        )
        self.pairing.close(
            ended_on=birthday + dt_days(120),
            entered_by=user,
            location=location,
            comment="ended old pairing",
        )

    @pytest.fixture(autouse=True)
    def setup(self, setup_data):
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()


class TestPairingFormView(BasePairingTest):
    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("birds:new_pairing"))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")
        response = self.client.get(reverse("birds:end_pairing", args=[self.pairing.pk]))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:new_pairing"))
        assert response.status_code == 200
        assert "sire" not in response.context["form"].initial
        assert "dam" not in response.context["form"].initial

    def test_initial_values_from_previous_pairing(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:new_pairing", args=[self.pairing.pk]))
        assert response.status_code == 200
        assert response.context["form"].initial["sire"] == self.sire
        assert response.context["form"].initial["dam"] == self.dam

    def test_initial_values_ending_pairing(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        new_pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="new pairing",
            entered_by=self.test_user1,
            location=Location.objects.get(pk=1),
        )
        response = self.client.get(reverse("birds:end_pairing", args=[new_pairing.pk]))
        assert response.status_code == 200

    def test_create_pairing(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        location = Location.objects.filter(nest=True)[0]
        response = self.client.post(
            reverse("birds:new_pairing"),
            {
                "sire": self.sire.pk,
                "dam": self.dam.pk,
                "began_on": today(),
                "purpose": "evil",
                "entered_by": self.test_user1.pk,
                "location": location.pk,
            },
        )
        assert response.status_code == 302
        pairing = Pairing.objects.active().first()
        assertRedirects(response, reverse("birds:pairing", args=[pairing.pk]))
        # new event for pairing creation + 2 for previous + 1 for birth
        assert self.sire.event_set.count() == 4
        assert self.dam.event_set.count() == 4

    def test_cannot_create_pairing_in_future(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        location = Location.objects.filter(nest=True)[0]
        response = self.client.post(
            reverse("birds:new_pairing"),
            {
                "sire": self.sire.pk,
                "dam": self.dam.pk,
                "began_on": today() + dt_days(1),
                "purpose": "evil",
                "entered_by": self.test_user1.pk,
                "location": location.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_entry.html")
        assert "began_on" in response.context["form"].errors
        assert not Pairing.objects.active().exists()

    def test_cannot_create_pairing_overlapping_later_one(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        location = Location.objects.filter(nest=True)[0]
        response = self.client.post(
            reverse("birds:new_pairing"),
            {
                "sire": self.sire.pk,
                "dam": self.dam.pk,
                "began_on": self.pairing.began_on - dt_days(10),
                "entered_by": self.test_user1.pk,
                "location": location.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_entry.html")
        assert "overlaps with an existing pairing" in str(
            response.context["form"].non_field_errors()
        )
        assert not Pairing.objects.active().exists()

    def test_close_pairing(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        new_pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="new pairing",
            entered_by=self.test_user1,
            location=Location.objects.get(pk=1),
        )
        egg = new_pairing.create_egg(
            date=today() - dt_days(1), entered_by=self.test_user1
        )
        response = self.client.post(
            reverse("birds:end_pairing", args=[new_pairing.pk]),
            {
                "ended_on": today(),
                "location": 1,
                "entered_by": self.test_user1.pk,
                "comment": "testing",
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:pairing", args=[new_pairing.pk]))
        eggs = new_pairing.eggs().existing()
        assert egg in eggs

    def test_close_pairing_and_remove_unhatched(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        new_pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="new pairing",
            entered_by=self.test_user1,
            location=Location.objects.get(pk=1),
        )
        _egg = new_pairing.create_egg(
            date=today() - dt_days(1), entered_by=self.test_user1
        )
        response = self.client.post(
            reverse("birds:end_pairing", args=[new_pairing.pk]),
            {
                "ended_on": today(),
                "location": 1,
                "remove_unhatched": "on",
                "entered_by": self.test_user1.pk,
                "comment": "testing",
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:pairing", args=[new_pairing.pk]))
        eggs = new_pairing.eggs().existing()
        assert eggs.count() == 0

    def test_cannot_close_pairing_before_it_began(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        new_pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="new pairing",
            entered_by=self.test_user1,
            location=Location.objects.get(pk=1),
        )
        response = self.client.post(
            reverse("birds:end_pairing", args=[new_pairing.pk]),
            {
                "ended_on": new_pairing.began_on - dt_days(1),
                "location": 1,
                "entered_by": self.test_user1.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_close.html")
        errors = response.context["form"].non_field_errors()
        assert "Ending date must be after beginning" in str(errors)
        new_pairing.refresh_from_db()
        assert new_pairing.ended_on is None

    def test_cannot_close_pairing_in_future(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        new_pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="new pairing",
            entered_by=self.test_user1,
            location=Location.objects.get(pk=1),
        )
        response = self.client.post(
            reverse("birds:end_pairing", args=[new_pairing.pk]),
            {
                "ended_on": today() + dt_days(1),
                "location": 1,
                "entered_by": self.test_user1.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_close.html")
        assert "ended_on" in response.context["form"].errors
        new_pairing.refresh_from_db()
        assert new_pairing.ended_on is None

    def test_cannot_close_pairing_that_is_already_closed(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        ended_on = self.pairing.ended_on
        response = self.client.post(
            reverse("birds:end_pairing", args=[self.pairing.pk]),
            {
                "ended_on": today(),
                "location": 1,
                "entered_by": self.test_user1.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_close.html")
        assert "already closed" in str(response.context["form"].non_field_errors())
        self.pairing.refresh_from_db()
        assert self.pairing.ended_on == ended_on


class TestNewPairingEggForm(BasePairingTest):
    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(
            reverse("birds:new_pairing_egg", args=[self.pairing.id])
        )
        assert response.status_code == 200

    def test_cannot_add_egg_to_nonexistent_pairing(self):
        n_pairings = Pairing.objects.count()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(
            reverse("birds:new_pairing_egg", args=[n_pairings + 1])
        )
        assert response.status_code == 404

    def test_add_egg_to_pairing(self):
        pairing_id = self.pairing.id
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:new_pairing_egg", args=[pairing_id]),
            {"date": self.pairing.ended_on - dt_days(1), "user": self.test_user1.pk},
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:pairing", args=[pairing_id]))
        eggs = self.pairing.eggs().existing()
        assert eggs.count() == 1

    def test_cannot_add_egg_to_pairing_before_start(self):
        pairing_id = self.pairing.id
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(
            reverse("birds:new_pairing_egg", args=[pairing_id]),
            {"date": self.pairing.began_on - dt_days(1), "user": self.test_user1.pk},
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_egg_entry.html")
        eggs = self.pairing.eggs().existing()
        assert eggs.count() == 0


class TestNewPairingEventForm(BasePairingTest):
    def test_initial_values_and_options(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(
            reverse("birds:new_pairing_event", args=[self.pairing.id])
        )
        assert response.status_code == 200

    def test_cannot_add_event_to_nonexistent_pairing(self):
        n_pairings = Pairing.objects.count()
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(
            reverse("birds:new_pairing_event", args=[n_pairings + 1])
        )
        assert response.status_code == 404

    def test_cannot_add_event_before_or_after_pairing(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        n_events = self.pairing.events().count()
        move_status = Status.objects.get(name=models.MOVED_EVENT_NAME)
        response = self.client.post(
            reverse("birds:new_pairing_event", args=[self.pairing.id]),
            {
                "date": self.pairing.began_on - dt_days(1),
                "entered_by": self.test_user1.pk,
                "location": 1,
                "status": move_status.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_event_entry.html")
        assert self.pairing.events().count() == n_events
        response = self.client.post(
            reverse("birds:new_pairing_event", args=[self.pairing.id]),
            {
                "date": self.pairing.ended_on + dt_days(1),
                "entered_by": self.test_user1.pk,
                "location": 1,
                "status": move_status.pk,
            },
        )
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/pairing_event_entry.html")
        assert self.pairing.events().count() == n_events

    def test_add_event_to_pairing_with_chicks(self):
        # add a kid
        child = self.pairing.create_egg(
            date=self.pairing.began_on, entered_by=self.test_user1
        )
        # hatch the egg
        hatch_status = models.get_birth_event_type()
        hatch_date = self.pairing.began_on + dt_days(14)
        move_status = Status.objects.get(name=models.MOVED_EVENT_NAME)
        _ = Event.objects.create(
            animal=child,
            date=hatch_date,
            entered_by=self.test_user1,
            status=hatch_status,
        )
        # 2 birthdays, pairing open and close, egg laid and hatched
        assert self.pairing.events().count() == 6
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        # first add an event before the egg hatches - should only affect the parents
        event_date = hatch_date - dt_days(1)
        response = self.client.post(
            reverse("birds:new_pairing_event", args=[self.pairing.id]),
            {
                "date": event_date,
                "entered_by": self.test_user1.pk,
                "location": 1,
                "status": move_status.pk,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:pairing", args=[self.pairing.id]))
        # adds two events, one for each parent
        assert self.pairing.events().count() == 8
        assert (
            self.pairing.events().filter(date=event_date, status=move_status.pk).count()
        ) == 2
        # next add an event after the egg hatches but before pairing ends - should affect all 3 birds
        event_date = self.pairing.ended_on - dt_days(1)
        response = self.client.post(
            reverse("birds:new_pairing_event", args=[self.pairing.id]),
            {
                "date": event_date,
                "entered_by": self.test_user1.pk,
                "location": 1,
                "status": move_status.pk,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:pairing", args=[self.pairing.id]))
        # adds two events, one for each parent and one for the chick
        assert self.pairing.events().count() == 11
        assert (
            self.pairing.events().filter(date=event_date, status=move_status.pk).count()
        ) == 3

    def test_add_event_to_pairing(self):
        # add a kid
        child = self.pairing.create_egg(
            date=self.pairing.began_on, entered_by=self.test_user1
        )
        # hatch the egg
        hatch_status = models.get_birth_event_type()
        move_status = Status.objects.get(name=models.MOVED_EVENT_NAME)
        _ = Event.objects.create(
            animal=child,
            date=self.pairing.began_on + dt_days(14),
            entered_by=self.test_user1,
            status=hatch_status,
        )
        # 2 birthdays, pairing open and close, egg laid and hatched
        assert self.pairing.events().count() == 6
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        event_date = self.pairing.ended_on - dt_days(1)
        response = self.client.post(
            reverse("birds:new_pairing_event", args=[self.pairing.id]),
            {
                "date": event_date,
                "entered_by": self.test_user1.pk,
                "location": 1,
                "status": move_status.pk,
            },
        )
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:pairing", args=[self.pairing.id]))
        # add three events, one for each bird
        assert self.pairing.events().count() == 9
        assert (
            self.pairing.events().filter(date=event_date, status=move_status.pk).count()
        ) == 3


class TestBreedingCheckFormView:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit, client):
        self.client = client
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )
        self.nest = Location.objects.filter(nest=True)[0]
        self.pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="testing",
            entered_by=user,
            location=self.nest,
        )

    @pytest.fixture(autouse=True)
    def setup(self, setup_data):
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()

    def test_redirect_if_not_logged_in(self):
        response = self.client.get(reverse("birds:breeding-check"))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_initial_empty_nest(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:breeding-check"))
        assert response.status_code == 200
        assert len(response.context["nest_formset"]) == 1
        form = response.context["nest_formset"][0]
        assert form.initial == {
            "pairing": self.pairing,
            "location": self.nest,
            "eggs": 0,
            "chicks": 0,
        }

    def test_initial_nest_with_egg_and_chick(self):
        user = models.get_sentinel_user()
        status_laid = models.get_unborn_creation_event_type()
        status_hatched = models.get_birth_event_type()
        chick = Animal.objects.create_from_parents(
            sire=self.sire,
            dam=self.dam,
            date=today() - dt_days(9),
            status=status_laid,
            entered_by=user,
            location=self.nest,
        )
        Event.objects.create(
            animal=chick,
            status=status_hatched,
            date=today(),
            entered_by=user,
        )
        Animal.objects.create_from_parents(
            sire=self.sire,
            dam=self.dam,
            date=today(),
            status=status_laid,
            entered_by=user,
            location=self.nest,
        )
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:breeding-check"))
        assert response.status_code == 200
        assert len(response.context["nest_formset"]) == 1
        form = response.context["nest_formset"][0]
        assert form.initial == {
            "pairing": self.pairing,
            "location": self.nest,
            "eggs": 1,
            "chicks": 1,
        }

    def test_includes_open_pairings(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:breeding-check"))
        formset = response.context["nest_formset"]
        assert len(formset) == 1
        assert formset[0].initial["pairing"] == self.pairing

    def test_omits_closed_pairings(self):
        self.pairing.close(today() - dt_days(1), entered_by=models.get_sentinel_user())
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.get(reverse("birds:breeding-check"))
        formset = response.context["nest_formset"]
        assert len(formset) == 0

    def test_error_returns_original_form(self):
        data = {
            "nests-TOTAL_FORMS": 1,
            "nests-INITIAL_FORMS": 1,
            "nests-0-location": self.nest.pk,
            "nests-0-pairing": self.pairing.pk,
            "nests-0-eggs": 0,
            "nests-0-chicks": 1,
        }
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(reverse("birds:breeding-check"), data)
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/breeding_check.html")

    def test_form_with_no_changes(self):
        data = {
            "nests-TOTAL_FORMS": 1,
            "nests-INITIAL_FORMS": 1,
            "nests-0-location": self.nest.pk,
            "nests-0-pairing": self.pairing.pk,
            "nests-0-eggs": 0,
            "nests-0-chicks": 0,
        }
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(reverse("birds:breeding-check"), data)
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/breeding_check_confirm.html")
        form = response.context["nest_formset"][0]
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter(["no changes"])

    def test_add_egg_with_form(self):
        data = {
            "nests-TOTAL_FORMS": 1,
            "nests-INITIAL_FORMS": 1,
            "nests-0-location": self.nest.pk,
            "nests-0-pairing": self.pairing.pk,
            "nests-0-eggs": 1,
            "nests-0-chicks": 0,
        }
        user_data = {
            "user-entered_by": models.get_sentinel_user().pk,
            "user-confirmed": "on",
        }
        # submit the form with confirmation; computed changes tested in the form
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(reverse("birds:breeding-check"), data | user_data)
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:breeding-summary"))
        eggs = self.sire.children.unhatched()
        assert eggs.count() == 1
        egg = eggs.first()
        assert egg.sire() == self.sire
        assert egg.dam() == self.dam
        assert egg.history.laid_on == today()
        assert egg.history.age_group() is None
        nest_checks = NestCheck.objects.all()
        assert nest_checks.count() == 1

    def test_hatch_egg_with_form(self):
        user = models.get_sentinel_user()
        status_laid = models.get_unborn_creation_event_type()
        child_1 = Animal.objects.create_from_parents(
            sire=self.sire,
            dam=self.dam,
            date=today() - dt_days(1),
            status=status_laid,
            entered_by=user,
            location=self.nest,
        )
        data = {
            "nests-TOTAL_FORMS": 1,
            "nests-INITIAL_FORMS": 1,
            "nests-0-location": self.nest.pk,
            "nests-0-pairing": self.pairing.pk,
            "nests-0-eggs": 0,
            "nests-0-chicks": 1,
        }
        user_data = {
            "user-entered_by": models.get_sentinel_user().pk,
            "user-confirmed": "on",
        }
        # submit the form with confirmation; computed changes tested in the form
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(reverse("birds:breeding-check"), data | user_data)
        assert response.status_code == 302
        assertRedirects(response, reverse("birds:breeding-summary"))
        children = self.sire.children.alive()
        assert children.count() == 1
        child = children.first()
        assert child == child_1
        assert child.history.born_on == today()
        assert child.history.age_group() == "hatchling"
        nest_checks = NestCheck.objects.all()
        assert nest_checks.count() == 1


class TestBreedingCheckFormNewPairingView:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit, client):
        self.client = client
        birthday = today() - dt_days(365)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=species,
            status=status,
            date=birthday,
            entered_by=user,
            location=location,
            sex=Animal.Sex.FEMALE,
            band_number=2,
        )
        self.nest = Location.objects.filter(nest=True)[0]

    @pytest.fixture(autouse=True)
    def setup(self, setup_data):
        # Create a user
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        self.test_user1.save()

    def test_nest_check_same_day(self):
        user = models.get_sentinel_user()
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today(),
            purpose="testing",
            entered_by=user,
            location=self.nest,
        )
        data = {
            "nests-TOTAL_FORMS": 1,
            "nests-INITIAL_FORMS": 1,
            "nests-0-location": self.nest.pk,
            "nests-0-pairing": pairing.pk,
            "nests-0-eggs": 0,
            "nests-0-chicks": 0,
        }
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")
        response = self.client.post(reverse("birds:breeding-check"), data)
        assert response.status_code == 200
        assertTemplateUsed(response, "birds/breeding_check_confirm.html")
        form = response.context["nest_formset"][0]
        assert not form.cleaned_data["hatched_eggs"].exists()
        assert list(form.cleaned_data["lost_eggs"]) == []
        assert form.cleaned_data["added_eggs"] == 0
        assert Counter(form.change_summary()) == Counter(["no changes"])


# Views we don't test:
# animal_genealogy - covered well by the model tests
# reservation_entry - TODO


class TestViewPinnedBugs:
    """View behavior that looks wrong. Each test asserts what the code does now;
    the BUG comment says what it probably should do."""

    @pytest.fixture(autouse=True)
    def setup(self, starter_kit, client):
        self.client = client
        self.test_user1 = User.objects.create_user(
            username="testuser1", password="1X<ISRUkw+tuK"
        )
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        self.sire = Animal.objects.create_with_event(
            species=Species.objects.get(pk=1),
            status=status,
            date=today() - dt_days(365),
            entered_by=user,
            location=Location.objects.get(pk=1),
            sex=Animal.Sex.MALE,
            band_color=Color.objects.get(pk=1),
            band_number=1,
        )
        self.dam = Animal.objects.create_with_event(
            species=Species.objects.get(pk=1),
            status=status,
            date=today() - dt_days(365),
            entered_by=user,
            location=Location.objects.get(pk=1),
            sex=Animal.Sex.FEMALE,
            band_color=Color.objects.get(pk=1),
            band_number=2,
        )

    def login(self):
        self.client.login(username="testuser1", password="1X<ISRUkw+tuK")

    @pytest.mark.pinned_bug("PairingFilter active/description refer to missing fields")
    @pytest.mark.parametrize("query", [{"active": "True"}, {"description": "x"}])
    def test_pairing_list_broken_filters(self, query):
        # BUG: Pairing has no `ended` or `description` field
        with pytest.raises(FieldError):
            self.client.get(reverse("birds:pairings"), query)

    @pytest.mark.pinned_bug("AnimalFilter ignores the value of ?living=")
    def test_animal_list_living_false(self):
        Animal.objects.create_with_event(
            species=Species.objects.get(pk=1),
            status=models.get_unborn_creation_event_type(),
            date=today(),
            entered_by=self.test_user1,
            location=Location.objects.get(pk=1),
        )
        response = self.client.get(reverse("birds:animals"), {"living": "False"})
        # BUG: living=False still returns only the living birds (the egg is
        # excluded)
        assert Counter(response.context["animal_list"]) == Counter(
            [self.sire, self.dam]
        )

    @pytest.mark.pinned_bug("SampleFilter ignores the value of ?available=")
    def test_sample_list_available_false(self):
        sample_type = SampleType.objects.get(pk=1)
        _unstored = Sample.objects.create(
            type=sample_type, animal=self.sire, collected_by=self.test_user1
        )
        stored = Sample.objects.create(
            type=sample_type,
            animal=self.sire,
            location=SampleLocation.objects.get(pk=1),
            collected_by=self.test_user1,
        )
        response = self.client.get(reverse("birds:samples"), {"available": "False"})
        # BUG: available=False returns the stored sample, not the unstored one
        assert Counter(response.context["sample_list"]) == Counter([stored])

    @pytest.mark.pinned_bug(
        "event color filter ignores abbreviations, unlike the animal filter (#99)"
    )
    def test_event_list_filter_by_band_abbrv(self):
        response = self.client.get(reverse("birds:events"), {"color": "blue"})
        assert len(response.context["event_list"]) == 2
        response = self.client.get(reverse("birds:events"), {"color": "B"})
        # BUG?: AnimalFilter matches "B"; EventFilter (and the sample and
        # measurement filters) only match the full color name
        assert len(response.context["event_list"]) == 0

    @pytest.mark.pinned_bug("breeding report raises ValueError on bad date ranges")
    @pytest.mark.parametrize(
        "since_days,until_days,message",
        [(11, 0, "more than 10 days"), (0, 2, "until must be after since")],
    )
    def test_breeding_report_bad_range(self, since_days, until_days, message):
        query = {"since": today() - dt_days(since_days)}
        query |= {"until": today() - dt_days(until_days)}
        # BUG: an out-of-range query gives a 500; should be a 400 or a message
        with pytest.raises(ValueError, match=message):
            self.client.get(reverse("birds:breeding-summary"), query)

    @pytest.mark.pinned_bug(
        "breeding check crashes if an invalid POST has a different number of nests"
    )
    def test_breeding_check_invalid_post_with_extra_nest(self):
        nest = Location.objects.filter(nest=True)[0]
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(3),
            purpose="testing",
            entered_by=self.test_user1,
            location=nest,
        )
        # one active pairing, but two forms submitted (e.g. a pairing was
        # closed while the page was open), and the first form is invalid
        data = {"nests-TOTAL_FORMS": 2, "nests-INITIAL_FORMS": 2}
        for i, chicks in enumerate((5, 0)):
            data |= {
                f"nests-{i}-location": nest.pk,
                f"nests-{i}-pairing": pairing.pk,
                f"nests-{i}-eggs": 0,
                f"nests-{i}-chicks": chicks,
            }
        self.login()
        # BUG: zip(pairs, nest_formset, strict=True) fails while rendering
        with pytest.raises(ValueError, match="zip"):
            self.client.post(reverse("birds:breeding-check"), data)


@pytest.mark.pinned_bug("pairing lists crash when there are no animals")
@pytest.mark.parametrize("url_name", ["birds:pairings", "birds:pairings_active"])
def test_pairing_list_with_empty_colony(starter_kit, client, url_name):
    # BUG: Pedigree.from_animals([]) raises; should render an empty list
    with pytest.raises(TypeError):
        client.get(reverse(url_name))
