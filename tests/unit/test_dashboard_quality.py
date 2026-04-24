import math

import pandas as pd

from dashboard import _project_data_quality


def test_project_data_quality_treats_nan_coordinates_as_missing():
    project = pd.Series(
        {
            "promoter": "Alpha Hydro",
            "capacity_mw": 55.0,
            "latitude": math.nan,
            "longitude": math.nan,
            "issued_date": "2026-04-01",
            "license_number": "LIC-101",
            "project_type": "ror",
        }
    )

    score, _, missing = _project_data_quality(project)

    assert score < 100.0
    assert "Coordinates present" in missing


def test_project_data_quality_handles_non_numeric_capacity_gracefully():
    project = pd.Series(
        {
            "promoter": "Alpha Hydro",
            "capacity_mw": "not_available",
            "latitude": 27.7123,
            "longitude": 85.324,
            "issued_date": "2026-04-01",
            "license_number": "LIC-102",
            "project_type": "ror",
        }
    )

    score, _, missing = _project_data_quality(project)

    assert "Capacity present" in missing
    assert score < 100.0
