#!/usr/bin/env python3
"""Probe the two approved Q-Net HTTPS API families without credentials."""

from __future__ import annotations

import argparse

from qnet_api import (
    EXAM_INFORMATION_BASE,
    QUALIFICATION_LIST_BASE,
    QNetClient,
    QNetError,
)


PROBES = (
    ("qualification-list", QUALIFICATION_LIST_BASE, "getList"),
    ("examination-information", EXAM_INFORMATION_BASE, "getJMList"),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--retries", type=int, default=0)
    args = parser.parse_args()

    failures = 0
    for label, service_base, operation in PROBES:
        client = QNetClient(
            "credential-free-connectivity-probe",
            timeout=args.timeout,
            retries=args.retries,
            minimum_interval=0,
        )
        endpoint = f"{service_base}/{operation}"
        try:
            client.verify_https_support(endpoint)
        except QNetError as exc:
            failures += 1
            print(f"{label}: unavailable: {exc}")
        else:
            print(
                f"{label}: HTTPS endpoint responded; no credential was sent."
            )

    if failures:
        print(
            f"Q-Net connectivity probe failed for {failures}/{len(PROBES)} "
            "approved API families."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
