"""Every entity, state and config string must be translated in every language."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

from custom_components.amitime_local.binary_sensor import BINARY_SENSOR_DESCRIPTIONS
from custom_components.amitime_local.faults import SEVERITIES
from custom_components.amitime_local.sensor import SENSOR_DESCRIPTIONS, WORKING_MODES

ROOT = Path(__file__).parent.parent / "custom_components" / "amitime_local"
FILES = [ROOT / "strings.json", *sorted((ROOT / "translations").glob("*.json"))]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_translation_complete(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    sensors = data["entity"]["sensor"]
    for desc in SENSOR_DESCRIPTIONS:
        assert desc.translation_key in sensors, desc.translation_key
    for desc in BINARY_SENSOR_DESCRIPTIONS:
        assert desc.translation_key in data["entity"]["binary_sensor"], desc.translation_key
    assert set(sensors["working_mode"]["state"]) == set(WORKING_MODES.values())
    assert set(sensors["fault_severity"]["state"]) == set(SEVERITIES)
    assert set(data["config"]["step"]) == {"user", "reconfigure"}
    assert data["device"]["heat_pump"]["name"]


def test_strings_match_english() -> None:
    assert json.loads((ROOT / "strings.json").read_text(encoding="utf-8")) == json.loads(
        (ROOT / "translations" / "en.json").read_text(encoding="utf-8")
    )


def _leaves(data: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out.update(_leaves(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = value
    return out


@pytest.mark.parametrize(
    "path", sorted((ROOT / "translations").glob("*.json")), ids=lambda p: p.name
)
def test_same_keys_and_placeholders_as_english(path: Path) -> None:
    english = _leaves(json.loads((ROOT / "strings.json").read_text(encoding="utf-8")))
    other = _leaves(json.loads(path.read_text(encoding="utf-8")))
    assert set(other) == set(english)
    for key, text in english.items():
        for placeholder in re.findall(r"\{\w+\}", text):
            assert placeholder in other[key], (key, placeholder)
