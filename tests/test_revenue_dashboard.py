import pytest

from modules.revenue_dashboard import split_amount_minor


def test_split_amount_uses_integer_minor_units():
    assert split_amount_minor(10001, 20) == {
        "gross_minor": 10001,
        "platform_minor": 2000,
        "professional_minor": 8001,
    }


def test_split_amount_rounds_half_up():
    assert split_amount_minor(5, 50)["platform_minor"] == 3


@pytest.mark.parametrize("gross", [-1, 1.5, True])
def test_split_rejects_invalid_gross_amount(gross):
    with pytest.raises(ValueError):
        split_amount_minor(gross, 20)


@pytest.mark.parametrize("percent", [-1, 101, 20.5, True])
def test_split_rejects_invalid_percentage(percent):
    with pytest.raises(ValueError):
        split_amount_minor(100, percent)
