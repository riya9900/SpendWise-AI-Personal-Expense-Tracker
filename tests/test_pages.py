"""Check that the pages and the files they need are served."""
import re

import pytest


@pytest.mark.parametrize("url", ["/", "/transactions"])
def test_page_has_its_parts_and_every_script_loads(client, url):
    html = client.get(url).get_data(as_text=True)
    for part in ('id="add-button"', 'id="editor"', 'id="confirm"', 'id="status"'):
        assert part in html

    files = re.findall(r'(?:src|href)="(/static/[^"]+)"', html)
    assert len(files) >= 8
    for path in files:
        with client.get(path) as response:
            assert response.status_code == 200, path


def test_navigation_marks_the_current_page(client):
    html = client.get("/transactions").get_data(as_text=True)
    assert 'href="/transactions" aria-current="page"' in html
