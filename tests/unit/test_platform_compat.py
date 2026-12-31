import os
import subprocess
import sys
import sysconfig
import textwrap

import nbformat

from notebooker.execute_notebook import _notebooker_cli_path

NON_ASCII_TEXT = "naïve café – ünïcode ✓"


def test_notebooker_cli_path_uses_the_scripts_directory_of_the_environment():
    # 'bin' on POSIX, 'Scripts' on Windows - never a hardcoded 'bin'
    assert _notebooker_cli_path() == os.path.join(sysconfig.get_path("scripts"), "notebooker-cli")


def test_ipython_to_html_reads_notebooks_as_utf8_whatever_the_locale(tmp_path):
    # nbformat writes notebooks as UTF-8, but open() without an encoding uses the locale encoding (e.g. cp1252 on
    # Windows). Run in a subprocess with the locale encoding forced to ASCII to make that visible on any platform.
    nb = nbformat.v4.new_notebook()
    nb.cells.append(nbformat.v4.new_markdown_cell(NON_ASCII_TEXT))
    ipynb_path = str(tmp_path / "unicode.ipynb")
    nbformat.write(nb, ipynb_path)

    script = textwrap.dedent(
        """
        import sys
        from notebooker.utils.conversion import ipython_to_html

        html, _ = ipython_to_html(sys.argv[1], "job_id")
        assert {text!a} in html, "markdown cell missing from the rendered html"
        """
    ).format(text=NON_ASCII_TEXT)
    env = dict(os.environ, PYTHONUTF8="0", PYTHONCOERCECLOCALE="0", LC_ALL="C", PYTHONIOENCODING="utf-8")
    result = subprocess.run(
        [sys.executable, "-c", script, ipynb_path],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    assert result.returncode == 0, result.stderr
