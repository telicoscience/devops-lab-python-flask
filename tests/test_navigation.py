import pytest

from application import create_app
from conftest import MockConfig


@pytest.mark.parametrize("off", [True, False])
def test_shared_nav(off):
    class UI(MockConfig):
        OPERATOR_HASH = "fixture"
        DISABLE_CONSOLE = off
        DISABLE_DEMO = off

    c = create_app(UI).test_client()
    paths = ["/", "/status"] + ([] if off else ["/demo", "/admin/login"])
    for path in paths:
        page = c.get(path, headers={"Accept": "text/html"})
        assert page.status_code == 200
        assert b'Skip to main content' in page.data
        assert b'aria-current="page"' in page.data
        for href in (b'href="/demo"', b'href="/admin"'):
            assert (href in page.data) == (not off)
