import pytest

import fastf1
from fastf1.internals import known_data_issues
from fastf1.internals.known_data_issues import (
    KNOWN_DATA_ISSUES,
    KnownDataIssue,
    find_known_data_issues
)


@pytest.mark.parametrize(
    "known", KNOWN_DATA_ISSUES,
    ids=lambda k: f"{k.year}-{k.event}-{k.session}-GH{k.issue}"
)
def test_entries_are_valid(known):
    # names must match exactly, a typo would silently disable the warning
    schedule = fastf1.get_event_schedule(known.year)
    event = schedule[schedule["EventName"] == known.event]
    assert len(event) == 1
    assert known.session in event.iloc[0][
        ["Session1", "Session2", "Session3", "Session4", "Session5"]
    ].to_list()

    # a plain string instead of a tuple would never match
    assert isinstance(known.affects, tuple)
    assert known.affects
    assert set(known.affects) <= {"laps", "telemetry", "weather", "messages"}


@pytest.mark.parametrize("event, loaded, issues", [
    # affects telemetry only
    ("Austrian Grand Prix", ["laps", "telemetry"], [559]),
    ("Austrian Grand Prix", ["telemetry"], [559]),
    ("Austrian Grand Prix", ["laps", "weather"], []),
    # affects laps and telemetry
    ("Hungarian Grand Prix", ["laps", "telemetry"], [426]),
    ("Hungarian Grand Prix", ["laps"], [426]),
    ("Hungarian Grand Prix", ["weather", "messages"], []),
    ("Hungarian Grand Prix", [], []),
])
def test_find_only_affected_data(event, loaded, issues):
    found = find_known_data_issues(2023, event, "Practice 1", loaded)
    assert [known.issue for known in found] == issues


@pytest.mark.parametrize("year, event, session", [
    (2021, "Austrian Grand Prix", "Race"),
    (2020, "Italian Grand Prix", "Race"),
    (2020, "Austrian Grand Prix", "Qualifying"),
])
def test_find_unaffected_session(year, event, session):
    assert not find_known_data_issues(
        year, event, session, ["laps", "telemetry"]
    )


@pytest.mark.parametrize("load_weather", [True, False])
def test_load_shows_warning(monkeypatch, caplog, load_weather):
    monkeypatch.setattr(known_data_issues, "KNOWN_DATA_ISSUES", [
        KnownDataIssue(
            year=2020, event="Italian Grand Prix", session="Race",
            affects=("weather",), description="It is raining fish.", issue=1
        )
    ])
    session = fastf1.get_session(2020, "Italy", "R")
    session.load(laps=False, telemetry=False, messages=False,
                 weather=load_weather)

    messages = [r.getMessage() for r in caplog.records
                if r.levelname == "WARNING"]
    expected = ("Known problem in the source data of this session: It is "
                "raining fish. (See https://github.com/theOehrly/Fast-F1/"
                "issues/1)")
    assert (expected in messages) == load_weather
