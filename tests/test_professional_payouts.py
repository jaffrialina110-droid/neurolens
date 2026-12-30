import pytest

from modules.professional_payouts import calculate_professional_payout


def test_payout_calculation_deducts_each_component():
    result = calculate_professional_payout(
        gross_minor=10000,
        platform_percent=20,
        gateway_fee_minor=300,
        fx_fee_minor=100,
        tax_withheld_minor=50,
        reserve_minor=150,
    )
    assert result["platform_fee_minor"] == 2000
    assert result["professional_net_minor"] == 7400
    assert result["status"] == "Eligible"


def test_disputed_payout_is_held():
    result = calculate_professional_payout(10000, 20, disputed=True)
    assert result["professional_net_minor"] == 8000
    assert result["status"] == "On hold — dispute"


def test_platform_fee_uses_half_up_rounding():
    result = calculate_professional_payout(5, 50)
    assert result["platform_fee_minor"] == 3
    assert result["professional_net_minor"] == 2


def test_deductions_cannot_create_negative_payout():
    result = calculate_professional_payout(100, 20, gateway_fee_minor=1000)
    assert result["professional_net_minor"] == 0
    assert result["status"] == "No payable balance"


@pytest.mark.parametrize("value", [-1, 1.25, True])
def test_invalid_money_values_are_rejected(value):
    with pytest.raises(ValueError):
        calculate_professional_payout(1000, 20, gateway_fee_minor=value)


@pytest.mark.parametrize("share", [-1, 101, 20.5, True])
def test_invalid_platform_share_is_rejected(share):
    with pytest.raises(ValueError):
        calculate_professional_payout(1000, share)
