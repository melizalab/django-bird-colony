# Changelog

All notable changes to this project are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates come
from the release tag, or from the version-bump commit for releases that were
never tagged (most releases before 0.13). Numbers like #57 refer to issues on
GitHub.

## [0.15.1] - unreleased

### Changed

- The new pairing and end pairing forms don't accept dates after today. The
  admin is not restricted.

### Fixed

- Animals with events can be deleted again, including from the admin.
- Recomputing the inbreeding coefficient of a dead animal with no hatched
  children keeps its value instead of storing -1.
- A pairing's egg, hatched, and living counts and oldest progeny age only count
  offspring of its sire and dam.
- The breeding report shows where a pairing that ended during the report was
  located, not where its birds moved afterwards. `Pairing.last_location()`
  ignores events on or after the day the pairing ended.
- Eggs laid on the first or last day of a pairing have it as their birth
  pairing.
- A pairing that starts in the future can be closed, and one closed with a
  future end date can't be closed again. An end date that isn't after the start
  is refused before anything is saved.
- The new pairing form refuses a start date before the end of one of the sire's
  or dam's earlier pairings.
- The new pairing, new animal, new band, and nest check forms show errors for
  missing or invalid values instead of failing with a server error.
- Band number 0 counts as a band.
- The tag form's date defaults to today in the colony's time zone, not in UTC.
- The event form shows errors for an invalid event or measurement instead of
  failing or discarding the measurement. Nothing is saved until the event and
  its measurements are all valid.

### Security

- Editing an event requires logging in.

## [0.15.0] - 2026-10-18

### Breaking changes

- Requires Python 3.11+, Django 5.2+, and Django REST framework 3.18+. Python
  3.10 and Django 4.2 are no longer supported. Upper version bounds were added
  for django (<7), djangorestframework (<4), django-filter (<27), and
  djangorestframework-link-header-pagination (<0.2).

### Added

- Support for Django 6.1.
- Band colors have a `kind`: `available`, `historical`, or `external`. Only
  available colors are offered when adding or banding a bird.
- The admin lists and filters band colors by kind, and animals by the date they
  were created.

### Changed

- `django.contrib.postgres` is no longer imported, so psycopg is only needed
  with PostgreSQL. The queries that used PostgreSQL-only features now work on
  any database; results on PostgreSQL are unchanged.
- Migrations 0005, 0006, 0017, 0018, and 0024 were updated to work with
  Django 6. Migration 0039 records `through_fields` on `Animal.parents`; it
  doesn't change the database.

### Fixed

- Birds that arrive or hatch after the server starts are offered as sire and
  dam in the new pairing and new animal forms without a restart (#97).

### Deployment notes

- **After migrating, every existing band color is marked available.** Mark
  colors you no longer use as historical or external in the admin.

## [0.14.1] - 2026-02-18

### Fixed

- The tag form shows the actual current date.

## [0.14.0] - 2025-10-13

### Added

- Tags: animals can carry tags, with views and forms for editing them and an
  "untagged" row in the tag list.
- A kinship view (#71). `update_life_history` can update all animals.
- Totals on the location lists (#63) and the room on the active pairing list.
- Autocomplete in some admin views.

### Changed

- The `created` fields on animals, events, measurements, and pairings were
  renamed `created_at`. Scripts that read `created` need to be updated.

### Removed

- The `reserved_by` field on animals (#64).

### Fixed

- A duplicated line in the README setup instructions (#65).

## [0.13.7] - 2025-07-02

### Changed

- The pedigree update command was merged into `update_life_history`.

### Removed

- `update_pedigree`.

### Fixed

- Small fixes to forms and pedigree output.

## [0.13.6] - 2025-06-27

### Changed

- Only active locations are listed in forms.

## [0.13.5] - 2025-06-27

### Fixed

- An error in `tabulate_pairs` that affected the breeding check.

## [0.13.4] - 2025-06-27

### Fixed

- The migration for location names was missing from 0.13.3.

## [0.13.3] - 2025-06-27

### Changed

- Locations can share a name if they are in different rooms.
- The location admin is more useful.

## [0.13.2] - 2025-06-26

### Changed

- Lost eggs are recorded with a status named "bad egg" (infertile egg
  discarded) instead of "lost", and the starter kit was updated.

### Deployment notes

- **Existing databases need a status named "bad egg"** for the breeding check
  to record lost eggs.

## [0.13.1] - 2025-06-26

### Changed

- Requires numpy 1.26+ instead of 2.0+.

## [0.13.0] - 2025-06-26

### Added

- Cached life history for each animal (laid, born, acquired, and died dates,
  last location, and inbreeding coefficient). It is kept up to date when events
  change, and `manage.py update_life_history` refreshes it. Views and filters
  use it to speed up queries (#59).
- Inbreeding coefficients and kinship, shown in the pairing views and in the
  pedigree API, which also reports breeding outcomes and the last pairing. The
  pedigree can be fetched all at once for R. Adds a dependency on numpy.
- Rooms: a `Room` model, and locations have a room and an active flag (#58).
- Lost progeny counts and family history in the animal view.

### Changed

- Status `adds` and `removes` changed from booleans to typed choices, and
  laying an egg is a type of addition (#57, #62). The migrations convert
  existing data.
- Constraints and indexes on statuses and parents.
- Supports Django 5.2.

## [0.12.1] - 2024-12-18

### Added

- `manage.py migrate_measurements` creates measurements from measurement values
  written in event descriptions.

### Fixed

- Pagination (#54).

## 0.12.0 - 2024-12-17

### Added

- Measurements: measures and measurement values attached to events, with list
  views, the most recent values on the animal page, an inline in the event
  admin, and add/edit/remove in the event entry form.
- The event entry form can edit existing events.
- A form to add an egg to a pairing (#45) and a pairing event view (#37).
- The API can create and update events (#53).

## 0.11.8 - 2024-12-08

### Changed

- Inactive pairs can be used in the nest check (#46), and the active pair list
  is ordered (#51).
- Supports Django 5. Requires Python 3.10+ and adds django-widget-tweaks as a
  dependency.

## 0.11.7 - 2024-08-29

### Changed

- Breeding check form errors are printed to the console.

## 0.11.6 - 2024-08-17

### Changed

- The breeding check form validates parent fields.

### Removed

- The old nest check code, which no longer worked with the colony's setup.

## 0.11.5 - 2024-08-13

### Fixed

- Pagination on filtered views (#48).

## 0.11.4 - 2024-06-28

### Fixed

- Pagination links include query parameters (#47).

## 0.11.3 - 2024-06-16

### Changed

- Closed pairings are omitted from the breeding check form (#42).

## 0.11.2 - 2024-06-15

### Fixed

- An incorrect version specification in `setup.cfg`.

## 0.11.1 - 2024-06-15

### Changed

- Dam and sire choices are sorted by color and number (#41).
- Adds django-fullurl as a dependency.

### Fixed

- An incorrectly named field in the close pairing form (#40).

## 0.11.0 - 2024-06-14

### Added

- A pairing-based breeding report and breeding check form, with egg creation
  on pairings.
- Location views, a location description field, user views (#39), bird counts
  in the summary view (#30), and the day of the week in nest reports (#22).

### Changed

- Faster views: reworked age calculations, fewer queries, optimized API
  queries, and new indexes on events.
- Form URLs that were only reachable from an animal were removed from the top
  level.
- Pairing dates are checked by a database constraint and pairing sexes are
  validated. The `began` and `ended` fields on pairings were renamed
  `began_on` and `ended_on`.
- Animal sex is an enum.

### Fixed

- Living children count in the genealogy (#33), `tabulate_locations` (#34),
  progeny statistics, child sorting, and the event summary near the end of the
  month.

## 0.10.12 - 2024-01-23

### Added

- A related lookup in the event manager.

## 0.10.11 - 2023-06-14

Includes 0.10.9 and 0.10.10.

### Changed

- The declared license is BSD.

### Fixed

- An error when a bird has no events with a location.

## 0.10.8 - 2023-01-24

### Changed

- Supports Django 4.0.

## 0.10.7 - 2022-08-02

### Added

- A form to create reservations, and a way to clear them.
- A uuid field in the search form.

### Changed

- The pedigree uses names instead of uuids.

## 0.10.6 - 2022-07-05

### Changed

- The event list shows age, who entered the event, and an edit link.

## 0.10.5 - 2022-04-05

### Added

- An ancestors view, combined with descendants as the genealogy view.

## 0.10.4 - 2022-04-04

### Added

- A descendants view.

## 0.10.3 - 2022-04-04

### Added

- A form to update an animal's sex (#27).

## 0.10.2 - 2022-04-03

### Changed

- The pairing list shows location.

### Fixed

- Pairing list filtering.

## 0.10.1 - 2022-04-02

### Fixed

- A bug in the new pairing form.

## 0.10.0 - 2022-04-02

### Added

- Forms to create and end pairings, which create move events.
- The animal view lists pairings and the pairing view lists events.
- The oldest living progeny in the pairing list (#26).

### Fixed

- The total children count (#24).

## 0.9.3 - 2022-03-30

### Added

- Pairings are stored in the database, with general views for them.

## 0.9.2 - 2021-12-10

### Changed

- Supports Django 3.2.

## 0.9.1 - 2021-08-18

### Added

- A children endpoint in the API.

## [0.9.0] - 2021-04-06

### Changed

- Supports Django 3.0. Requires Python 3.6+, djangorestframework 3.12.4, and
  django-filter 2.4.0.

### Removed

- Python 2 support.

## [0.8.2] - 2020-01-27

### Fixed

- The latest-event manager retrieves the most recently created event (#21).

## [0.8.1] - 2020-01-20

### Added

- Nest check forms with a confirmation page that creates new animals and
  events, a nest check log, and a comment field. Eggs can be removed in the
  nest check (#18).

### Fixed

- Birds with only removal events are dead (#17), and sort order is consistent
  across forms (#19).

## [0.8.0] - 2020-01-13

### Added

- Eggs: species have an incubation period and eggs get an expected hatch date.
- A location summary report and a nest report.
- Animals can be classified into age groups as of a given date.
- Locations have a nest flag. A view lists animals by location.
- An edit link in the animal event list (#15).

### Removed

- The age group maximum days field.

## [0.7.8] - 2019-07-29

### Added

- A link to add a clutch from the animal view.

### Changed

- The animal view shows only the 10 most recent events.

## 0.7.7 - 2019-07-19

### Added

- An info endpoint in the API.

## 0.7.6 - 2019-07-03

### Added

- Plumage: a `Plumage` model on animals, with views, forms, and filters.

## [0.7.5] - 2019-06-15

### Added

- Sex in the pedigree, and R code for processing the pedigree.

## [0.7.4] - 2019-06-12

### Added

- A search form on the main page. Sex can be set at banding (#13).

### Changed

- The pedigree has a simplified serializer and can be restricted to living
  leaves and stems (the default).

## 0.7.3 - 2019-02-27

### Added

- Search forms for animals, events, and samples.

## 0.7.2 - 2019-02-05

### Changed

- Forms only offer active users.
- The date on a sample can be blank.

### Fixed

- Pagination keeps query parameters (#12).

## 0.7.1 - 2019-01-29

### Fixed

- A URL, and a missing template.

## 0.7.0 - 2019-01-25

### Added

- Samples: sample types, sample locations, and samples (which can derive from
  other samples), with views.
- A form to assign a band to an existing bird, and sex on the new bird form.
- Animals and samples have an `attributes` JSON field.
- A new starter kit fixture.

### Changed

- Bands must be unique.

### Removed

- The status `category` field.

## 0.6.0 - 2019-01-19

### Changed

- Statuses are marked with `adds` and `removes` flags instead of a count, and
  whether an animal is alive is calculated differently (#9, #10).
- Forms only list living birds (#11), and `last_location` returns the last
  non-null location.
- Supports Django 2.x. Started a by-location view.

## 0.5.7 - 2018-03-23

### Changed

- The admin allows birds to have no parents (#8).

## 0.5.6 - 2017-10-27

### Fixed

- A field name error in `/api/animals`.

## 0.5.5 - 2017-08-08

### Removed

- A broken migration.

## [0.5.4] - 2017-07-28

Includes 0.5.3.

### Changed

- The API returns sire and dam instead of a list of parents, and age at death.
- Faster alive calculation.

### Fixed

- The living filter in API queries.

## [0.5.2] - 2017-06-29

### Added

- API filters for parent and child.

## [0.5.1] - 2017-06-23

### Removed

- The unused `DataCollection` and `DataType` models.

## 0.5.0 - 2017-06-23

### Added

- A form for entering events (#6).
- API filtering (#3) and documentation.
- The last location of an animal is shown.

### Changed

- URLs and templates were reorganized. Migrations were squashed into a new
  initial migration.

### Removed

- The `Recording` model.

### Fixed

- Event list pagination.

## 0.4.1 - 2017-06-21

### Fixed

- Search for events and animals.

## 0.4.0 - 2016-11-13

### Breaking changes

- The primary key for animal records is the animal's uuid. To migrate, export
  data as JSON under the 0.3.999 release and import it under 0.4.0.

[0.15.1]: https://github.com/melizalab/django-bird-colony/compare/v0.15.0...HEAD
[0.15.0]: https://github.com/melizalab/django-bird-colony/compare/v0.14.1...v0.15.0
[0.14.1]: https://github.com/melizalab/django-bird-colony/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/melizalab/django-bird-colony/compare/v0.13.7...v0.14.0
[0.13.7]: https://github.com/melizalab/django-bird-colony/compare/v0.13.6...v0.13.7
[0.13.6]: https://github.com/melizalab/django-bird-colony/compare/v0.13.5...v0.13.6
[0.13.5]: https://github.com/melizalab/django-bird-colony/compare/v0.13.4...v0.13.5
[0.13.4]: https://github.com/melizalab/django-bird-colony/compare/v0.13.3...v0.13.4
[0.13.3]: https://github.com/melizalab/django-bird-colony/compare/v0.13.2...v0.13.3
[0.13.2]: https://github.com/melizalab/django-bird-colony/compare/v0.13.1...v0.13.2
[0.13.1]: https://github.com/melizalab/django-bird-colony/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/melizalab/django-bird-colony/compare/v0.12.1...v0.13.0
[0.12.1]: https://github.com/melizalab/django-bird-colony/compare/v0.12.0...v0.12.1
[0.9.0]: https://github.com/melizalab/django-bird-colony/compare/v0.8.2...v0.9.0
[0.8.2]: https://github.com/melizalab/django-bird-colony/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/melizalab/django-bird-colony/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/melizalab/django-bird-colony/compare/v0.7.8...v0.8.0
[0.7.8]: https://github.com/melizalab/django-bird-colony/compare/v0.7.7...v0.7.8
[0.7.5]: https://github.com/melizalab/django-bird-colony/compare/v0.7.4...v0.7.5
[0.7.4]: https://github.com/melizalab/django-bird-colony/compare/v0.7.3...v0.7.4
[0.5.4]: https://github.com/melizalab/django-bird-colony/compare/0.5.2...0.5.4
[0.5.2]: https://github.com/melizalab/django-bird-colony/compare/0.5.1...0.5.2
[0.5.1]: https://github.com/melizalab/django-bird-colony/compare/0.5.0...0.5.1
