"""Read only psutil's public temperature and fan interfaces."""

import psutil

from .models import Category, Kind, State
from .providers import Batch, Channel, ProviderError, measurement

_GROUPS = {
    "coretemp": Category.CPU,
    "k10temp": Category.CPU,
    "zenpower": Category.CPU,
    "amdgpu": Category.GPU,
    "nouveau": Category.GPU,
    "nvme": Category.STORAGE,
}


def collect(provider=psutil) -> Batch:
    channels = []
    partial = False
    success = False
    inspected = 0
    for api, kind in (
        ("sensors_temperatures", Kind.TEMPERATURE),
        ("sensors_fans", Kind.FAN),
    ):
        query = getattr(provider, api, None)
        if not callable(query):
            partial = True
            continue
        try:
            groups = query()
        except (OSError, psutil.Error, NotImplementedError, ValueError, OverflowError):
            partial = True
            continue
        if not isinstance(groups, dict) or len(groups) > 256:
            partial = True
            continue
        success = True
        for group, items in groups.items():
            if (
                not isinstance(group, str)
                or not 0 < len(group) <= 128
                or not isinstance(items, (list, tuple))
            ):
                partial = True
                continue
            for item in items:
                inspected += 1
                if inspected > 1024:
                    raise ProviderError(State.LIMIT)
                label = getattr(item, "label", "")
                if not isinstance(label, str) or len(label) > 128:
                    partial = True
                    continue
                key = (kind.value, group, label.strip().casefold())
                category = _GROUPS.get(group.casefold(), Category.OTHER)
                high = critical = None
                if kind == Kind.TEMPERATURE:
                    high = measurement(kind, getattr(item, "high", None))
                    critical = measurement(kind, getattr(item, "critical", None))
                channels.append(
                    Channel(
                        key,
                        label.strip(),
                        category,
                        kind,
                        measurement(kind, getattr(item, "current", None)),
                        high,
                        critical,
                    )
                )
    if not success:
        raise ProviderError(State.UNAVAILABLE)
    return Batch(tuple(channels), partial)
