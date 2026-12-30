import datetime

from mock import MagicMock, patch, sentinel

import notebooker.utils.results as results
from notebooker import constants


def test_get_latest_job_results():
    serializer = MagicMock()
    serializer.get_latest_job_id_for_name_and_params.return_value = sentinel.latest_job_id
    with patch("notebooker.utils.results._get_job_results", return_value=sentinel.result) as get_results:
        result = results.get_latest_job_results(
            sentinel.report_name, sentinel.report_params, serializer, sentinel.retrying, sentinel.ignore_cache
        )
    assert result == sentinel.result
    get_results.assert_called_once_with(
        sentinel.latest_job_id, sentinel.report_name, serializer, sentinel.retrying, sentinel.ignore_cache
    )
    serializer.get_latest_job_id_for_name_and_params.assert_called_once_with(
        sentinel.report_name, sentinel.report_params, None
    )


def test_missing_latest_job_results():
    serializer = MagicMock()
    serializer.get_latest_job_id_for_name_and_params.return_value = None
    with patch("notebooker.utils.results._get_job_results") as get_results:
        result = results.get_latest_job_results(
            sentinel.report_name, sentinel.report_params, serializer, sentinel.retrying, sentinel.ignore_cache
        )
    get_results.assert_not_called()
    assert isinstance(result, constants.NotebookResultError)
    assert result.report_name == sentinel.report_name
    assert result.job_id is None
    assert result.overrides == sentinel.report_params


def test_get_results_from_name_and_params():
    job_id_func = MagicMock()
    job_id_func.return_value = sentinel.latest_job_id
    with patch("notebooker.utils.results._get_job_results", return_value=sentinel.result) as get_results:
        result = results._get_results_from_name_and_params(
            job_id_func,
            sentinel.report_name,
            sentinel.report_params,
            sentinel.serializer,
            sentinel.retrying,
            sentinel.ignore_cache,
        )
    assert result == sentinel.result
    get_results.assert_called_once_with(
        sentinel.latest_job_id, sentinel.report_name, sentinel.serializer, sentinel.retrying, sentinel.ignore_cache
    )
    job_id_func.assert_called_once_with(sentinel.report_name, sentinel.report_params, None)


def test_get_results_from_name_and_params_as_of():
    job_id_func = MagicMock()
    job_id_func.return_value = sentinel.latest_job_id
    with patch("notebooker.utils.results._get_job_results", return_value=sentinel.result) as get_results:
        result = results._get_results_from_name_and_params(
            job_id_func,
            sentinel.report_name,
            sentinel.report_params,
            sentinel.serializer,
            sentinel.retrying,
            sentinel.ignore_cache,
            sentinel.as_of,
        )
    assert result == sentinel.result
    get_results.assert_called_once_with(
        sentinel.latest_job_id, sentinel.report_name, sentinel.serializer, sentinel.retrying, sentinel.ignore_cache
    )
    job_id_func.assert_called_once_with(sentinel.report_name, sentinel.report_params, sentinel.as_of)


@patch("notebooker.utils.results._get_results_from_name_and_params")
def test_get_latest_successful_job_results(_get_results_from_name_and_params):
    serializer = MagicMock()
    results.get_latest_successful_job_results(
        sentinel.report_name, sentinel.report_params, serializer, sentinel.retrying, sentinel.ignore_cache
    )

    _get_results_from_name_and_params.assert_called_once_with(
        serializer.get_latest_successful_job_id_for_name_and_params,
        sentinel.report_name,
        sentinel.report_params,
        serializer,
        sentinel.retrying,
        sentinel.ignore_cache,
        None,
    )


@patch("notebooker.utils.results._get_results_from_name_and_params")
def test_get_latest_successful_job_results_as_of(_get_results_from_name_and_params):
    serializer = MagicMock()
    results.get_latest_successful_job_results(
        sentinel.report_name,
        sentinel.report_params,
        serializer,
        sentinel.retrying,
        sentinel.ignore_cache,
        sentinel.as_of,
    )

    _get_results_from_name_and_params.assert_called_once_with(
        serializer.get_latest_successful_job_id_for_name_and_params,
        sentinel.report_name,
        sentinel.report_params,
        serializer,
        sentinel.retrying,
        sentinel.ignore_cache,
        sentinel.as_of,
    )


@patch("notebooker.utils.results._get_job_results")
def test_get_latest_successful_job_results_all_params(_get_job_results):
    serializer = MagicMock()
    serializer.get_latest_successful_job_ids_for_name_all_params.return_value = [sentinel.job_id]
    _get_job_results.return_value = sentinel.results
    res = results.get_latest_successful_job_results_all_params(
        sentinel.report_name, serializer, sentinel.retrying, sentinel.ignore_cache
    )
    all_results = [r for r in res]
    serializer.get_latest_successful_job_ids_for_name_all_params.assert_called_once_with(sentinel.report_name)
    _get_job_results.assert_called_once_with(
        sentinel.job_id, sentinel.report_name, serializer, sentinel.retrying, sentinel.ignore_cache
    )
    assert len(all_results) == 1
    assert all_results[0] == sentinel.results


def _report_stats(latest_run, count=1):
    return {"count": count, "latest_run": latest_run, "scheduler_runs": 0}


def test_get_count_and_latest_time_per_report_keeps_reports_differing_only_by_case():
    now = datetime.datetime.now()
    serializer = MagicMock()
    serializer.get_count_and_latest_time_per_report.return_value = {
        "Cowsay": _report_stats(now - datetime.timedelta(hours=2), count=3),
        "cowsay": _report_stats(now - datetime.timedelta(hours=1), count=5),
        "other_report": _report_stats(now),
    }
    output = results.get_count_and_latest_time_per_report(serializer, None)
    by_name = {stats["report_name"]: stats for stats in output.values()}
    assert set(by_name) == {"Cowsay", "cowsay", "other_report"}
    assert len(output) == 3
    assert by_name["Cowsay"]["count"] == 3
    assert by_name["cowsay"]["count"] == 5


def test_get_count_and_latest_time_per_report_keeps_folder_structure_when_disambiguating():
    now = datetime.datetime.now()
    serializer = MagicMock()
    serializer.get_count_and_latest_time_per_report.return_value = {
        "team/my_report": _report_stats(now - datetime.timedelta(hours=1)),
        "team/my report": _report_stats(now),
    }
    output = results.get_count_and_latest_time_per_report(serializer, "team/")
    assert len(output) == 2
    assert sorted(stats["report_name"] for stats in output.values()) == ["team/my report", "team/my_report"]
    # The display key keeps its folder structure, which the front page uses to place the card.
    assert all(key.count("/") == 1 for key in output)


def test_get_count_and_latest_time_per_report_titleises_unambiguous_names():
    serializer = MagicMock()
    serializer.get_count_and_latest_time_per_report.return_value = {"my_report": _report_stats(datetime.datetime.now())}
    output = results.get_count_and_latest_time_per_report(serializer, None)
    assert list(output) == ["My Report"]
    assert output["My Report"]["report_name"] == "my_report"
