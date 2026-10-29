# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

import pytest
from django.core.management import call_command


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "review(reason): the test may not check what it claims to; needs review",
    )
    config.addinivalue_line(
        "markers",
        "pinned_bug(reason): asserts current behavior that is believed to be a bug",
    )


@pytest.fixture
def starter_kit(db):
    """Load the starter kit fixture (species, statuses, locations, etc)"""
    call_command("loaddata", "bird_colony_starter_kit", verbosity=0)
