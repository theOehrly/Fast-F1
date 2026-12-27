import pytest

import fastf1
import fastf1.legacy


def test_inject_driver_ahead():
    session = fastf1.get_session(2020, 'Italy', 'R')
    session.load()

    with pytest.warns(FutureWarning, match="inject_driver_ahead"):
        driver_ahead = fastf1.legacy.inject_driver_ahead(session)

    # VER starts from the grid and makes the first pit stop on lap 22. There
    # must be data before the first stop, even though there is no PitOutTime on
    # the first lap.
    laps = session.laps.pick_drivers('VER')
    lap = laps[laps['LapNumber'] == 10].iloc[0]
    legacy = driver_ahead['33'].slice_by_lap(lap)

    assert not legacy['DistanceToDriverAhead'].isna().any()
    assert (legacy['DriverAhead'] == '77').all()

    # the result should be similar to the current implementation
    new = lap.get_car_data().add_driver_ahead()
    assert legacy['DistanceToDriverAhead'].median() == pytest.approx(
        new['DistanceToDriverAhead'].median(), abs=10
    )
