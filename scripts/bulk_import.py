# -*- mode: python -*-
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2014-2026 C Daniel Meliza and contributors

import json

import requests as rq  # ty: ignore[import-not-found]

if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("endpoint", help="URL to POST records to")
    p.add_argument("records", help="file with records as JSON array")

    args = p.parse_args()

    data = json.load(open(args.records))
    for record in data:
        print(record)
        r = rq.post(args.endpoint, json=record)
        print(r.status_code)
