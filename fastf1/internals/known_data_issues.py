"""Known problems in the source data that cannot be fixed by FastF1.

A warning is shown when a session that is listed here is loaded. To add a
session, append a :class:`KnownDataIssue` to ``KNOWN_DATA_ISSUES``.
"""
from collections.abc import Iterable
from typing import NamedTuple


class KnownDataIssue(NamedTuple):
    year: int
    event: str
    """Full event name, as in ``session.event.EventName``"""
    session: str
    """Full session name, as in ``session.name``"""
    affects: tuple[str, ...]
    """The arguments of ``Session.load`` that load the affected data. The
    warning is only shown if at least one of them is enabled."""
    description: str
    """What is wrong and what the consequences are for the user"""
    issue: int
    """Number of the GitHub issue that has more information"""

    def __str__(self):
        return (f"Known problem in the source data of this session: "
                f"{self.description} (See https://github.com/theOehrly/"
                f"Fast-F1/issues/{self.issue})")


def find_known_data_issues(
        year: int, event: str, session: str, loaded: Iterable[str]
) -> list[KnownDataIssue]:
    """Return the known issues of a session that affect the loaded data."""
    return [
        known for known in KNOWN_DATA_ISSUES
        if (known.year, known.event, known.session) == (year, event, session)
        and not set(known.affects).isdisjoint(loaded)
    ]


# sorted by date
KNOWN_DATA_ISSUES = [
    KnownDataIssue(
        year=2018, event="Australian Grand Prix", session="Practice 2",
        affects=("telemetry",),
        description="Car position data is missing for almost the entire "
                    "session. Lap.get_telemetry and similar functions will "
                    "fail.",
        issue=677,
    ),
    KnownDataIssue(
        year=2019, event="British Grand Prix", session="Practice 1",
        affects=("telemetry",),
        description="The telemetry timestamps are offset by one hour from the "
                    "timing data. Telemetry of individual laps will be "
                    "incorrect or missing.",
        issue=804,
    ),
    KnownDataIssue(
        year=2020, event="Austrian Grand Prix", session="Race",
        affects=("laps",),
        description="Some laps between approximately lap 9 and lap 14 are "
                    "missing. All later lap numbers are 4 to 5 laps too low.",
        issue=169,
    ),
    KnownDataIssue(
        year=2021, event="Emilia Romagna Grand Prix", session="Practice 1",
        affects=("laps", "telemetry"),
        description="Tyre data is missing. All speed and position values in "
                    "the telemetry data are zero.",
        issue=21,
    ),
    KnownDataIssue(
        year=2022, event="Australian Grand Prix", session="Practice 1",
        affects=("telemetry",),
        description="Car telemetry data of MAG (20) is assigned to the wrong "
                    "car number and therefore not available.",
        issue=298,
    ),
    KnownDataIssue(
        year=2023, event="Austrian Grand Prix", session="Practice 1",
        affects=("telemetry",),
        description="Car position data does not exist. Lap.get_telemetry and "
                    "similar functions will fail.",
        issue=559,
    ),
    KnownDataIssue(
        year=2023, event="Hungarian Grand Prix", session="Practice 1",
        affects=("laps", "telemetry"),
        description="Timing and telemetry data are incomplete and partially "
                    "incorrect. Laps and telemetry may be missing or wrong.",
        issue=426,
    ),
    KnownDataIssue(
        year=2025, event="Miami Grand Prix", session="Race",
        affects=("laps",),
        description="The tyre change of many drivers is recorded several laps "
                    "too late. Compound and Stint are incorrect for the laps "
                    "in between, TyreLife is too low afterwards.",
        issue=827,
    ),
    KnownDataIssue(
        year=2025, event="Spanish Grand Prix", session="Practice 3",
        affects=("laps", "telemetry"),
        description="Data for approximately the first 17 minutes of the "
                    "session is missing. The first laps of most drivers are "
                    "incomplete or have no telemetry.",
        issue=756,
    ),
    KnownDataIssue(
        year=2025, event="Qatar Grand Prix", session="Sprint",
        affects=("laps",),
        description="Many drivers are incorrectly listed as using the hard "
                    "compound.",
        issue=820,
    ),
    KnownDataIssue(
        year=2026, event="Monaco Grand Prix", session="Race",
        affects=("telemetry",),
        description="Car position data is missing for most of the race, "
                    "starting at approximately lap 7. Lap.get_telemetry will "
                    "fail for most laps, use Lap.get_car_data instead.",
        issue=928,
    ),
]
