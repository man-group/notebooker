import pytest
from flask import render_template_string

from notebooker.settings import WebappConfig
from notebooker.web.app import create_app
from notebooker.web.utils import get_all_possible_templates


@pytest.mark.parametrize("base_url", ["", "file:///tmp", "https://[", "https://example.org/repo/blob/main/templates/"])
def test_template_links(tmp_path, base_url):
    folder = tmp_path / "Team A"
    folder.mkdir()
    (folder / "sales#1.py").touch()
    (folder / "summary.ipynb").touch()
    config = WebappConfig(PY_TEMPLATE_BASE_DIR=str(tmp_path), GIT_REPO_BASE_URL=base_url)
    app = create_app(config)
    app.config.from_object(config)
    with app.test_request_context():
        html = render_template_string(
            '{% import "header.html" as header %}{{ header.sidebar(reports) }}',
            reports=get_all_possible_templates(),
        )
    assert "run_report/Team A/summary" in html
    if base_url.startswith("https://example.org"):
        assert f'href="{base_url}"' in html
        assert f'href="{base_url}Team%20A/sales%231.py"' in html
        assert f'href="{base_url}Team%20A/summary.ipynb"' in html
    else:
        assert "notebooker.readthedocs.io" in html
        assert "View source" not in html
