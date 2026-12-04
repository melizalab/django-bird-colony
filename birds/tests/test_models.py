# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

import datetime
from collections import Counter

import pytest
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError
from django.utils.timezone import make_aware

from birds import models
from birds.models import (
    Animal,
    AnimalLifeHistory,
    Color,
    Event,
    Location,
    Measure,
    Measurement,
    Pairing,
    Parent,
    Plumage,
    Species,
    Status,
)


def make_child(sire, dam, birthday=None, **kwargs):
    """Convenience function to make a child"""
    child = Animal.objects.create(species=sire.species, **kwargs)
    child.parents.set([sire, dam])
    if birthday is not None:
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        Event.objects.create(
            animal=child, status=status, date=birthday, entered_by=user
        )
    return child


def today() -> datetime.date:
    return datetime.date.today()


def dt_days(days: int) -> datetime.timedelta:
    return datetime.timedelta(days=days)


@pytest.mark.usefixtures("starter_kit")
class TestAnimalModel:
    def test_create_bird_with_event(self):
        species = Species.objects.get(pk=1)
        status = models.get_birth_event_type()
        age = datetime.timedelta(days=5)
        birthday = today() - age
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)
        bird = Animal.objects.create_with_event(
            species=species,
            date=birthday,
            status=status,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
        )
        bird = Animal.objects.get(pk=bird.pk)
        assert bird.history.is_alive()
        assert bird.sex == Animal.Sex.MALE
        assert bird.event_set.count() == 1
        event = bird.event_set.first()
        assert event.location == location
        assert event.date == birthday
        assert event.status == status

    def test_name_of_banded_bird(self):
        band_number = 10
        species = Species.objects.get(pk=1)
        bird = Animal(species=species, band_number=band_number)
        assert bird.name == f"{species.code}_{band_number}"

    def test_name_of_color_banded_bird(self):
        band_number = 10
        species = Species.objects.get(pk=1)
        color = Color.objects.get(pk=1)
        bird = Animal(species=species, band_number=band_number, band_color=color)
        assert bird.name == f"{species.code}_{color.name}_{band_number}"

    def test_name_of_bird_with_band_zero(self):
        species = Species.objects.get(pk=1)
        color = Color.objects.get(pk=1)
        assert Animal(species=species, band_number=0).name == f"{species.code}_0"
        bird = Animal(species=species, band_number=0, band_color=color)
        assert bird.name == f"{species.code}_{color.name}_0"

    def test_name_of_unbanded_bird(self):
        species = Species.objects.get(pk=1)
        bird = Animal(species=species)
        assert bird.name == f"{species.code}_{bird.short_uuid()}"

    def test_status_of_bird_without_events(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        assert bird.acquisition_event() is None
        assert bird.removal_event() is None

        random_date = today() - datetime.timedelta(days=5)
        assert bird not in Animal.objects.alive()
        assert bird not in Animal.objects.hatched()
        # with pytest.raises(Animal.life_history.RelatedObjectDoesNotExist):
        #     _ = bird.life_history
        assert not bird.history.is_alive()
        annotated_bird = Animal.objects.with_dates().get(pk=bird.pk)
        assert annotated_bird.born_on is None
        assert annotated_bird.acquired_on is None
        assert annotated_bird.died_on is None
        assert annotated_bird.laid_on is None
        annotated_bird = Animal.objects.with_dates(random_date).get(pk=bird.pk)
        assert annotated_bird.born_on is None
        assert annotated_bird.acquired_on is None
        assert annotated_bird.died_on is None
        assert annotated_bird.laid_on is None

    def test_status_of_hatched_bird(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status = models.get_birth_event_type()
        age = dt_days(5)
        birthday = today() - age
        user = models.get_sentinel_user()

        event = Event.objects.create(
            animal=bird, status=status, date=birthday, entered_by=user
        )
        assert bird.acquisition_event() == event
        assert bird.removal_event() is None

        bird = Animal.objects.get(pk=bird.pk)
        assert bird.history.born_on == birthday
        assert bird.history.acquired_on == birthday
        assert bird.history.died_on is None
        assert bird.history.laid_on is None

        assert bird.history.is_alive()
        assert bird.history.age() == age
        assert bird.history.removal_outcome() is None
        assert bird.history.expected_hatch() is None

        assert bird in Animal.objects.alive()
        assert bird in Animal.objects.hatched()
        assert bird not in Animal.objects.lost()
        assert bird not in Animal.objects.unhatched()
        assert bird not in Animal.objects.eggs()
        assert bird in Animal.objects.alive(birthday)
        assert bird not in Animal.objects.alive(birthday - dt_days(1))
        assert bird in Animal.objects.existing(birthday)
        assert bird not in Animal.objects.existing(birthday - dt_days(1))

    def test_status_of_transferred_bird(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status = Status.objects.get(name="transferred in")
        assert status.adds is not None
        acq_on = today() - dt_days(10)
        user = models.get_sentinel_user()
        event = Event.objects.create(
            animal=bird, status=status, date=acq_on, entered_by=user
        )

        bird = Animal.objects.get(pk=bird.pk)
        assert bird.acquisition_event() == event
        assert bird.history.born_on is None
        assert bird.history.acquired_on == acq_on
        assert bird.history.died_on is None
        assert bird.history.laid_on is None
        assert bird.history.is_alive()
        assert bird.history.age() is None
        assert bird.history.removal_outcome() is None
        assert bird.history.age_group() == models.ADULT_ANIMAL_NAME
        assert bird.history.expected_hatch() is None

        assert bird in Animal.objects.alive()
        assert bird not in Animal.objects.hatched()
        assert bird in Animal.objects.unhatched()
        assert bird in Animal.objects.unhatched().alive()
        assert bird not in Animal.objects.eggs()
        assert bird in Animal.objects.alive(acq_on)
        assert bird not in Animal.objects.alive(acq_on - dt_days(1))
        assert bird in Animal.objects.existing(acq_on)
        assert bird not in Animal.objects.existing(acq_on - dt_days(1))

    def test_status_of_dead_transferred_bird(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status_acq = Status.objects.get(name="transferred in")
        status_died = Status.objects.get(name="died")
        assert status_acq.adds is not None
        assert status_died.removes is not None
        acq_on = today() - dt_days(10)
        died_on = today()
        user = models.get_sentinel_user()
        event_acq = Event.objects.create(
            animal=bird, status=status_acq, date=acq_on, entered_by=user
        )
        event_died = Event.objects.create(
            animal=bird, status=status_died, date=died_on, entered_by=user
        )

        assert bird.acquisition_event() == event_acq
        assert bird.removal_event() == event_died

        # reload from the db
        bird = Animal.objects.get(pk=bird.pk)
        lh = bird.history
        assert lh.born_on is None
        assert lh.acquired_on == acq_on
        assert lh.died_on == died_on
        assert lh.laid_on is None
        assert not lh.is_alive()
        assert lh.age() is None
        assert lh.life_stage() == AnimalLifeHistory.LifeStage.DEAD
        assert lh.removal_outcome() == AnimalLifeHistory.RemovalOutcome.UNEXPECTED
        assert lh.age_group() == models.ADULT_ANIMAL_NAME
        assert lh.expected_hatch() is None

        assert bird not in Animal.objects.alive()
        assert bird not in Animal.objects.hatched()
        assert bird in Animal.objects.unhatched()
        assert bird not in Animal.objects.unhatched().alive()
        assert bird not in Animal.objects.eggs()
        assert bird in Animal.objects.alive(acq_on)
        assert bird not in Animal.objects.alive(acq_on - dt_days(1))
        assert bird not in Animal.objects.alive(died_on + dt_days(1))
        assert bird in Animal.objects.existing(acq_on)
        assert bird not in Animal.objects.existing(acq_on - dt_days(1))
        assert bird not in Animal.objects.existing(died_on + dt_days(1))

    def test_status_of_dead_bird(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        user = models.get_sentinel_user()
        status_born = models.get_birth_event_type()
        assert status_born.adds is not None
        born_on = today() - dt_days(10)
        event_born = Event.objects.create(
            animal=bird, status=status_born, date=born_on, entered_by=user
        )
        status_died = Status.objects.get(name="died")
        assert status_died.removes is not None
        died_on = today() - dt_days(1)
        event_died = Event.objects.create(
            animal=bird, status=status_died, date=died_on, entered_by=user
        )

        assert bird.acquisition_event() == event_born
        assert bird.removal_event() == event_died

        bird = Animal.objects.get(pk=bird.pk)
        lh = bird.history
        assert lh.born_on == born_on
        assert lh.acquired_on == born_on
        assert lh.died_on == died_on
        assert lh.is_alive() is False
        # the starter kit has "died" as unexpected
        assert lh.removal_outcome() == AnimalLifeHistory.RemovalOutcome.UNEXPECTED
        assert lh.age() == died_on - born_on
        assert lh.expected_hatch() is None

        assert bird not in Animal.objects.alive()
        assert bird in Animal.objects.hatched()
        assert bird not in Animal.objects.eggs()
        assert bird in Animal.objects.lost()
        assert bird not in Animal.objects.unhatched()
        assert bird in Animal.objects.alive(born_on)
        assert bird in Animal.objects.alive(died_on - dt_days(1))
        assert bird not in Animal.objects.alive(born_on - dt_days(1))
        assert bird in Animal.objects.existing(born_on)
        assert bird in Animal.objects.existing(died_on - dt_days(1))
        assert bird not in Animal.objects.existing(born_on - dt_days(1))

    def test_bird_hatched_alive_order(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        user = models.get_sentinel_user()
        status_born = models.get_birth_event_type()
        assert status_born.adds is not None
        born_on = today() - dt_days(10)
        Event.objects.create(
            animal=bird, status=status_born, date=born_on, entered_by=user
        )
        # it should not matter what order these are called in
        assert bird in Animal.objects.alive().hatched()
        assert bird in Animal.objects.hatched().alive()
        assert bird not in Animal.objects.unhatched().alive()
        assert bird not in Animal.objects.alive().unhatched()
        assert bird not in Animal.objects.lost()
        assert bird.history.expected_hatch() is None, (
            "hatched bird should not have expected hatch"
        )

        status_died = Status.objects.get(name="died")
        assert status_died.removes is not None
        died_on = today() - dt_days(1)
        Event.objects.create(
            animal=bird, status=status_died, date=died_on, entered_by=user
        )
        assert bird not in Animal.objects.hatched().alive()
        assert bird not in Animal.objects.alive().hatched()
        assert bird not in Animal.objects.unhatched().alive()
        assert bird not in Animal.objects.alive().unhatched()
        assert bird in Animal.objects.lost()

    def test_status_of_egg(self):
        species = Species.objects.get(pk=1)
        egg = Animal.objects.create(species=species)
        user = models.get_sentinel_user()
        status_laid = models.get_unborn_creation_event_type()
        assert status_laid.adds == Status.AdditionType.EGG
        laid_on = today() - dt_days(10)
        Event.objects.create(
            animal=egg, status=status_laid, date=laid_on, entered_by=user
        )

        assert egg.acquisition_event() is None
        eggspected_hatch = laid_on + datetime.timedelta(days=species.incubation_days)

        egg = Animal.objects.get(pk=egg.pk)
        lh = egg.history
        assert lh.laid_on == laid_on
        assert lh.born_on is None
        assert lh.acquired_on is None
        assert lh.died_on is None
        assert lh.age() is None
        assert lh.is_alive() is False, "an egg is not alive"
        assert lh.life_stage() == AnimalLifeHistory.LifeStage.EGG
        assert lh.removal_outcome() is None
        assert lh.age_group() is None
        assert lh.expected_hatch() == eggspected_hatch

        assert egg not in Animal.objects.alive()
        assert egg not in Animal.objects.hatched()
        assert egg in Animal.objects.unhatched()
        assert egg in Animal.objects.eggs()
        assert egg in Animal.objects.existing(laid_on)
        assert egg in Animal.objects.eggs(laid_on)
        assert egg not in Animal.objects.existing(laid_on - dt_days(1))
        assert egg not in Animal.objects.eggs(laid_on - dt_days(1))

    def test_status_of_lost_egg(self):
        species = Species.objects.get(pk=1)
        egg = Animal.objects.create(species=species)
        user = models.get_sentinel_user()
        status_laid = models.get_unborn_creation_event_type()
        status_lost = Status.objects.get(name=models.BAD_EGG_EVENT_NAME)
        laid_on = today() - dt_days(10)
        Event.objects.create(
            animal=egg, status=status_laid, date=laid_on, entered_by=user
        )
        lost_on = today() - dt_days(2)
        Event.objects.create(
            animal=egg, status=status_lost, date=lost_on, entered_by=user
        )

        assert egg.acquisition_event() is None

        egg = Animal.objects.get(pk=egg.pk)
        lh = egg.history
        assert lh.laid_on == laid_on
        assert lh.born_on is None
        assert lh.acquired_on is None
        assert lh.died_on == lost_on
        assert lh.age() is None
        assert lh.is_alive() is False, "an egg is not alive"
        assert lh.life_stage() == AnimalLifeHistory.LifeStage.BAD_EGG
        assert lh.removal_outcome() == AnimalLifeHistory.RemovalOutcome.UNEXPECTED
        assert lh.age_group() is None
        assert lh.expected_hatch() is None, "lost egg should not have expected hatch"

        assert egg not in Animal.objects.alive()
        assert egg not in Animal.objects.hatched()
        assert egg in Animal.objects.unhatched()
        assert egg in Animal.objects.eggs()
        assert egg not in Animal.objects.unhatched().existing()
        assert egg in Animal.objects.existing(laid_on)
        assert egg in Animal.objects.eggs(laid_on)
        assert egg not in Animal.objects.existing(laid_on - dt_days(1))
        assert egg not in Animal.objects.eggs(laid_on - dt_days(1))
        assert egg not in Animal.objects.existing(lost_on)

    def test_history_as_of_date(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        models.get_birth_event_type()
        age = dt_days(5)
        birthday = today() - age
        user = models.get_sentinel_user()
        laid_on = today() - dt_days(10)
        Event.objects.create(
            animal=bird,
            status=models.get_unborn_creation_event_type(),
            date=laid_on,
            entered_by=user,
        )
        Event.objects.create(
            animal=bird,
            status=models.get_birth_event_type(),
            date=birthday,
            entered_by=user,
        )
        Event.objects.create(
            animal=bird,
            status=models.get_death_event_type(),
            date=today(),
            entered_by=user,
        )
        bird = Animal.objects.get(pk=bird.pk)
        lh = bird.history
        assert not lh.is_alive()
        assert lh.laid_on == laid_on
        assert lh.born_on == birthday
        assert lh.acquired_on == birthday
        assert lh.died_on == today()
        assert lh.age() == age
        assert lh.life_stage() == AnimalLifeHistory.LifeStage.DEAD

        assert lh.is_alive(birthday)
        assert lh.laid_as_of(birthday) is True
        assert lh.born_as_of(birthday) is True
        assert lh.acquired_as_of(birthday) is True
        assert lh.died_as_of(birthday) is False
        assert lh.age(birthday) == dt_days(0)
        assert lh.life_stage(birthday) == AnimalLifeHistory.LifeStage.ALIVE

        date = birthday - dt_days(1)
        assert not lh.is_alive(date)
        assert lh.laid_as_of(date) is True
        assert lh.born_as_of(date) is False
        assert lh.acquired_as_of(date) is False
        assert lh.died_as_of(date) is False
        assert lh.age(date) is None
        assert lh.life_stage(date) == AnimalLifeHistory.LifeStage.EGG

        date = laid_on - dt_days(1)
        assert lh.laid_as_of(date) is False
        assert lh.born_as_of(date) is False
        assert lh.acquired_as_of(date) is False
        assert lh.died_as_of(date) is False
        assert lh.age(date) is None
        assert lh.life_stage(date) is None

    def test_age_grouping(self):
        species = Species.objects.get(pk=1)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        youngest_group = species.age_set.get(min_days=0)
        for age_group in species.age_set.all():
            bird = Animal.objects.create(species=species)
            birthday = today() - datetime.timedelta(days=age_group.min_days)
            Event.objects.create(
                animal=bird, status=status, date=birthday, entered_by=user
            )
            bird = Animal.objects.get(pk=bird.pk)
            assert bird.history.age_group() == age_group.name
            assert bird.history.age_group(birthday) == youngest_group.name
            assert bird.history.age_group(birthday - dt_days(1)) is None

    def test_age_grouping_of_egg(self):
        species = Species.objects.get(pk=1)
        status = models.get_unborn_creation_event_type()
        user = models.get_sentinel_user()
        laid_on = today() - dt_days(7)
        egg = Animal.objects.create(species=species)
        _event = Event.objects.create(
            animal=egg, status=status, date=laid_on, entered_by=user
        )

        egg_from_db = Animal.objects.get(pk=egg.pk)
        assert egg_from_db.history.age_group() is None
        # Adding a hatch event
        _event = Event.objects.create(
            animal=egg,
            status=models.get_birth_event_type(),
            date=today(),
            entered_by=user,
        )

        egg_from_db = Animal.objects.get(pk=egg.pk)
        assert egg_from_db.history.age_group() == "hatchling"
        assert egg_from_db.history.age_group(laid_on) is None
        assert egg_from_db.history.age_group(laid_on - dt_days(1)) is None

    def test_bird_locations(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        assert bird.last_location(today()) is None
        user = models.get_sentinel_user()
        status_1 = models.get_birth_event_type()
        birthday = today() - dt_days(10)
        location_1 = Location.objects.get(pk=2)
        Event.objects.create(
            animal=bird,
            status=status_1,
            date=birthday,
            entered_by=user,
            location=location_1,
        )
        bird = Animal.objects.get(pk=bird.pk)
        assert bird.last_location(today()) == location_1
        assert bird.history.last_location == location_1
        abird = Animal.objects.with_location().get(pk=bird.pk)
        assert abird.last_location_id == location_1.id

        status_2 = Status.objects.get(name="moved")
        date_2 = today() - dt_days(1)
        location_2 = Location.objects.get(pk=1)
        Event.objects.create(
            animal=bird,
            status=status_2,
            date=date_2,
            entered_by=user,
            location=location_2,
        )
        assert bird.last_location(today()) == location_2
        abird = Animal.objects.with_location().get(pk=bird.pk)
        assert abird.last_location_id == location_2.id
        assert bird.last_location(on_date=birthday) == location_1
        abird = Animal.objects.with_location(on_date=birthday).get(pk=bird.pk)
        assert abird.last_location_id == location_1.id
        assert bird.last_location(on_date=birthday - dt_days(1)) is None
        abird = Animal.objects.with_location(on_date=birthday - dt_days(1)).get(
            pk=bird.pk
        )
        assert abird.last_location_id is None

        assert abird.history.last_location == location_2, (
            "cached location in life history does not match last location"
        )

    def test_updating_sex(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        assert not bird.sexed()
        assert bird.sex == Animal.Sex.UNKNOWN_SEX

        user = models.get_sentinel_user()
        date = today()
        event = bird.update_sex(Animal.Sex.FEMALE, date=date, entered_by=user)
        # force refresh from database
        bird = Animal.objects.get(pk=bird.pk)
        assert bird.sexed()
        assert bird.sex == Animal.Sex.FEMALE
        assert event in bird.event_set.all()

    def test_updating_band(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        assert bird.sex == Animal.Sex.UNKNOWN_SEX
        assert bird.band_number is None
        assert bird.band_color is None
        assert bird.plumage is None
        user = models.get_sentinel_user()
        color = Color.objects.get(pk=1)
        event = bird.update_band(
            band_number=100,
            band_color=color,
            date=today(),
            entered_by=user,
        )
        # force refresh from database
        bird = Animal.objects.get(pk=bird.pk)
        assert not bird.sexed()
        assert bird.band_number == 100
        assert bird.band_color == color
        assert bird.plumage is None
        assert event.location is None
        assert event in bird.event_set.all()

    def test_updating_band_does_not_clear_properties(self):
        species = Species.objects.get(pk=1)
        plumage = Plumage.objects.get(pk=1)
        bird = Animal.objects.create(
            species=species, sex=Animal.Sex.MALE, plumage=plumage
        )
        user = models.get_sentinel_user()
        color = Color.objects.get(pk=1)
        bird.update_band(
            band_number=100,
            band_color=color,
            date=today(),
            entered_by=user,
        )
        # force refresh from database
        bird = Animal.objects.get(pk=bird.pk)
        assert bird.sex == Animal.Sex.MALE
        assert bird.band_number == 100
        assert bird.band_color == color
        assert bird.plumage == plumage

    # Animals should only have one acquisition and one removal event; these
    # tests check which one is returned when there are more by mistake.
    def add_events(self, bird, *events):
        """Add (status_name, days_ago, created_at) events; return them in order"""
        user = models.get_sentinel_user()
        out = []
        for status_name, days_ago, created_at in events:
            event = Event.objects.create(
                animal=bird,
                status=Status.objects.get(name=status_name),
                date=today() - dt_days(days_ago),
                entered_by=user,
            )
            # set explicitly so the same-day tests don't depend on timing
            Event.objects.filter(pk=event.pk).update(created_at=created_at)
            out.append(event)
        return out

    def test_acquisition_event_is_earliest(self):
        bird = Animal.objects.create(species=Species.objects.get(pk=1))
        t = make_aware(datetime.datetime(2024, 1, 1))
        earliest, _later = self.add_events(
            bird,
            ("transferred in", 20, t),
            ("transferred in", 5, t + datetime.timedelta(hours=1)),
        )
        assert bird.acquisition_event() == earliest
        bird = Animal.objects.get(pk=bird.pk)
        assert bird.acquisition_event().date == bird.history.acquired_on

    def test_acquisition_event_on_same_day_is_first_entered(self):
        bird = Animal.objects.create(species=Species.objects.get(pk=1))
        t = make_aware(datetime.datetime(2024, 1, 1))
        # create the later-entered event first, so creation order can't decide
        _second, first = self.add_events(
            bird,
            ("transferred in", 5, t + datetime.timedelta(hours=1)),
            ("hatched", 5, t),
        )
        assert bird.acquisition_event() == first

    def test_removal_event_is_latest(self):
        bird = Animal.objects.create(species=Species.objects.get(pk=1))
        t = make_aware(datetime.datetime(2024, 1, 1))
        _acquired, _earlier, latest = self.add_events(
            bird,
            ("transferred in", 20, t),
            ("transferred out", 3, t + datetime.timedelta(hours=1)),
            ("died", 1, t + datetime.timedelta(hours=2)),
        )
        assert bird.removal_event() == latest
        bird = Animal.objects.get(pk=bird.pk)
        assert bird.removal_event().date == bird.history.died_on

    def test_removal_event_on_same_day_is_last_entered(self):
        bird = Animal.objects.create(species=Species.objects.get(pk=1))
        t = make_aware(datetime.datetime(2024, 1, 1))
        # create the later-entered event first, so creation order can't decide
        last, _first = self.add_events(
            bird,
            ("died", 1, t + datetime.timedelta(hours=1)),
            ("transferred out", 1, t),
        )
        assert bird.removal_event() == last

    def make_bird_with_events(self):
        user = models.get_sentinel_user()
        bird = Animal.objects.create_with_event(
            Species.objects.get(pk=1),
            date=today() - dt_days(5),
            status=models.get_birth_event_type(),
            entered_by=user,
            location=Location.objects.get(pk=1),
        )
        Event.objects.create(
            animal=bird,
            status=Status.objects.get(name="moved"),
            date=today(),
            entered_by=user,
            location=Location.objects.get(pk=2),
        )
        return bird

    def assert_deleted(self, bird):
        assert not Animal.objects.filter(pk=bird.pk).exists()
        assert not Event.objects.filter(animal_id=bird.pk).exists()
        assert not AnimalLifeHistory.objects.filter(animal_id=bird.pk).exists()

    # these tests must commit, because the foreign key checks that caught the
    # re-created life history are deferred until the end of the transaction
    @pytest.mark.django_db(transaction=True)
    def test_can_delete_animal_with_events(self):
        bird = self.make_bird_with_events()
        bird.delete()
        self.assert_deleted(bird)

    @pytest.mark.django_db(transaction=True)
    def test_can_delete_animals_with_events_by_queryset(self):
        # the admin's bulk delete action deletes a queryset
        birds = [self.make_bird_with_events() for _ in range(2)]
        Animal.objects.filter(pk__in=[bird.pk for bird in birds]).delete()
        for bird in birds:
            self.assert_deleted(bird)

    def test_deleting_event_updates_life_history(self):
        bird = self.make_bird_with_events()
        death = Event.objects.create(
            animal=bird,
            status=models.get_death_event_type(),
            date=today(),
            entered_by=models.get_sentinel_user(),
        )
        assert not Animal.objects.get(pk=bird.pk).history.is_alive()
        death.delete()
        lh = Animal.objects.get(pk=bird.pk).history
        assert lh.died_on is None
        assert lh.is_alive()


@pytest.mark.usefixtures("starter_kit")
class TestParentModel:
    def test_bird_parents(self):
        species = Species.objects.get(pk=1)
        sire = Animal.objects.create(species=species, sex=Animal.Sex.MALE)
        dam = Animal.objects.create(species=species, sex=Animal.Sex.FEMALE)
        child = make_child(sire, dam)
        assert child.sire() == sire
        assert child.dam() == dam
        assert child.full_siblings().count() == 0
        assert sire.children.contains(child)
        assert dam.children.contains(child)
        assert sire.children.unhatched().count() == 1, (
            "a bird with no events should be in the unhatched group"
        )
        assert sire.children.hatched().count() == 0, (
            "a bird with no events should not be in the hatched group"
        )
        assert sire.children.alive().count() == 0, (
            "a bird with no events should not be in the alive group"
        )

    def test_create_bird_from_parents(self):
        species = Species.objects.get(pk=1)
        sire = Animal.objects.create(species=species, sex=Animal.Sex.MALE)
        dam = Animal.objects.create(species=species, sex=Animal.Sex.FEMALE)
        status = models.get_birth_event_type()
        age = dt_days(5)
        birthday = today() - age
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)
        bird = Animal.objects.create_from_parents(
            sire=sire,
            dam=dam,
            date=birthday,
            status=status,
            entered_by=user,
            location=location,
            description="testing 123",
            sex=Animal.Sex.FEMALE,
        )
        assert bird.sex == Animal.Sex.FEMALE
        assert bird.event_set.count() == 1
        event = bird.event_set.first()
        assert event.location == location
        assert event.date == birthday
        assert event.status == status
        assert bird.sire() == sire
        assert bird.dam() == dam
        assert sire.children.contains(bird)
        assert dam.children.contains(bird)
        assert bird.full_siblings().count() == 0

    def test_pedigree(self):
        species = Species.objects.get(pk=1)
        sire = Animal.objects.create(species=species, sex=Animal.Sex.MALE)
        dam = Animal.objects.create(species=species, sex=Animal.Sex.FEMALE)
        child = make_child(sire, dam)
        pedigree = Parent.objects.pedigree_subgraph_keys([child])
        assert sorted(pedigree) == sorted(
            [(sire.uuid, []), (dam.uuid, []), (child.uuid, [dam.uuid, sire.uuid])]
        )

    def test_bird_child_counts(self):
        user = models.get_sentinel_user()
        species = Species.objects.get(pk=1)
        sire = Animal.objects.create(species=species, sex=Animal.Sex.MALE)
        dam = Animal.objects.create(species=species, sex=Animal.Sex.FEMALE)
        status_laid = models.get_unborn_creation_event_type()
        status_died = models.get_death_event_type()
        birthday = today() - dt_days(5)
        # one egg
        egg = Animal.objects.create(species=species)
        egg.parents.set([sire, dam])
        Event.objects.create(
            animal=egg, status=status_laid, date=today(), entered_by=user
        )
        # one living child
        living_child = make_child(sire, dam, birthday)
        # add the egg event
        Event.objects.create(
            animal=living_child,
            status=status_laid,
            date=birthday - dt_days(14),
            entered_by=user,
        )
        # one deceased child
        deceased_child = make_child(sire, dam, birthday)
        # add the egg event
        Event.objects.create(
            animal=deceased_child,
            status=status_laid,
            date=birthday - dt_days(14),
            entered_by=user,
        )
        # add the death event
        Event.objects.create(
            animal=deceased_child, status=status_died, date=today(), entered_by=user
        )

        assert sire.children.unhatched().count() == 1
        assert sire.children.hatched().count() == 2
        assert sire.children.alive().count() == 1
        annotated = Animal.objects.with_child_counts().get(uuid=dam.uuid)
        assert annotated.n_eggs == 3
        assert annotated.n_hatched == 2
        assert annotated.n_alive == 1

    def test_genealogy(self):
        species = Species.objects.get(pk=1)
        born_status = models.get_birth_event_type()
        died_status = models.get_death_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)

        birthday = today() - dt_days(365)
        sire = Animal.objects.create_with_event(
            species=species,
            date=birthday,
            entered_by=user,
            location=location,
            status=born_status,
            sex=Animal.Sex.MALE,
        )
        dam = Animal.objects.create_with_event(
            species=species,
            date=birthday,
            entered_by=user,
            location=location,
            status=born_status,
            sex=Animal.Sex.FEMALE,
        )
        # add death event for dam to check that alive status is correct
        Event.objects.create(
            animal=dam,
            date=today() - dt_days(5),
            entered_by=user,
            status=died_status,
        )
        son = Animal.objects.create_from_parents(
            sire=sire,
            dam=dam,
            date=today() - dt_days(100),
            status=born_status,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
        )
        wife = Animal.objects.create_with_event(
            species=species,
            date=today() - dt_days(99),
            location=location,
            status=born_status,
            entered_by=user,
            sex=Animal.Sex.FEMALE,
        )
        grandson = make_child(
            son,
            wife,
            today() - dt_days(50),
            sex=Animal.Sex.MALE,
        )
        granddaughter_1 = make_child(
            son,
            wife,
            today() - dt_days(50),
            sex=Animal.Sex.FEMALE,
        )
        granddaughter_2 = make_child(
            son,
            wife,
            today() - dt_days(45),
            sex=Animal.Sex.FEMALE,
        )
        # add death event to check that alive status of descendents is correct
        Event.objects.create(
            animal=granddaughter_2,
            date=today() - dt_days(1),
            entered_by=user,
            status=died_status,
        )
        children = Animal.objects.descendents_of(sire, generation=1)
        assert Counter(children) == Counter([son])
        grandchildren = Animal.objects.descendents_of(sire, generation=2)
        assert Counter(grandchildren) == Counter(
            [grandson, granddaughter_1, granddaughter_2]
        )
        assert Counter(grandchildren.hatched()) == Counter(
            [grandson, granddaughter_1, granddaughter_2]
        )
        assert Counter(grandchildren.hatched().alive()) == Counter(
            [grandson, granddaughter_1]
        )
        assert Counter(grandchildren.alive()) == Counter([grandson, granddaughter_1])
        assert Counter(Animal.objects.ancestors_of(son, generation=1)) == Counter(
            [sire, dam]
        )
        assert Counter(Animal.objects.descendents_of(son, generation=1)) == Counter(
            [grandson, granddaughter_1, granddaughter_2]
        )
        assert Counter(grandson.full_siblings()) == Counter(
            [granddaughter_1, granddaughter_2]
        )
        assert Counter(granddaughter_1.full_siblings()) == Counter(
            [grandson, granddaughter_2]
        )
        parents = Animal.objects.ancestors_of(grandson, generation=1)
        assert Counter(parents) == Counter([son, wife])
        grandparents = Animal.objects.ancestors_of(grandson, generation=2)
        assert Counter(grandparents) == Counter([sire, dam])
        assert Counter(grandparents.alive()) == Counter([sire])

        pedigree = Parent.objects.pedigree_subgraph_keys([grandson, granddaughter_1])
        assert sorted(pedigree) == sorted(
            [
                (sire.uuid, []),
                (dam.uuid, []),
                (wife.uuid, []),
                (son.uuid, [dam.uuid, sire.uuid]),
                (grandson.uuid, [wife.uuid, son.uuid]),
                (granddaughter_1.uuid, [wife.uuid, son.uuid]),
            ]
        )

    def test_inbreeding_coefficient(self):
        species = Species.objects.get(pk=1)
        born_status = models.get_birth_event_type()
        died_status = models.get_death_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)

        birthday = today() - dt_days(365)
        sire = Animal.objects.create_with_event(
            species=species,
            date=birthday,
            entered_by=user,
            location=location,
            status=born_status,
            sex=Animal.Sex.MALE,
        )
        dam = Animal.objects.create_with_event(
            species=species,
            date=birthday,
            entered_by=user,
            location=location,
            status=born_status,
            sex=Animal.Sex.FEMALE,
        )
        # add death event for sire
        Event.objects.create(
            animal=sire,
            date=today() - dt_days(5),
            entered_by=user,
            status=died_status,
        )
        son = Animal.objects.create_from_parents(
            sire=sire,
            dam=dam,
            date=today() - dt_days(100),
            status=born_status,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
        )
        _wife = Animal.objects.create_with_event(
            species=species,
            date=today() - dt_days(99),
            location=location,
            status=born_status,
            entered_by=user,
            sex=Animal.Sex.FEMALE,
        )
        # F1 cross
        double_grandson = make_child(
            son,
            dam,
            today() - dt_days(50),
            sex=Animal.Sex.MALE,
        )

        bird = Animal.objects.get(pk=sire.pk)
        assert bird.history.inbreeding_coefficient == 0.0, (
            "founder should have inbreeding of 0"
        )
        bird = Animal.objects.get(pk=son.pk)
        assert bird.history.inbreeding_coefficient == 0.0, (
            "son of two founders should have inbreeding of 0"
        )
        bird = Animal.objects.get(pk=double_grandson.pk)
        assert bird.history.inbreeding_coefficient == 0.25, (
            "double grandchild should have inbreeding of 0.25"
        )

    def test_inbreeding_coefficient_kept_after_death(self):
        # dead animals without hatched children are left out of the pedigree,
        # so recomputing their inbreeding should keep the value from when they
        # were alive
        species = Species.objects.get(pk=1)
        born_status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)
        sire = Animal.objects.create_with_event(
            species,
            date=today() - dt_days(365),
            entered_by=user,
            location=location,
            status=born_status,
            sex=Animal.Sex.MALE,
        )
        dam = Animal.objects.create_with_event(
            species,
            date=today() - dt_days(365),
            entered_by=user,
            location=location,
            status=born_status,
            sex=Animal.Sex.FEMALE,
        )
        son = Animal.objects.create_from_parents(
            sire=sire,
            dam=dam,
            date=today() - dt_days(100),
            status=born_status,
            entered_by=user,
            location=location,
            sex=Animal.Sex.MALE,
        )
        # a full sibling of the son (not inbred) and a child of the son and his
        # mother (inbreeding 0.25); neither has children of its own
        sibling = Animal.objects.create_from_parents(
            sire=sire,
            dam=dam,
            date=today() - dt_days(50),
            status=born_status,
            entered_by=user,
            location=location,
        )
        inbred = Animal.objects.create_from_parents(
            sire=son,
            dam=dam,
            date=today() - dt_days(50),
            status=born_status,
            entered_by=user,
            location=location,
        )
        children = {"outbred": sibling, "inbred": inbred}
        expected = {"outbred": 0.0, "inbred": 0.25}
        for key, child in children.items():
            Event.objects.create(
                animal=child,
                status=models.get_death_event_type(),
                date=today(),
                entered_by=user,
            )
            child = Animal.objects.get(pk=child.pk)
            assert child not in Animal.objects.for_pedigree()
            child.history.update_from_pedigree()
            assert (
                Animal.objects.get(pk=child.pk).history.inbreeding_coefficient
                == expected[key]
            ), f"{key} child lost its inbreeding coefficient after death"

    def test_inbreeding_coefficient_not_invented_after_death(self):
        species = Species.objects.get(pk=1)
        born_status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=2)
        sire = Animal.objects.create(species=species, sex=Animal.Sex.MALE)
        dam = Animal.objects.create(species=species, sex=Animal.Sex.FEMALE)
        child = Animal.objects.create_from_parents(
            sire=sire,
            dam=dam,
            date=today() - dt_days(10),
            status=born_status,
            entered_by=user,
            location=location,
        )
        Event.objects.create(
            animal=child,
            status=models.get_death_event_type(),
            date=today(),
            entered_by=user,
        )
        AnimalLifeHistory.objects.filter(animal=child).update(
            inbreeding_coefficient=None
        )
        child = Animal.objects.get(pk=child.pk)
        child.history.update_from_pedigree()
        # never computed while alive, so it stays unknown
        assert Animal.objects.get(pk=child.pk).history.inbreeding_coefficient is None


@pytest.mark.usefixtures("starter_kit")
class TestEventModel:
    def test_age_at_event_time(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status = models.get_birth_event_type()
        age = dt_days(5)
        birthday = today() - age
        user = models.get_sentinel_user()
        event = Event.objects.create(
            animal=bird, status=status, date=birthday, entered_by=user
        )
        event = Event.objects.get(pk=event.pk)
        assert event.age() == dt_days(0)
        status_2 = Status.objects.get(name="moved")
        date_2 = today() - dt_days(1)
        event_2 = Event.objects.create(
            animal=bird,
            status=status_2,
            date=date_2,
            entered_by=user,
        )
        event = Event.objects.get(pk=event_2.pk)
        assert event.age() == date_2 - birthday

    def test_age_at_event_time_for_unhatched_bird(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        user = models.get_sentinel_user()
        status_2 = Status.objects.get(name="moved")
        date_2 = today() - dt_days(1)
        event_2 = Event(
            animal=bird,
            status=status_2,
            date=date_2,
            entered_by=user,
        )
        assert event_2.age() is None

    def test_most_recent_event(self):
        species = Species.objects.get(pk=1)
        bird_1 = Animal.objects.create(species=species)
        # add two events to each bird
        user = models.get_sentinel_user()
        status = Status.objects.get(name="moved")
        event_1_1 = Event.objects.create(
            animal=bird_1,
            status=status,
            date=today() - dt_days(1),
            entered_by=user,
        )
        Event.objects.create(
            animal=bird_1,
            status=status,
            date=today() - dt_days(10),
            entered_by=user,
        )

        bird_2 = Animal.objects.create(species=species)
        Event.objects.create(
            animal=bird_2,
            status=status,
            date=today() - dt_days(50),
            entered_by=user,
        )

        event_2_2 = Event.objects.create(
            animal=bird_2,
            status=status,
            date=today() - dt_days(25),
            entered_by=user,
        )

        latest_events = Event.objects.latest_by_animal()
        assert Counter(latest_events) == Counter([event_1_1, event_2_2])

    def test_this_month_filter(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        event = Event.objects.create(
            animal=bird, status=status, date=today(), entered_by=user
        )
        assert Counter(Event.objects.in_month()) == Counter([event])

    def test_specific_month_filter(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status = Status.objects.get(name="note")
        user = models.get_sentinel_user()
        month = datetime.date(2024, 4, 1)
        Event.objects.create(
            animal=bird, status=status, date=datetime.date(2024, 3, 1), entered_by=user
        )
        event_2 = Event.objects.create(
            animal=bird, status=status, date=month, entered_by=user
        )
        Event.objects.create(
            animal=bird, status=status, date=datetime.date(2024, 5, 1), entered_by=user
        )
        assert Counter(Event.objects.in_month(month)) == Counter([event_2])

    def test_event_counts(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        user = models.get_sentinel_user()
        status_1 = Status.objects.get(name="note")
        _event = Event.objects.create(
            animal=bird, status=status_1, date=today(), entered_by=user
        )
        _event = Event.objects.create(
            animal=bird, status=status_1, date=today(), entered_by=user
        )
        status_2 = Status.objects.get(name="moved")
        _event = Event.objects.create(
            animal=bird, status=status_2, date=today(), entered_by=user
        )
        counts = {
            item["status__name"]: item["count"]
            for item in Event.objects.in_month().count_by_status()
        }
        assert counts == {"note": 2, "moved": 1}


class TestPairingModel:
    @pytest.fixture(autouse=True)
    def setup_data(self, starter_kit):
        species = Species.objects.get(pk=1)
        self.sire = Animal.objects.create(species=species, sex=Animal.Sex.MALE)
        self.dam = Animal.objects.create(species=species, sex=Animal.Sex.FEMALE)

    def test_create_pairing_with_events(self):
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        date = today()
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=date,
            purpose="testing",
            entered_by=user,
            location=location,
        )
        assert pairing.active()
        sire_events = self.sire.event_set.all()
        assert sire_events.count() == 1
        assert sire_events.first().date == date
        dam_events = self.dam.event_set.all()
        assert dam_events.count() == 1
        assert dam_events.first().date == date

    def test_create_pairing_with_invalid_sexes(self):
        pairing = Pairing(
            sire=self.dam,
            dam=self.sire,
            began_on=today(),
        )
        with pytest.raises(ValidationError):
            pairing.full_clean()

    def test_create_pairing_with_invalid_dates(self):
        with pytest.raises(IntegrityError):
            Pairing.objects.create(
                sire=self.sire,
                dam=self.dam,
                began_on=today(),
                ended_on=today() - dt_days(5),
            )

    def test_pairing_active_on_date(self):
        # A pairing is active from began_on (inclusive) until ended_on
        # (exclusive), or indefinitely if it has no ended_on. The date logic is
        # a little different from some of the other statuses. Each date is
        # checked with both Pairing.active() and the queryset filter
        # Pairing.objects.active(), which implement the rule separately.
        pairing_began_on = today() - dt_days(10)
        # a date after the start, checked while the pairing is still open
        date_after_start = pairing_began_on + dt_days(5)
        # the date the pairing is closed on, partway through the test
        pairing_ended_on = today() - dt_days(2)

        # first, an open pairing (no ended_on)
        pairing = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=pairing_began_on
        )
        assert not pairing.active(on_date=pairing_began_on - dt_days(1)), (
            "unclosed pairing is inactive before it began"
        )
        assert pairing not in Pairing.objects.active(
            on_date=pairing_began_on - dt_days(1)
        ), "unclosed pairing is inactive before it began"
        assert pairing.active(on_date=pairing_began_on), (
            "unclosed pairing is active on the day it began"
        )
        assert pairing in Pairing.objects.active(on_date=pairing_began_on), (
            "unclosed pairing is active on the day it began"
        )
        assert pairing.active(on_date=date_after_start), (
            "unclosed pairing is active after it began"
        )
        assert pairing in Pairing.objects.active(on_date=date_after_start), (
            "unclosed pairing is active after it began"
        )

        # then close the pairing and check the same dates plus the end date
        pairing.ended_on = pairing_ended_on
        pairing.save()
        assert not pairing.active(on_date=pairing_began_on - dt_days(1)), (
            "closed pairing is inactive before it began"
        )
        assert pairing not in Pairing.objects.active(
            on_date=pairing_began_on - dt_days(1)
        ), "closed pairing is inactive before it began"
        assert pairing.active(on_date=pairing_began_on), (
            "closed pairing is active on the day it began"
        )
        assert pairing in Pairing.objects.active(on_date=pairing_began_on), (
            "closed pairing is active on the day it began"
        )
        # TODO: check that the closed pairing is active on a date between
        # began_on and ended_on (e.g. date_after_start)
        assert not pairing.active(on_date=pairing_ended_on), (
            "closed pairing is inactive on the day it ended"
        )
        assert pairing not in Pairing.objects.active(on_date=pairing_ended_on), (
            "closed pairing is inactive on the day it ended"
        )
        assert not pairing.active(), "closed pairing is inactive after it ended"
        assert pairing not in Pairing.objects.active(), (
            "closed pairing is inactive after it ended"
        )

    def test_pairing_active_between_dates(self):
        pairing_began_on = today() - dt_days(10)
        pairing_ended_on = today() - dt_days(2)
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=pairing_began_on,
            ended_on=pairing_ended_on,
        )
        active_before = Pairing.objects.active_between(
            pairing_began_on - dt_days(10),
            pairing_began_on - dt_days(1),
        )
        assert active_before.count() == 0, (
            "pairing should not be active in a window before the pairing began"
        )
        active_around_start = Pairing.objects.active_between(
            pairing_began_on - dt_days(2),
            pairing_began_on + dt_days(2),
        )
        assert pairing in active_around_start, (
            "pairing should be active in a window that includes began_on"
        )
        active_within_pairing = Pairing.objects.active_between(
            pairing_began_on + dt_days(2),
            pairing_ended_on - dt_days(2),
        )
        assert pairing in active_within_pairing, (
            "pairing should be active in a window between began_on and ended_on"
        )
        active_around_end = Pairing.objects.active_between(
            pairing_ended_on - dt_days(2),
            pairing_ended_on + dt_days(2),
        )
        assert pairing in active_around_end, (
            "pairing should be active in a window between began_on and ended_on"
        )
        active_after_end = Pairing.objects.active_between(
            pairing_ended_on + dt_days(2),
            pairing_ended_on + dt_days(4),
        )
        assert active_after_end.count() == 0, (
            "pairing should be not be active in a window after ended_on"
        )

    def test_bird_pairing_lists(self):
        pairing_1 = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(100),
            ended_on=today() - dt_days(70),
        )
        other_bird = Animal.objects.create(
            species=Species.objects.get(pk=1), sex=Animal.Sex.FEMALE
        )
        pairing_2 = Pairing.objects.create(
            sire=self.sire,
            dam=other_bird,
            began_on=today() - dt_days(50),
            ended_on=today() - dt_days(20),
        )
        pairing_3 = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=today()
        )
        assert not pairing_1.active()
        assert not pairing_2.active()
        assert pairing_3.active()
        assert Counter(self.sire.pairings()) == Counter(
            [pairing_1, pairing_2, pairing_3]
        )
        assert Counter(self.dam.pairings()) == Counter([pairing_1, pairing_3])
        assert Counter(pairing_1.other_pairings()) == Counter([pairing_3])
        assert pairing_2.other_pairings().count() == 0
        assert Counter(pairing_3.other_pairings()) == Counter([pairing_1])

    def test_pairing_egg_list(self):
        pairing_began_on = today() - dt_days(10)
        pairing_ended_on = today()
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=pairing_began_on,
            ended_on=pairing_ended_on,
        )
        assert pairing.eggs().count() == 0
        user = models.get_sentinel_user()
        status_laid = models.get_unborn_creation_event_type()

        egg = Animal.objects.create(species=self.sire.species)
        egg.parents.set([self.sire, self.dam])
        laid_on = pairing_began_on - dt_days(1)
        Event.objects.create(
            animal=egg, status=status_laid, date=laid_on, entered_by=user
        )
        assert pairing.eggs().count() == 0, (
            "egg laid before pairing is incorrectly associated with the pairing"
        )

        laid_on = pairing_ended_on - dt_days(4)
        egg = pairing.create_egg(date=laid_on, entered_by=user)
        assert Counter(pairing.eggs()) == Counter([egg]), (
            "egg laid during the pairing is not associated with it"
        )
        assert egg not in pairing.eggs().existing(pairing_ended_on - dt_days(5)), (
            "egg laid in pairing does not exist before it was created"
        )
        assert egg in pairing.eggs().existing(pairing_ended_on - dt_days(3)), (
            "egg laid in pairing exists after it was created"
        )

        egg = Animal.objects.create(species=self.sire.species)
        egg.parents.set([self.sire, self.dam])
        laid_on = pairing_ended_on + dt_days(1)
        Event.objects.create(
            animal=egg, status=status_laid, date=laid_on, entered_by=user
        )
        assert egg not in pairing.eggs(), (
            "egg laid after the pairing is incorrectly associated with the pairing"
        )

        # check that the annotation counts eggs correctly
        annotated_pairing = Pairing.objects.with_progeny_stats().get(pk=pairing.pk)
        assert annotated_pairing.n_eggs == pairing.eggs().count()

    def test_pairing_progeny_status(self):
        pairing_began_on = today() - dt_days(10)
        pairing_ended_on = today()
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=pairing_began_on,
            ended_on=pairing_ended_on,
        )
        assert pairing.eggs().count() == 0
        user = models.get_sentinel_user()
        laid_on = pairing_ended_on - dt_days(4)
        egg = pairing.create_egg(date=laid_on, entered_by=user)
        Event.objects.create(
            animal=egg,
            status=models.get_unborn_creation_event_type(),
            date=laid_on,
            entered_by=user,
        )
        lost_on = laid_on + dt_days(2)
        Event.objects.create(
            animal=egg,
            status=Status.objects.get(name=models.BAD_EGG_EVENT_NAME),
            date=lost_on,
            entered_by=user,
        )
        assert egg not in pairing.eggs().existing(laid_on - dt_days(1)), (
            "egg laid in pairing does not exist before it was created"
        )
        assert egg in pairing.eggs().existing(laid_on + dt_days(1)), (
            "egg laid in pairing exists after it was created"
        )
        assert egg not in pairing.eggs().existing(lost_on + dt_days(1)), (
            "egg laid in pairing does not exist after it was lost"
        )

    def test_pairing_progeny_stats(self):
        laid_status = models.get_unborn_creation_event_type()
        hatch_status = models.get_birth_event_type()
        user = models.get_sentinel_user()
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            ended_on=today(),
        )
        chick_1 = Animal.objects.create(species=self.sire.species)
        chick_1.parents.set([self.sire, self.dam])
        Event.objects.create(
            animal=chick_1,
            status=laid_status,
            date=today() - dt_days(5),
            entered_by=user,
        )
        chick_2 = Animal.objects.create(species=self.sire.species)
        chick_2.parents.set([self.sire, self.dam])
        Event.objects.create(
            animal=chick_2,
            status=laid_status,
            date=today() - dt_days(4),
            entered_by=user,
        )
        assert Counter(pairing.eggs()) == Counter([chick_1, chick_2])

        assert pairing.oldest_living_progeny_age() is None
        Event.objects.create(
            animal=chick_1,
            status=hatch_status,
            date=today() - dt_days(2),
            entered_by=user,
        )
        assert pairing.oldest_living_progeny_age() == dt_days(2)

        annotated_pairing = Pairing.objects.with_progeny_stats().get(pk=pairing.pk)
        assert annotated_pairing.n_eggs == 2
        assert annotated_pairing.n_hatched == 1  # progeny have to have hatched
        assert annotated_pairing.n_living == 1  # progeny have to have hatched

    def test_pairing_progeny_stats_exclude_other_dams(self):
        user = models.get_sentinel_user()
        other_dam = Animal.objects.create(
            species=self.sire.species, sex=Animal.Sex.FEMALE
        )
        pairing = Pairing.objects.create(
            sire=self.sire, dam=other_dam, began_on=today() - dt_days(30)
        )
        # the pairing's own progeny: an egg that has hatched
        chick = pairing.create_egg(today() - dt_days(15), entered_by=user)
        Event.objects.create(
            animal=chick,
            status=models.get_birth_event_type(),
            date=today() - dt_days(1),
            entered_by=user,
        )
        # the sire's progeny with a different dam during the same dates: an
        # older chick and an egg
        for status, days_ago in (
            (models.get_birth_event_type(), 20),
            (models.get_unborn_creation_event_type(), 2),
        ):
            Animal.objects.create_from_parents(
                sire=self.sire,
                dam=self.dam,
                date=today() - dt_days(days_ago),
                status=status,
                entered_by=user,
                location=None,
            )
        assert Counter(pairing.eggs()) == Counter([chick])
        annotated_pairing = Pairing.objects.with_progeny_stats().get(pk=pairing.pk)
        assert annotated_pairing.n_eggs == 1
        assert annotated_pairing.n_hatched == 1
        assert annotated_pairing.n_living == 1
        assert pairing.oldest_living_progeny_age() == dt_days(1)

    def test_animal_birth_pairing(self):
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            ended_on=today(),
        )
        chick_1 = make_child(self.sire, self.dam, today() - dt_days(5))
        assert chick_1.birth_pairing() == pairing

    # both ends of the pairing are inclusive, and birth_pairing() should agree
    # with Pairing.eggs()
    @pytest.mark.parametrize(
        "laid_after_start,in_pairing",
        [(-1, False), (0, True), (4, True), (8, True), (9, False)],
    )
    def test_animal_birth_pairing_dates(self, laid_after_start, in_pairing):
        began_on = today() - dt_days(10)
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=began_on,
            ended_on=began_on + dt_days(8),
        )
        egg = Animal.objects.create_from_parents(
            sire=self.sire,
            dam=self.dam,
            date=began_on + dt_days(laid_after_start),
            status=models.get_unborn_creation_event_type(),
            entered_by=models.get_sentinel_user(),
            location=None,
        )
        assert (egg in pairing.eggs()) is in_pairing
        assert egg.birth_pairing() == (pairing if in_pairing else None)

    def test_animal_birth_pairing_found_in_open_pairing(self):
        pairing = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=today() - dt_days(10)
        )
        egg = pairing.create_egg(
            pairing.began_on, entered_by=models.get_sentinel_user()
        )
        assert egg.birth_pairing() == pairing

    def test_related_events(self):
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            ended_on=today() - dt_days(5),
        )
        user = models.get_sentinel_user()
        status = Status.objects.get(name="moved")
        Event.objects.create(
            animal=self.sire,
            status=status,
            date=today() - dt_days(20),
            entered_by=user,
        )
        assert pairing.events().count() == 0

        event_during = Event.objects.create(
            animal=self.sire,
            status=status,
            date=today() - dt_days(6),
            entered_by=user,
        )
        assert Counter(pairing.events()) == Counter([event_during])

        Event.objects.create(
            animal=self.sire,
            status=status,
            date=today(),
            entered_by=user,
        )
        assert Counter(pairing.events()) == Counter([event_during])

    def test_pairing_last_location(self):
        # create pairing without a location
        pairing_began_on = today() - dt_days(10)
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=pairing_began_on,
        )
        assert pairing in Pairing.objects.active()
        assert pairing.last_location() is None, (
            "pairing without events should have no location"
        )
        assert pairing.last_location(on_date=today() - dt_days(12)) is None, (
            "pairing without events should have no location before pairing started"
        )
        annotated_pairing = Pairing.objects.with_location().get(pk=pairing.pk)
        assert annotated_pairing.last_location is None, (
            "pairing without events should have no location"
        )

        # add an event before the pairing
        user = models.get_sentinel_user()
        status = Status.objects.get(name="moved")
        location = Location.objects.get(pk=1)
        _ = Event.objects.create(
            animal=self.sire,
            status=status,
            date=pairing_began_on - dt_days(10),
            entered_by=user,
            location=location,
        )
        assert pairing.last_location() is None, (
            "events before the pairing should not affect the location"
        )
        assert pairing.last_location(on_date=pairing_began_on - dt_days(2)) is None, (
            "events before pairing should not affect location on any date"
        )
        annotated_pairing = Pairing.objects.with_location().get(pk=pairing.pk)
        assert annotated_pairing.last_location is None, (
            "events before the pairing began should not affect last_location"
        )

        # create an event during the pairing
        event_1 = Event.objects.create(
            animal=self.sire,
            status=status,
            date=today() - dt_days(6),
            entered_by=user,
            location=location,
        )
        assert pairing.last_location() == location, (
            "pairing location should be the location of the most recent event"
        )
        assert pairing.last_location(on_date=pairing_began_on) is None, (
            "pairing location should not include events before the specified date"
        )
        annotated_pairing = Pairing.objects.with_location().get(pk=pairing.pk)
        assert annotated_pairing.last_location == location.id, (
            "pairing location should be the location of the most recent event"
        )

        # create a move event during the pairing - this time for the dam
        location_2 = Location.objects.get(pk=2)
        _ = Event.objects.create(
            animal=self.dam,
            status=status,
            date=today() - dt_days(4),
            entered_by=user,
            location=location_2,
        )
        assert pairing.last_location() == location_2, (
            "pairing location should be the location of the most recent event"
        )
        assert pairing.last_location(on_date=event_1.date) == event_1.location, (
            "pairing location on date should not include events before the specified date"
        )
        annotated_pairing = Pairing.objects.with_location().get(pk=pairing.pk)
        assert annotated_pairing.last_location == location_2.id, (
            "pairing location should be the location of the most recent event"
        )

    def test_pairing_last_location_on_date(self):
        # very similar to previous test but create all the events first and then
        # do the tests
        pairing_began_on = today() - dt_days(10)
        pairing_ended_on = today() - dt_days(3)
        user = models.get_sentinel_user()
        location_1 = Location.objects.get(pk=1)
        location_2 = Location.objects.get(pk=2)
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=pairing_began_on,
            purpose="testing",
            entered_by=user,
            location=location_2,
        )
        pairing.close(ended_on=pairing_ended_on, entered_by=user, location=location_1)
        _ = Event.objects.create(
            animal=self.dam,
            status=Status.objects.get(name="moved"),
            date=today(),
            entered_by=user,
            location=location_2,
        )
        assert pairing.last_location(on_date=pairing_began_on - dt_days(1)) is None, (
            "pairing location before pairing began should be None"
        )
        assert pairing.last_location(on_date=pairing_began_on) == location_2, (
            "pairing location after pairing began should be last location of sire or dam"
        )
        # the move to location_1 when the pairing was closed is on ended_on,
        # which is excluded
        assert pairing.last_location(on_date=pairing_ended_on) == location_2, (
            "pairing location when pairing ended should be last location before it ended"
        )
        assert (
            pairing.last_location(on_date=pairing_ended_on + datetime.timedelta(1))
            == location_2
        ), (
            "pairing location after pairing ended should be last location before it ended"
        )

    def test_closed_pairing_last_location_ignores_later_events(self):
        user = models.get_sentinel_user()
        nest = Location.objects.get(pk=2)
        aviary = Location.objects.get(pk=1)
        other_nest = Location.objects.create(name="Nest 2", nest=True)
        pairing = Pairing.objects.create_with_events(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
            purpose="testing",
            entered_by=user,
            location=nest,
        )
        # closing moves the birds to the aviary, and later the sire moves to
        # another nest
        pairing.close(today() - dt_days(5), entered_by=user, location=aviary)
        Event.objects.create(
            animal=self.sire,
            status=Status.objects.get(name="moved"),
            date=today(),
            entered_by=user,
            location=other_nest,
        )
        assert pairing.last_location() == nest, (
            "closed pairing should report where it was, not where the birds went"
        )
        assert pairing.last_location(on_date=today()) == nest, (
            "events on or after the day the pairing ended should not count"
        )
        assert pairing.last_location(on_date=today() - dt_days(7)) == nest, (
            "dates during the pairing should still use events up to that date"
        )

    def test_pairing_close_with_location(self):
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
        )
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        date = today()
        pairing.close(
            ended_on=date,
            entered_by=user,
            location=location,
            comment="test comment",
        )
        assert not pairing.active()
        sire_events = self.sire.event_set.all()
        # one event because we didn't supply a location on creation
        assert sire_events.count() == 1, (
            "sire should have one event from closing the pairing"
        )
        assert sire_events.first().date == date, (
            "sire's event date should be the date when the pairing closed"
        )
        assert pairing.last_location() is None, (
            "moves made when the pairing was closed are not part of its location"
        )
        dam_events = self.dam.event_set.all()
        assert dam_events.count() == 1, (
            "dam should have one event from closing the pairing"
        )
        assert dam_events.first().date == date, (
            "dam's event date should be the date when the pairing closed"
        )
        with pytest.raises(ValueError):
            pairing.close(
                ended_on=date,
                entered_by=user,
                location=location,
            )

    def test_pairing_close_without_location(self):
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
        )
        user = models.get_sentinel_user()
        date = today()
        pairing.close(
            ended_on=date,
            entered_by=user,
        )
        assert not pairing.active()
        sire_events = self.sire.event_set.all()
        assert sire_events.count() == 0, (
            "sire should not have any events after closing without a location"
        )
        dam_events = self.dam.event_set.all()
        assert dam_events.count() == 0, (
            "dam should not have any events after closing pairing without a location"
        )
        with pytest.raises(ValueError):
            pairing.close(
                ended_on=date,
                entered_by=user,
            )

    def test_close_pairing_removes_eggs(self):
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
        )
        user = models.get_sentinel_user()
        _egg = pairing.create_egg(date=today() - dt_days(1), entered_by=user)
        pairing.close(ended_on=today(), entered_by=user, remove_unhatched=True)
        eggs = pairing.eggs().existing()
        assert eggs.count() == 0

    def test_close_pairing_default_does_not_remove_eggs(self):
        pairing = Pairing.objects.create(
            sire=self.sire,
            dam=self.dam,
            began_on=today() - dt_days(10),
        )
        user = models.get_sentinel_user()
        egg = pairing.create_egg(date=today() - dt_days(1), entered_by=user)
        pairing.close(ended_on=today(), entered_by=user)
        eggs = pairing.eggs().existing()
        assert egg in eggs

    def test_can_close_pairing_that_has_not_begun(self):
        # whether the pairing is closed doesn't depend on today's date
        pairing = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=today() + dt_days(3)
        )
        pairing.close(today() + dt_days(5), entered_by=models.get_sentinel_user())
        pairing.refresh_from_db()
        assert pairing.ended_on == today() + dt_days(5)

    def test_cannot_close_pairing_with_future_end_twice(self):
        user = models.get_sentinel_user()
        location = Location.objects.get(pk=1)
        pairing = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=today() - dt_days(10)
        )
        pairing.close(today() + dt_days(5), entered_by=user, location=location)
        # still active until the end date, but already closed
        assert pairing.active()
        with pytest.raises(ValueError, match="already closed"):
            pairing.close(today() + dt_days(7), entered_by=user, location=location)
        pairing.refresh_from_db()
        assert pairing.ended_on == today() + dt_days(5)
        assert self.sire.event_set.count() == 1

    @pytest.mark.parametrize("ended_after_start", [0, -1])
    def test_cannot_close_pairing_before_it_began(self, ended_after_start):
        began_on = today() - dt_days(10)
        pairing = Pairing.objects.create(
            sire=self.sire, dam=self.dam, began_on=began_on
        )
        with pytest.raises(ValueError, match="Ending date must be after beginning"):
            pairing.close(
                began_on + dt_days(ended_after_start),
                entered_by=models.get_sentinel_user(),
                location=Location.objects.get(pk=1),
                comment="too early",
            )
        # neither the object nor the database is changed, and no events added
        assert pairing.ended_on is None
        assert pairing.comment == ""
        pairing.refresh_from_db()
        assert pairing.ended_on is None
        assert self.sire.event_set.count() == 0


@pytest.mark.usefixtures("starter_kit")
class TestLocationModel:
    def test_location_birds(self):
        location = Location.objects.get(pk=2)
        assert not location.birds().exists()
        species = Species.objects.get(pk=1)
        user = models.get_sentinel_user()
        bird = Animal.objects.create_with_event(
            species,
            date=today(),
            status=models.get_birth_event_type(),
            entered_by=user,
            location=location,
        )
        assert Counter(location.birds()) == Counter([bird])

    def test_location_birds_on_date(self):
        location_1 = Location.objects.get(pk=2)
        location_2 = Location.objects.get(pk=1)
        assert not location_1.birds().exists(), (
            "no birds should exist in location at start of test"
        )
        assert not location_2.birds().exists(), (
            "no birds should exist in location at start of test"
        )

        species = Species.objects.get(pk=1)
        user = models.get_sentinel_user()
        status = Status.objects.get(name="moved")
        last_week = today() - dt_days(7)
        # bird starts in location 1 one week ago
        bird = Animal.objects.create_with_event(
            species,
            date=last_week,
            status=models.get_birth_event_type(),
            entered_by=user,
            location=location_1,
        )
        # bird moves to location 2 yesterday
        yesterday = today() - dt_days(1)
        _event = Event.objects.create(
            animal=bird,
            date=yesterday,
            status=status,
            entered_by=user,
            location=location_2,
        )

        assert not location_1.birds().exists(), "bird should not be in location 1 today"
        assert Counter(location_2.birds()) == Counter([bird]), (
            "bird should be in location 2 today"
        )
        assert not location_1.birds(on_date=yesterday).exists(), (
            "bird should not be in location 1 yesterday"
        )
        assert Counter(location_2.birds(on_date=yesterday)) == Counter([bird]), (
            "bird should be in location 2 yesterday"
        )
        assert Counter(location_1.birds(on_date=last_week)) == Counter([bird]), (
            "bird should be in location 1 last week"
        )
        assert not location_2.birds(on_date=last_week).exists(), (
            "bird should not be in location 2 last week"
        )

    def test_location_birds_on_date_with_events(self):
        location_1 = Location.objects.get(pk=2)
        assert not location_1.birds().exists(), (
            "no birds should exist in location at start of test"
        )
        species = Species.objects.get(pk=1)
        user = models.get_sentinel_user()
        last_week = today() - dt_days(7)
        # bird starts in location 1 as an egg
        bird = Animal.objects.create_with_event(
            species,
            date=last_week,
            status=models.get_unborn_creation_event_type(),
            entered_by=user,
            location=location_1,
        )
        # then it hatches yesterday
        yesterday = today() - dt_days(1)
        _event = Event.objects.create(
            animal=bird,
            date=yesterday,
            status=models.get_birth_event_type(),
            entered_by=user,
            location=location_1,
        )
        assert location_1.birds().exists(), "bird should be in location 1 today"
        assert location_1.birds(yesterday).exists(), (
            "bird should be in location 1 yesterday"
        )
        assert location_1.birds(last_week).exists(), (
            "bird should be in location 1 one week ago"
        )
        # check that age group calculations still work as expected
        lh = location_1.birds(last_week).first().history
        assert lh.age_group(last_week) is None, (
            "bird age group should be None after laid event"
        )
        lh = location_1.birds(yesterday).first().history
        assert lh.age_group(yesterday) == "hatchling", (
            "bird age group should be 'hatchling' after hatch event"
        )
        lh = location_1.birds().first().history
        assert lh.age_group() == "hatchling", (
            "bird age group should be 'hatchling' on today"
        )


@pytest.mark.usefixtures("starter_kit")
class TestMeasurementModel:
    def test_no_duplicate_measurements(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status_1 = Status.objects.get(name="transferred in")
        user = models.get_sentinel_user()
        event_1 = Event.objects.create(
            animal=bird, status=status_1, date=today(), entered_by=user
        )
        measure_1 = Measure.objects.get(name="weight")
        # succeed
        _ = Measurement.objects.create(type=measure_1, event=event_1, value=10.0)
        with pytest.raises(IntegrityError):
            _ = Measurement.objects.create(type=measure_1, event=event_1, value=12.0)

    def test_add_measurements(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        measure_1 = Measure.objects.get(name="weight")
        measure_2 = Measure.objects.create(
            name="length", unit_sym="cm", unit_full="centimeter"
        )
        measurements = [(measure_1, 10.0), (measure_2, 15.3)]
        event = bird.add_measurements(
            measurements,
            today(),
            entered_by=models.get_sentinel_user(),
        )
        assert event.measurements.count() == len(measurements)
        assert Measurement.objects.filter(event__animal=bird).count() == len(
            measurements
        )

    def test_event_measures(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status = Status.objects.get(name="note")
        measure_1 = Measure.objects.get(name="weight")
        measure_2 = Measure.objects.create(
            name="length", unit_sym="cm", unit_full="centimeter"
        )
        user = models.get_sentinel_user()
        event = Event.objects.create(
            animal=bird, status=status, date=today() - dt_days(10), entered_by=user
        )
        measures = event.measures()
        assert measures.count() == 2
        assert all(measure.measurement_value is None for measure in measures)

        measurement = Measurement.objects.create(
            type=measure_1, event=event, value=15.0
        )
        assert (
            event.measures().get(id=measure_1.id).measurement_value == measurement.value
        )
        assert event.measures().get(id=measure_2.id).measurement_value is None

    def test_latest_measurement(self):
        species = Species.objects.get(pk=1)
        bird = Animal.objects.create(species=species)
        status_1 = Status.objects.get(name="transferred in")
        status_2 = Status.objects.get(name="note")
        measure_1 = Measure.objects.get(name="weight")
        measure_2 = Measure.objects.create(
            name="length", unit_sym="cm", unit_full="centimeter"
        )
        user = models.get_sentinel_user()
        event_1 = Event.objects.create(
            animal=bird, status=status_1, date=today() - dt_days(10), entered_by=user
        )
        event_2 = Event.objects.create(
            animal=bird, status=status_2, date=today(), entered_by=user
        )

        assert Counter(bird.measurements()) == Counter([]), (
            "measurement list: no measurements, today"
        )

        measurement_1_1 = Measurement.objects.create(
            type=measure_1, event=event_1, value=15.0
        )
        assert Counter(bird.measurements()) == Counter([measurement_1_1]), (
            "measurement list: one measure, one date, today"
        )

        measurement_2_2 = Measurement.objects.create(
            type=measure_2, event=event_2, value=10.3
        )

        assert Counter(bird.measurements()) == Counter(
            [measurement_1_1, measurement_2_2]
        ), "measurement list: two measures, different dates, today"

        measurement_2_1 = Measurement.objects.create(
            type=measure_2, event=event_1, value=10.2
        )
        assert Counter(bird.measurements()) == Counter(
            [measurement_1_1, measurement_2_2]
        ), "measurement list: two measures, two dates, one repeated, today"
        assert Counter(bird.measurements(on_date=event_1.date)) == Counter(
            [measurement_1_1, measurement_2_1]
        ), (
            "measurement list: two measures, two dates, one repeated, as of earlier event"
        )

        assert Counter(bird.measurements(on_date=event_1.date - dt_days(1))) == Counter(
            []
        ), (
            "measurement list, two measures, two dates, one repeated, as of before any measurements"
        )


@pytest.mark.django_db
class TestStatusModel:
    def test_add_remove_constraint(self):
        Status.objects.create(name="note", adds=None, removes=None)
        Status.objects.create(name="laid", adds=Status.AdditionType.EGG)
        Status.objects.create(name="died", removes=Status.RemovalType.EXPECTED)
        with pytest.raises(IntegrityError):
            Status.objects.create(
                name="bad",
                adds=Status.AdditionType.EGG,
                removes=Status.RemovalType.EXPECTED,
            )
