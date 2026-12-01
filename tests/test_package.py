import llp


def test_application_package_can_be_imported() -> None:
    assert llp.__name__ == "llp"
