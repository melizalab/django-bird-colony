# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

import pytest
from django.core.management import call_command


@pytest.fixture
def starter_kit(db):
    """Load the starter kit fixture (species, statuses, locations, etc)"""
    call_command("loaddata", "bird_colony_starter_kit", verbosity=0)
