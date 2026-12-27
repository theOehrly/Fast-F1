import collections
import datetime
import json
import warnings
from typing import Literal

import dateutil.parser
import pandas as pd

import fastf1._api
import fastf1.ergast
from fastf1 import __version_short__
from fastf1.core import Session
from fastf1.internals.fuzzy import fuzzy_matcher
from fastf1.internals.pandas_base import (
    BaseDataFrame,
    BaseSeries
)
from fastf1.internals.parsing_helpers import (
    recursive_dict_get,
    to_datetime,
    to_timedelta
)
from fastf1.logger import (
    get_logger,
    soft_exceptions
)
from fastf1.req import Cache


_logger = get_logger(__name__)

_SESSION_TYPE_ABBREVIATIONS = {
    "R": "Race",
    "Q": "Qualifying",
    "S": "Sprint",
    "SQ": "Sprint Qualifying",
    "SS": "Sprint Shootout",
    "FP1": "Practice 1",
    "FP2": "Practice 2",
    "FP3": "Practice 3"
}

_SCHEDULE_BASE_URL = (
    "https://raw.githubusercontent.com/"
    "theOehrly/f1schedule/master/"
)
_HEADERS = {"User-Agent": f"FastF1/{__version_short__}"}


def get_session(
        year: int,
        gp: str | int,
        identifier: int | str | None = None,
        *,
        backend: Literal["fastf1", "f1timing", "ergast"] | None = None,
        exact_match: bool = False
) -> Session:
    """Create a :class:`~fastf1.core.Session` object based on year, event name
    and session identifier.

    .. note:: This function will return a :class:`~fastf1.core.Session`
        object, but it will not load any session specific data like lap timing,
        telemetry, ... yet. For this, you will need to call
        :func:`~fastf1.core.Session.load` on the returned object.

    To get a testing session, use :func:`get_testing_session`.

    .. warning:: Fuzzy matching is not guaranteed to return the intended
        event if the requested event did not take place in that season. You
        should avoid adding common words like ``"Grand Prix"`` to ``gp``
        (for example, use ``"Belgium"`` instead of ``"Belgian Grand Prix"``),
        or pass ``exact_match=True`` when you only want exact matches.

    Examples:

        Get the second free practice of the first race of 2021 by its session
        name abbreviation::

            >>> get_session(2021, 1, 'FP2')

        Get the qualifying of the 2020 Austrian Grand Prix by full session
        name::

            >>> get_session(2020, 'Austria', 'Qualifying')

        Get the 3rd session of the 5th Grand Prix in 2021::

            >>> get_session(2021, 5, 3)

    Args:
        year: Championship year

        gp: Name as str or round number as int. If gp is
            a string, a fuzzy match will be performed on all events and the
            closest match will be selected.
            Fuzzy matching uses country, location, name and officialName of
            each event as reference.

            Some examples that will be correctly interpreted: 'bahrain',
            'australia', 'abudabi', 'monza'.

        identifier: session name, abbreviation or number,
            see :ref:`event-session-identifier`

        backend: select a specific backend as data source, options:

            - ``'fastf1'``: FastF1's own backend, full support for 2018 to now

            - ``'f1timing'``: uses data from the F1 live timing API, sessions
              for which no timing data is available are not listed
              (supports 2018 to now)

            - ``'ergast'``: uses data from Ergast, no local times are
              available, no information about availability of f1 timing data is
              available (supports 1950 to now)

            When no backend is specified, ``'fastf1'`` is used as a default and
            the other backends are used as a fallback in case the default
            is not available.

            For seasons older than 2018 ``'ergast'`` is always used.

        exact_match: Match precisely the query, or default to
            fuzzy search.

    Raises:
        :class:`~fastf1.exceptions.FuzzyMatchError`: ``exact_match`` is
            ``False`` and not match with sufficient confidence is found.

        :class:`ValueError`: ``gp`` is a string, ``exact_match`` is ``False``
            and the provided ``name`` is shorter than four characters after
            common phrases like "Formula 1", "Grand Prix", etc. are removed.

        :class:`ValueError`: ``gp`` is an integer and the round number
            is invalid.

        :class:`ValueError`: there exists no matching session for this event
            or ``identifier`` is invalid

        :class:`KeyError`: ``exact_match`` is ``True`` and no exact
            match exists.
    """
    event = get_event(year, gp, backend=backend, exact_match=exact_match)
    return event.get_session(identifier)


def get_testing_session(
        year: int,
        test_number: int,
        session_number: int,
        *,
        backend: Literal["fastf1", "f1timing"] | None = None
) -> Session:
    """Create a :class:`~fastf1.core.Session` object for testing sessions
    based on year, test  event number and session number.

    Args:
        year: Championship year

        test_number: Number of the testing event (usually at most two)

        session_number: Number of the session within a specific testing
            event. Each testing event usually has three sessions.

        backend: select a specific backend as data source, options:

            - ``'fastf1'``: FastF1's own backend, full support for 2018 to now

            - ``'f1timing'``: uses data from the F1 live timing API, sessions
                for which no timing data is available are not listed
                (supports 2018 to now)

            When no backend is specified, ``'fastf1'`` is used as a default and
            ``f1timing`` is used as a fallback in case the default
            is not available.
    """
    event = get_testing_event(year, test_number, backend=backend)
    return event.get_session(session_number)


def get_event(
        year: int,
        gp: int | str,
        *,
        backend: Literal["fastf1", "f1timing", "ergast"] | None = None,
        exact_match: bool = False
) -> "Event":
    """Create an :class:`~fastf1.events.Event` object for a specific
    season and gp.

    To get a testing event, use :func:`get_testing_event`.

    .. warning:: Fuzzy matching is not guaranteed to return the intended
        event if the requested event did not take place in that season. You
        should avoid adding common words like ``"Grand Prix"`` to ``gp``
        (for example, use ``"Belgium"`` instead of ``"Belgian Grand Prix"``),
        or pass ``exact_match=True`` when you only want exact matches.

    Args:
        year: Championship year

        gp: Name as str or round number as int. If gp is
            a string, a fuzzy match will be performed on all events and the
            closest match will be selected.
            Fuzzy matching uses country, location, name and officialName of
            each event as reference.
            Note that the round number cannot be used to get a testing event,
            as all testing event are round 0!

        backend: select a specific backend as data source, options:

            - ``'fastf1'``: FastF1's own backend, full support for 2018 to now

            - ``'f1timing'``: uses data from the F1 live timing API, sessions
              for which no timing data is available are not listed
              (supports 2018 to now)

            - ``'ergast'``: uses data from Ergast, no local times are
              available, no information about availability of f1 timing data is
              available (supports 1950 to now)

            When no backend is specified, ``'fastf1'`` is used as a default and
            the other backends are used as a fallback in case the default
            is not available.

            For seasons older than 2018 ``'ergast'`` is always used.

        exact_match: Match precisely the query, or default to
            fuzzy search.

    Raises:
        :class:`~fastf1.exceptions.FuzzyMatchError`: ``exact_match`` is
            ``False`` and not match with sufficient confidence is found.

        :class:`ValueError`: ``gp`` is a string, ``exact_match`` is ``False``
            and the provided ``name`` is shorter than four characters after
            common phrases like "Formula 1", "Grand Prix", etc. are removed.

        :class:`ValueError`: ``gp`` is an integer and the round number
            is invalid.

        :class:`KeyError`: ``exact_match`` is ``True`` and no exact
            match exists.
    """
    schedule = get_event_schedule(year=year,
                                  include_testing=False,
                                  backend=backend)

    if isinstance(gp, str):
        event = schedule.get_event_by_name(
            gp, exact_match=exact_match)
    else:
        event = schedule.get_event_by_round(gp)

    return event


def get_testing_event(
        year: int,
        test_number: int,
        *,
        backend: Literal["fastf1", "f1timing"] | None = None
) -> "Event":
    """Create a :class:`fastf1.events.Event` object for testing sessions
    based on year and test event number.

    Args:
        year: Championship year
        test_number: Number of the testing event (usually at most two)
        backend: select a specific backend as data source, options:

            - ``'fastf1'``: FastF1's own backend, full support for 2018 to now

            - ``'f1timing'``: uses data from the F1 live timing API, sessions
              for which no timing data is available are not listed
              (supports 2018 to now)

            When no backend is specified, ``'fastf1'`` is used as a default and
            ``f1timing`` is used as a fallback in case the default
            is not available.
    """
    if backend == "ergast":
        raise ValueError("The 'ergast' backend does not support "
                         "testing events!")
    schedule = get_event_schedule(year=year, backend=backend)
    schedule = schedule[schedule.is_testing()]

    try:
        assert test_number >= 1
        return schedule.iloc[test_number - 1]
    except (IndexError, AssertionError) as exc:
        raise ValueError(
            f"Test event number {test_number} does not exist"
        ) from exc


def get_event_schedule(
        year: int,
        *,
        include_testing: bool = True,
        backend: Literal["fastf1", "f1timing", "ergast"] | None = None,
) -> "EventSchedule":
    """Create an :class:`~fastf1.events.EventSchedule` object for a specific
    season.

    Args:
        year: Championship year

        include_testing: Include or exclude testing sessions from the
            event schedule.

        backend: select a specific backend as data source, options:

            - ``'fastf1'``: FastF1's own backend, full support for 2018 to now

            - ``'f1timing'``: uses data from the F1 live timing API, sessions
              for which no timing data is available are not listed
              (supports 2018 to now)

            - ``'ergast'``: uses data from Ergast, no local times are
              available, no information about availability of f1 timing data is
              available (supports 1950 to now)

            When no backend is specified, ``'fastf1'`` is used as a default and
            the other backends are used as a fallback in case the default
            is not available.

            For seasons older than 2018 ``'ergast'`` is always used.
    """
    _backends_named_order = {
        "fastf1": _get_schedule_ff1,
        "f1timing": _get_schedule_from_f1_timing,
        "ergast": _get_schedule_from_ergast
    }

    if backend is not None:
        _backends = [_backends_named_order[backend]]
    elif year < 2018:
        _backends = [_backends_named_order["ergast"]]
    else:
        _backends = list(_backends_named_order.values())

    schedule = None
    for func in _backends:
        schedule = func(year)
        if schedule is not None:
            break

    if schedule is None:  # raise Error if fallback failed as well
        raise ValueError("Failed to load any schedule data.")

    if not include_testing:
        schedule = schedule[~schedule.is_testing()]
    return schedule


def get_events_remaining(
        dt: datetime.datetime | None = None,
        *,
        include_testing: bool = True,
        backend: Literal["fastf1", "f1timing", "ergast"] | None = None,
) -> "EventSchedule":
    """
    Create an :class:`~fastf1.events.EventSchedule` object for remaining
    season.

    Args:
        dt: Optional DateTime to get events after.

        include_testing: Include or exclude testing sessions from the
            event schedule.

        backend: select a specific backend as data source, options:

            - ``'fastf1'``: FastF1's own backend, full support for 2018 to now

            - ``'f1timing'``: uses data from the F1 live timing API, sessions
              for which no timing data is available are not listed
              (supports 2018 to now)

            - ``'ergast'``: uses data from Ergast, no local times are
              available, no information about availability of f1 timing data is
              available (supports 1950 to now)

            When no backend is specified, ``'fastf1'`` is used as a default and
            the other backends are used as a fallback in case the default
            is not available.

            For seasons older than 2018 ``'ergast'`` is always used.
    """
    if dt is None:
        dt = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    events = get_event_schedule(
        dt.year,
        include_testing=include_testing,
        backend=backend
    )

    if not include_testing:
        return events.loc[events["Session5DateUtc"] >= dt]

    indexes_to_drop = []
    for idx, event in events.iterrows():
        if not event.is_testing():
            session_date = event["Session5DateUtc"]
        else:
            session_date = event["Session3DateUtc"]

        if session_date <= dt:
            indexes_to_drop.append(idx)

    return events.drop(index=indexes_to_drop)


@soft_exceptions("FastF1 schedule",
                 "Failed to load schedule from FastF1 backend!",
                 _logger)
def _get_schedule_ff1(year):
    response = Cache.requests_get(
        _SCHEDULE_BASE_URL + f"schedule_{year}.json",
        headers=_HEADERS
    )

    data = {}
    json_data = json.loads(response.text)
    for key in json_data.keys():  # noqa: SIM118 (iterating on JSON)
        data[key] = list(json_data[key].values())

    # convert gmt offset to timedelta
    gmt_offset = []
    for go in data.pop("gmt_offset"):
        if go is None:
            gmt_offset.append(datetime.timedelta(0))
        else:
            # hh:mm -> hh:mm:00 before to_timedelta
            gmt_offset.append(to_timedelta(f"{go}:00"))

    length = len(gmt_offset)

    # create additional columns for UTC timestamps
    for n in range(5):
        data[f"session{n+1}_date_Utc"] = [None, ] * length

    # convert and set all timestamps
    for i in range(length):
        data["event_date"][i] = to_datetime(data["event_date"][i]) \
            .replace(hour=0, minute=0, second=0)

        for j in range(5):
            date = to_datetime(data[f"session{j+1}_date"][i])
            if date is None:
                date_utc = None
            else:
                # create tz-aware local time
                date = date.replace(tzinfo=datetime.timezone(gmt_offset[i]))

                # create non-tz-aware utc time
                date_utc = date.astimezone(datetime.timezone.utc) \
                    .replace(tzinfo=None)

            data[f"session{j+1}_date"][i] = pd.Timestamp(date)
            data[f"session{j+1}_date_Utc"][i] = pd.Timestamp(date_utc)

    df = pd.DataFrame(data)
    # change column names from snake_case to UpperCamelCase
    col_renames = {col: "".join([s.capitalize() for s in col.split("_")])
                   for col in df.columns}
    df = df.rename(columns=col_renames)

    return EventSchedule(df, year=year, _force_default_cols=True)


@soft_exceptions("F1 API schedule",
                 "Failed to load schedule from F1 API backend!",
                 _logger)
def _get_schedule_from_f1_timing(year: int):
    # create an event schedule using data from the F1 API
    response = fastf1._api.season_schedule(f"/static/{year}/")
    data = collections.defaultdict(list)

    for event in response:
        data["Country"].append(event["Country"]["Name"])
        data["Location"].append(event["Location"])
        data["EventName"].append(event["Name"])
        data["OfficialEventName"].append(event["OfficialName"])

        # select only valid sessions
        sessions = [
            ses for ses in event["Sessions"]
            if ses.get("Key") != -1
            and ses.get("Name")
        ]

        n_events = min(len(sessions), 5)
        # number of events, usually 3 for testing, 5 for race weekends
        # in special cases there are additional unrelated events

        if "test" in event["Name"].lower():
            data["EventFormat"].append("testing")
            data["RoundNumber"].append(0)

        elif year <= 2020:
            data["EventFormat"].append("conventional")
            data["RoundNumber"].append(event["Number"])

        elif year in (2021, 2022):
            if sessions[3]["Name"] == "Sprint Qualifying":
                # fix for 2021 where Sprint was called Sprint Qualifying
                sessions[3]["Name"] = "Sprint"

            if sessions[3]["Name"] == "Sprint":
                data["EventFormat"].append("sprint")
            else:
                data["EventFormat"].append("conventional")
            data["RoundNumber"].append(event["Number"])

        elif year == 2023:
            if sessions[2]["Name"] == "Sprint Shootout":
                data["EventFormat"].append("sprint_shootout")
            else:
                data["EventFormat"].append("conventional")
            data["RoundNumber"].append(event["Number"])

        elif year >= 2024:
            if sessions[1]["Name"] == "Sprint Qualifying":
                data["EventFormat"].append("sprint_qualifying")
            else:
                data["EventFormat"].append("conventional")
            data["RoundNumber"].append(event["Number"])

        data["F1ApiSupport"].append(True)

        for i in range(5):
            # parse the up to five sessions for each event
            try:
                session = sessions[i]
            except IndexError:
                data[f"Session{i+1}"].append(None)
                data[f"Session{i+1}Date"].append(None)
                data[f"Session{i+1}DateUtc"].append(None)
            else:
                data[f"Session{i+1}"].append(session["Name"])
                # save timestamp as tz-aware local time and non-tz-aware utc
                date = to_datetime(session["StartDate"])
                gmt_offset = to_timedelta(session["GmtOffset"])
                date = date.replace(tzinfo=datetime.timezone(gmt_offset))
                date_utc = date.astimezone(datetime.timezone.utc) \
                    .replace(tzinfo=None)
                data[f"Session{i+1}Date"].append(pd.Timestamp(date))
                data[f"Session{i+1}DateUtc"].append(pd.Timestamp(date_utc))

        # set the event date to the date of the last session
        ev_date = data[f"Session{n_events}DateUtc"][-1]
        ev_date = ev_date.replace(hour=0, minute=0, second=0)
        data["EventDate"].append(ev_date)

    return EventSchedule(data, year=year, _force_default_cols=True)


@soft_exceptions("Ergast API Schedule",
                 "Failed to load schedule from Ergast API backend!",
                 _logger)
def _get_schedule_from_ergast(year) -> "EventSchedule":
    # create an event schedule using data from the ergast database
    season = fastf1.ergast.fetch_season(year)
    data = collections.defaultdict(list)
    for rnd in season:
        data["RoundNumber"].append(int(rnd.get("round")))
        data["Country"].append(
            recursive_dict_get(rnd, "Circuit", "Location", "country")
        )
        data["Location"].append(
            recursive_dict_get(rnd, "Circuit", "Location", "locality")
        )
        data["EventName"].append(rnd.get("raceName"))
        data["OfficialEventName"].append("")

        try:
            date = pd.to_datetime(
                f"{rnd.get('date', '')}T{rnd.get('time', '')}",
            ).tz_localize(None)
        except dateutil.parser.ParserError:
            date = pd.Timestamp(pd.NaT)
        data["EventDate"].append(date)

        if "Sprint" in rnd:
            # Ergast doesn't support sprint shootout format yet
            if year in (2021, 2022):
                _format = "sprint"
                session_names = ["Practice 1", "Qualifying", "Practice 2",
                                 "Sprint", "Race"]
            elif year == 2023:
                _format = "sprint_shootout"
                session_names = ["Practice 1", "Qualifying", "Sprint Shootout",
                                 "Sprint", "Race"]
            else:
                _format = "sprint_qualifying"
                session_names = ["Practice 1", "Sprint Qualifying", "Sprint",
                                 "Qualifying", "Race"]

            data["EventFormat"].append(_format)

            data["Session1"].append(session_names[0])
            data["Session1DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=2))

            data["Session2"].append(session_names[1])
            data["Session2DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=2))

            data["Session3"].append(session_names[2])
            data["Session3DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=1))

            data["Session4"].append(session_names[3])
            data["Session4DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=1))

            data["Session5"].append(session_names[4])
            data["Session5DateUtc"].append(date)

        else:
            data["EventFormat"].append("conventional")

            data["Session1"].append("Practice 1")
            data["Session1DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=2))

            data["Session2"].append("Practice 2")
            data["Session2DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=2))

            data["Session3"].append("Practice 3")
            data["Session3DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=1))

            data["Session4"].append("Qualifying")
            data["Session4DateUtc"].append(
                date.floor("D") - pd.Timedelta(days=1))

            data["Session5"].append("Race")
            data["Session5DateUtc"].append(date)

        data["F1ApiSupport"].append(year >= 2018)
        # simplified; this is only true most of the time

    df = pd.DataFrame(data)
    return EventSchedule(df, year=year, _force_default_cols=True)


class EventSchedule(BaseDataFrame):
    """This class implements a per-season event schedule.

    For detailed information about the information that is available for each
    event, see :ref:`event-schedule-data`.

    This class is usually not instantiated directly. You should use
    :func:`fastf1.get_event_schedule` to get an event schedule for a specific
    season.

    Args:
        *args: passed on to :class:`pandas.DataFrame` superclass
        year: Championship year
        **kwargs: passed on to :class:`pandas.DataFrame` superclass
            (except 'columns' which is unsupported for the event schedule)
    """

    _COLUMNS = {
        "RoundNumber": int,
        "Country": str,
        "Location": str,
        "OfficialEventName": str,
        "EventDate": "datetime64[us]",
        "EventName": str,
        "EventFormat": str,
        "Session1": str,
        "Session1Date": object,  # tz-aware datetime.datetime
        "Session1DateUtc": "datetime64[us]",
        "Session2": str,
        "Session2Date": object,
        "Session2DateUtc": "datetime64[us]",
        "Session3": str,
        "Session3Date": object,
        "Session3DateUtc": "datetime64[us]",
        "Session4": str,
        "Session4Date": object,
        "Session4DateUtc": "datetime64[us]",
        "Session5": str,
        "Session5Date": object,
        "Session5DateUtc": "datetime64[us]",
        "F1ApiSupport": bool
    }

    _metadata = ["year"]

    def __init__(self, *args, year: int = 0, **kwargs):

        super().__init__(*args, **kwargs)
        self.year = year

    @property
    def _constructor_sliced_horizontal(self) -> type["Event"]:
        return Event

    def is_testing(self):
        """Return `True` or `False`, depending on whether each event is a
        testing event."""
        return pd.Series(self["EventFormat"] == "testing")

    def get_event_by_round(
            self,
            round_number: int | None = None,
            *,
            round: int | None = None) -> "Event":
        """Get an :class:`Event` by its round number.

        .. deprecated:: 3.9.0
            The ``round`` keyword argument is deprecated, use
            ``round_number`` instead.

        Args:
            round_number: The round number
        Raises:
            ValueError: The round does not exist in the event schedule
        """
        if round is not None:
            warnings.warn(
                "The `round` keyword argument is deprecated and will be "
                "removed in a future version. Use `round_number` instead.",
                FutureWarning,
                stacklevel=2,
            )
            if round_number is not None:
                raise ValueError(
                    "Cannot pass both `round_number` and `round`. "
                    "Use `round_number` only; `round` is deprecated."
                )
            round_number = round

        if round_number is None:
            raise ValueError(
                "get_event_by_round() missing 1 required argument: "
                "'round_number'"
            )

        if round_number == 0:
            raise ValueError("Cannot get testing event by round number!")
        mask = self["RoundNumber"] == round_number
        if not mask.any():
            raise ValueError(f"Invalid round: {round_number}")
        return self[mask].iloc[0]

    def _strict_event_search(self, name: str) -> "Event":
        """
        Match Event Name exactly, ignoring case.
        """

        query = name.lower()
        for i, event in self.iterrows():
            if "EventName" in event and event["EventName"].lower() == query:
                return self.loc[i]
        else:
            raise KeyError(f"No exact event name for '{name}'!")

    def _fuzzy_event_search(self, name: str) -> "Event":

        def _remove_common_words(event_name):
            common_words = [
                "formula 1", "formula1", str(self.year), "grand prix", "gp"
            ]
            event_name = event_name.casefold()

            for word in common_words:
                event_name = event_name.replace(word, "")

            event_name = event_name.strip().rstrip()
            while "  " in event_name:
                event_name = event_name.replace("  ", " ")

            return event_name

        def _matcher_strings(ev):
            strings = []
            if ("Location" in ev) and ev["Location"]:
                strings.append(ev["Location"].casefold())
            if ("Country" in ev) and ev["Country"]:
                strings.append(ev["Country"].casefold())
            if ("EventName" in ev) and ev["EventName"]:
                strings.append(_remove_common_words(ev["EventName"]))
            if ("OfficialEventName" in ev) and ev["OfficialEventName"]:
                strings.append(_remove_common_words(ev["OfficialEventName"]))
            return strings

        user_input = name
        name = _remove_common_words(name)

        if len(name) < 4:
            raise ValueError(
                f'Unique part of the event name is too short! "{user_input}" '
                f'simplifies to "{name}" but must be >=4 letters. Use a more '
                f'descriptive event name.'
            )

        reference = [_matcher_strings(event) for _, event in self.iterrows()]

        index, exact = fuzzy_matcher(name, reference,
                                     abs_confidence=0.5,
                                     rel_confidence=0.1)

        event = self.iloc[index]

        if not exact:
            _logger.warning(f"Correcting user input '{user_input}' to "
                            f"'{event.EventName}'")

        return event

    def get_event_by_name(
            self,
            name: str,
            *,
            exact_match: bool = False
    ) -> "Event":
        """Get an :class:`Event` by its name.

        A fuzzy match is performed to find the event that best matches the
        given name. Fuzzy matching is performed using the country, location,
        name and officialName of each event. This is not guaranteed to return
        the correct result. You should therefore always check if the function
        actually returns the event you had wanted.
        To guarantee the function returns the event queried, set
        ``exact_match=True``, which will only return an event if its event
        name matches (not case-sensitive) the query string.

        .. warning:: You should avoid adding common words to ``name`` to avoid
            false string matches.
            For example, you should rather use "Belgium" instead of "Belgian
            Grand Prix" as ``name``.

        Args:
            name: The name of the event. For example,
                ``.get_event_by_name("british")`` and
                ``.get_event_by_name("silverstone")`` will both return the
                event for the British Grand Prix.

            exact_match: Search only for exact query matches
                instead of using fuzzy search. For example,
                ``.get_event_by_name("British Grand Prix",
                exact_match=True)``
                will return the event for the British Grand Prix, whereas
                ``.get_event_by_name("British", exact_match=True)``
                will raise a ``KeyError``

        Raises:
            :class:`~fastf1.exceptions.FuzzyMatchError` when ``exact_match``
                is ``False`` and not match with sufficient confidence is
                found.

            :class:`ValueError` when ``exact_match`` is ``False`` and the
                provided ``name`` is shorter than four characters after common
                phrases like "Formula 1", "Grand Prix", etc. are removed.

            :class:`KeyError` when ``exact_match`` is ``True`` and no exact
                match exists.
        """
        if exact_match:
            return self._strict_event_search(name)
        return self._fuzzy_event_search(name)


class Event(BaseSeries):
    """This class represents a single event (race weekend or testing event).

    Each event consists of one or multiple sessions, depending on the type
    of event and depending on the event format.

    For detailed information about the information that is available for each
    event, see :ref:`event-schedule-data`.

    This class is usually not instantiated directly. You should use
    :func:`fastf1.get_event` or similar to get a specific event.

    Args:
          year: Championship year
    """
    _metadata = ["year"]

    def __init__(self, *args, year: int = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.year = year

    def is_testing(self) -> bool:
        """Return `True` or `False`, depending on whether this event is a
        testing event."""
        return self["EventFormat"] == "testing"

    def get_session_name(self, identifier) -> str:
        """Return the full session name of a specific session from this event.

        Examples:

            >>> import fastf1
            >>> event = fastf1.get_event(2021, 1)
            >>> event.get_session_name(3)
            'Practice 3'
            >>> event.get_session_name('Q')
            'Qualifying'
            >>> event.get_session_name('praCtice 1')
            'Practice 1'

        Args:
            identifier: session name, abbreviation or number,
                see :ref:`event-session-identifier`

        Raises:
            ValueError: No matching session or invalid identifier
        """
        try:
            num = float(identifier)
        except ValueError:
            # by name or abbreviation
            for name in _SESSION_TYPE_ABBREVIATIONS.values():
                if identifier.casefold() == name.casefold():
                    session_name = name
                    break
            else:
                try:
                    session_name = \
                        _SESSION_TYPE_ABBREVIATIONS[identifier.upper()]
                except KeyError as exc:
                    raise ValueError(
                        f"Invalid session type '{identifier}'"
                    ) from exc

            # 'Sprint' was originally called 'Sprint Qualifying' only in the
            # old 'sprint' event format and renamed later; support the old
            # name for backwards compatibility by silently correcting to the
            # new name
            if ((session_name == "Sprint Qualifying")
                    and (self.year in (2021, 2022))):
                session_name = "Sprint"

            if session_name not in self.values:
                raise ValueError(
                    f"Session type '{identifier}' does not "
                    f"exist for this event"
                ) from None
        else:
            # by number
            if (float(num).is_integer()
                    and (num := int(num)) in (1, 2, 3, 4, 5)):
                session_name = self[f"Session{num}"]
            else:
                raise ValueError(f"Invalid session type '{num}'")
            if not session_name:
                raise ValueError(f"Session number {num} does not "
                                 f"exist for this event")

        return session_name

    def get_session_date(self, identifier: str | int, utc=False) \
            -> pd.Timestamp:
        """Return the date and time (if available) at which a specific session
        of this event is or was held.

        Args:
            identifier: session name, abbreviation or number,
                see :ref:`event-session-identifier`
            utc: return a non-timezone-aware UTC timestamp

        Raises:
            ValueError: No matching session or invalid identifier
        """
        session_name = self.get_session_name(identifier)
        relevant_columns = self.loc[["Session1", "Session2", "Session3",
                                     "Session4", "Session5"]]
        mask = (relevant_columns == session_name)
        if not mask.any():
            raise ValueError(f"Session type '{identifier}' does not exist "
                             f"for this event")
        _name = mask.idxmax()
        date_utc = self[f"{_name}DateUtc"]
        date = self[f"{_name}Date"]
        if (not utc) and pd.isna(date) and (not pd.isna(date_utc)):
            raise ValueError("Local timestamp is not available")
        if utc:
            return date_utc
        return date

    def get_session(self, identifier: int | str) -> "Session":
        """Return a session from this event.

        Args:
            identifier: session name, abbreviation or number,
                see :ref:`event-session-identifier`

        Raises:
            ValueError: No matching session or invalid identifier
        """
        try:
            num = float(identifier)
        except ValueError:
            # by name or abbreviation
            session_name = self.get_session_name(identifier)
            if session_name not in self.values:
                raise ValueError(
                    f"Session type '{identifier}' does not "
                    f"exist for this event"
                ) from None
        else:
            # by number
            if (float(num).is_integer()
                    and (num := int(num)) in (1, 2, 3, 4, 5)):
                session_name = self[f"Session{num}"]
            else:
                raise ValueError(f"Invalid session type '{num}'")
            if not session_name:
                raise ValueError(f"Session number {num} does not "
                                 f"exist for this event")

        return Session(event=self, session_name=session_name,
                       f1_api_support=self.F1ApiSupport)

    def get_race(self) -> "Session":
        """Return the race session."""
        return self.get_session("Race")

    def get_qualifying(self) -> "Session":
        """Return the qualifying session."""
        return self.get_session("Qualifying")

    def get_sprint(self) -> "Session":
        """Return the sprint session."""
        return self.get_session("Sprint")

    def get_sprint_shootout(self) -> "Session":
        """Return the sprint shootout session."""
        return self.get_session("Sprint Shootout")

    def get_sprint_qualifying(self) -> "Session":
        """Return the sprint qualifying session."""
        return self.get_session("Sprint Qualifying")

    def get_practice(self, number: int) -> "Session":
        """Return the specified practice session.
        Args:
            number: 1, 2 or 3 - Free practice session number
        """
        return self.get_session(f"Practice {number}")
