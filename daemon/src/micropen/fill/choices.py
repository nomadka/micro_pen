"""Default choice maps, merged with the user's profile overrides."""

from __future__ import annotations

from copy import deepcopy
from importlib.resources import files

import yaml

from ..profile.schema import Profile


def load_default_choice_maps() -> dict[str, dict[str, list[str]]]:
    resource = files("micropen.data").joinpath("choices.yaml")
    data = yaml.safe_load(resource.read_text(encoding="utf-8")) or {}
    result: dict[str, dict[str, list[str]]] = {}
    for map_name, mapping in data.items():
        if not isinstance(mapping, dict):
            continue
        result[str(map_name)] = {
            str(canonical): [str(label) for label in labels]
            for canonical, labels in mapping.items()
            if isinstance(labels, list)
        }
    return result


def merged_choice_maps(profile: Profile) -> dict[str, dict[str, list[str]]]:
    maps = deepcopy(load_default_choice_maps())
    for map_name, mapping in profile.choice_maps.items():
        maps.setdefault(map_name, {}).update(mapping)
    return maps
