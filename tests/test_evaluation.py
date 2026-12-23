import pytest
from scripts.evaluate import evaluate, synthetic
from scripts.accuracy import compare


def test_chronology_and_missing():
    df = synthetic().iloc[:1600].copy()
    df.loc[1,"temperature_c"] = float("nan")
    report = evaluate(df)
    assert report["train_normal"] == 799 and report["hours"] == 1
    assert report["fnr"] is None
    df.loc[2,"source"] = "hardware"
    with pytest.raises(ValueError):
        evaluate(df)


def test_reference_zero():
    result = compare([dict(sensor="A",reference=0,measured=.1)])["A"]
    assert result["mae"] == .1 and result["pairs"][0]["percent_error"] is None
