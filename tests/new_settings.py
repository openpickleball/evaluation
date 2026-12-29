# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented candidates with a setting that the locked release does not have."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from open_engine import Config, Match, PrequentialPrediction

from open_evaluation.cycle_plan import EngineCandidate
from open_evaluation.predict import predict
from open_evaluation.release import Release
from test_candidate import engine_candidate, make_wheel

LABELS = ("version", "params_version")


def settings_of(cfg: Config) -> dict[str, Any]:
    return {name: value for name, value in cfg.to_dict().items() if name not in LABELS}


def wheel_with(path: Path, *gone: str, then: str = "", **changes: object) -> Path:
    """An engine of its own whose settings have these values, also new ones, and lack others.

    It rates as the installed engine does. then is more code for its settings.
    """
    edit = f"""
_payload_of_the_release = Config._payload
def _payload(self):
    found = {{**_payload_of_the_release(self), **{changes!r}}}
    return {{name: found[name] for name in found if name not in {gone!r}}}
Config._payload = _payload
_published_by_the_release = Config.published
def _published(label):
    # The file of the set has the release's own fingerprint.
    Config._payload = _payload_of_the_release
    try:
        return _published_by_the_release(label)
    finally:
        Config._payload = _payload
Config.published = _published
"""
    return make_wheel(path, edit=f"{edit}{then}\n")


def candidate_with(
    wheel: Path, built_on: Release, *gone: str, **changes: object
) -> EngineCandidate:
    """The candidate for the wheel that wheel_with gives for the same settings."""
    found = settings_of(Config.published(built_on.parameter_set)) | changes
    text = json.dumps({k: v for k, v in found.items() if k not in gone}, sort_keys=True)
    fingerprint = hashlib.sha256(text.encode()).hexdigest()[:16]
    return engine_candidate(wheel, built_on=built_on, parameter_fingerprint=fingerprint)


def same_ratings(
    ledger: Sequence[Match], cfg: Config, setting: Mapping[str, Any]
) -> list[PrequentialPrediction]:
    """Code in this repository that predicts as the release does at any setting."""
    return predict(ledger, cfg)
