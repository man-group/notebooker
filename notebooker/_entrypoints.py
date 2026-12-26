import os
import uuid
from typing import Optional

import click

from notebooker import notebook_templates_example
from notebooker.version import __version__
from notebooker.constants import DEFAULT_SERIALIZER, DEFAULT_MAILFROM_ADDRESS, DEFAULT_RUNNING_TIMEOUT
from notebooker.execute_notebook import execute_notebook_entrypoint
from notebooker.serialization import SERIALIZER_TO_CLI_OPTIONS
from notebooker.settings import BaseConfig, SchedulerConfig, WebappConfig
from notebooker.snapshot import snap_latest_successful_notebooks
from notebooker.standalone_scheduler import run_standalone_scheduler
from notebooker.utils.cleanup import delete_old_reports
from notebooker.web.app import main


class NotebookerEntrypoint(click.Group):
    def parse_args(self, ctx, args):
        try:
            serializer_arg = args.index("--serializer-cls")
            serializer = args[serializer_arg + 1]
        except ValueError:
            serializer = DEFAULT_SERIALIZER
        self.params += SERIALIZER_TO_CLI_OPTIONS[serializer].params

        return super().parse_args(ctx, args)


pass_config = click.make_pass_decorator(BaseConfig)


def filesystem_default_value(dirname):
    return os.path.join(os.path.expanduser("~"), ".notebooker", dirname, str(uuid.uuid4()))


@click.group(cls=NotebookerEntrypoint)
@click.version_option(__version__, prog_name="Notebooker")
@click.option("--notebook-kernel-name", default=None, help="The name of the kernel which is running our notebook code.")
@click.option(
    "--output-base-dir",
    default=filesystem_default_value("output"),
    help="The base directory to which we will save our notebook output temporarily. Required by Papermill.",
)
@click.option(
    "--template-base-dir",
    default=filesystem_default_value("templates"),
    help="The base directory to which we will save our notebook templates which have been converted "
    "from .py to .ipynb.",
)
@click.option(
    "--py-template-base-dir",
    default=os.path.dirname(notebook_templates_example.__file__),
    help="The base directory of the git repository which holds the notebook templates as .py files. "
    "If not specified, this will default to the sample directory within notebooker.",
)
@click.option(
    "--py-template-subdir",
    default="",
    help="The subdirectory of the git repository which contains only notebook templates.",
)
@click.option(
    "--notebooker-disable-git",
    "--disable-git",
    default=False,
    is_flag=True,
    help="If selected, notebooker will not try to pull the latest version of python templates from git.",
)
@click.option(
    "--execute-at-origin",
    default=False,
    is_flag=True,
    help="If selected, notebooker set current working directory to absolute path of the notebook to keep it local context available",
)
@click.option(
    "--default-mailfrom", default=DEFAULT_MAILFROM_ADDRESS, help="Set a new value for the default mailfrom setting."
)
@click.option(
    "--running-timeout", default=DEFAULT_RUNNING_TIMEOUT, help="Timeout in minutes for report execution", type=int
)
@click.option(
    "--serializer-cls",
    default=DEFAULT_SERIALIZER,
    help="The serializer class through which we will save the notebook result.",
)
@click.pass_context
def base_notebooker(
    ctx,
    notebook_kernel_name,
    output_base_dir,
    template_base_dir,
    py_template_base_dir,
    py_template_subdir,
    notebooker_disable_git,
    execute_at_origin,
    default_mailfrom,
    running_timeout,
    serializer_cls,
    **serializer_args,
):
    config = BaseConfig(
        SERIALIZER_CLS=serializer_cls,
        SERIALIZER_CONFIG=serializer_args,
        NOTEBOOK_KERNEL_NAME=notebook_kernel_name,
        OUTPUT_DIR=output_base_dir,
        TEMPLATE_DIR=template_base_dir,
        PY_TEMPLATE_BASE_DIR=py_template_base_dir,
        PY_TEMPLATE_SUBDIR=py_template_subdir,
        NOTEBOOKER_DISABLE_GIT=notebooker_disable_git,
        EXECUTE_AT_ORIGIN=execute_at_origin,
        DEFAULT_MAILFROM=default_mailfrom,
        RUNNING_TIMEOUT=running_timeout,
    )
    ctx.obj = config


@base_notebooker.command()
@click.option("--git-repo-base-url", default="", help="Browser URL for the notebook template directory in Git.")
@click.option("--port", default=11828, help="The port upon which the webapp will be running.")
@click.option("--logging-level", default="INFO", help="The logging level. Set to DEBUG for lots of extra info.")
@click.option(
    "--debug",
    default=False,
    is_flag=True,
    help="Enables Flask's DEBUG mode (see https://flask.palletsprojects.com/en/2.0.x/config/#DEBUG). "
    "Also sets TEMPLATES_AUTO_RELOAD to "
    "True (see https://flask.palletsprojects.com/en/2.0.x/config/#TEMPLATES_AUTO_RELOAD).",
)
@click.option(
    "--base-cache-dir",
    default=filesystem_default_value("webcache"),
    help="Where the filesystem-based short-term cache stores its data.",
)
@click.option(
    "--disable-scheduler",
    default=False,
    is_flag=True,
    help="If --disable-scheduler is given, then the scheduling back-end of the webapp will not start up. It will also "
    "not display the scheduler from the front-end of the webapp.",
)
@click.option(
    "--scheduler-management-only",
    default=False,
    is_flag=True,
    help="If --scheduler-management-only is given, the webapp can create/update/delete scheduled jobs but will not "
    "execute them. Use this when running a separate standalone scheduler process.",
)
@click.option(
    "--scheduler-mongo-database",
    default="",
    help="The name of the mongo database which is used for the scheduling back-end. "
    "Defaults to the same as the serializer's mongo database.",
)
@click.option(
    "--scheduler-mongo-collection",
    default="",
    help="The name of the mongo collection within the scheduler-mongo-database which is used for "
    "the scheduling back-end. Defaults to the same as the serializer's mongo collection + '_scheduler'.",
)
@click.option(
    "--readonly-mode",
    default=False,
    is_flag=True,
    help="This mode disables the ability to execute notebooks via REST or the webapp front-end. "
    "Useful if you only want to display results which were e.g. executed by an external application.",
)
@pass_config
def start_webapp(
    config: BaseConfig,
    port,
    git_repo_base_url,
    logging_level,
    debug,
    base_cache_dir,
    disable_scheduler,
    scheduler_management_only,
    scheduler_mongo_database,
    scheduler_mongo_collection,
    readonly_mode,
):
    web_config = WebappConfig.copy_existing(config)
    web_config.PORT = port
    web_config.GIT_REPO_BASE_URL = git_repo_base_url
    web_config.LOGGING_LEVEL = logging_level
    web_config.DEBUG = debug
    web_config.CACHE_DIR = base_cache_dir
    web_config.DISABLE_SCHEDULER = disable_scheduler
    web_config.SCHEDULER_MANAGEMENT_ONLY = scheduler_management_only
    web_config.SCHEDULER_MONGO_DATABASE = scheduler_mongo_database
    web_config.SCHEDULER_MONGO_COLLECTION = scheduler_mongo_collection
    web_config.READONLY_MODE = readonly_mode
    return main(web_config)


@base_notebooker.command()
@click.option("--logging-level", default="INFO", help="The logging level. Set to DEBUG for lots of extra info.")
@click.option(
    "--scheduler-mongo-database",
    default="",
    help="The name of the mongo database which is used for the scheduler. "
    "Defaults to the same as the serializer's mongo database.",
)
@click.option(
    "--scheduler-mongo-collection",
    default="",
    help="The name of the mongo collection for the scheduler. "
    "Defaults to the same as the serializer's mongo collection + '_scheduler'.",
)
@click.option(
    "--liveness-port",
    default=11829,
    type=int,
    help="Port for the standalone scheduler's liveness probe HTTP endpoint. Set to 0 to disable.",
)
@pass_config
def start_scheduler(
    config: BaseConfig, logging_level, scheduler_mongo_database, scheduler_mongo_collection, liveness_port
):
    """
    Start the scheduler as a standalone process.

    Use this when you want to run the scheduler separately from the webapp,
    for example in a Kubernetes deployment where the scheduler can be
    restarted independently.

    The webapp should be started with --scheduler-management-only when
    using a standalone scheduler.
    """
    scheduler_config = SchedulerConfig.copy_existing(config)
    scheduler_config.LOGGING_LEVEL = logging_level
    scheduler_config.SCHEDULER_MONGO_DATABASE = scheduler_mongo_database
    scheduler_config.SCHEDULER_MONGO_COLLECTION = scheduler_mongo_collection
    scheduler_config.LIVENESS_PORT = liveness_port

    return run_standalone_scheduler(scheduler_config)


@base_notebooker.command()
@click.option("--report-name", help="The name of the template to execute, relative to the template directory.")
@click.option(
    "--overrides-as-json", default="{}", help="The parameters to inject into the notebook template, in JSON format."
)
@click.option(
    "--iterate-override-values-of",
    default="",
    help="For the key/values in the overrides, set this to the value of one of the keys to run reports for "
    "each of its values.",
)
@click.option("--report-title", default="", help="A custom title for this notebook. The default is the report_name.")
@click.option("--n-retries", default=3, help="The number of times to retry when executing this notebook.")
@click.option(
    "--job-id",
    default=str(uuid.uuid4()),
    help="The unique job ID for this notebook. Can be non-unique, but note that you will overwrite history.",
)
@click.option("--mailto", default="", help="A comma-separated list of email addresses which will receive results.")
@click.option(
    "--error-mailto",
    default="",
    help="A comma-separated list of email addresses which will receive errors. Deafults to --mailto argument.",
)
@click.option("--email-subject", default="", help="The subject of the email sent on a successful result.")
@click.option("--pdf-output/--no-pdf-output", default=True, help="Whether we generate PDF output or not.")
@click.option("--hide-code/--show-code", default=False, help="Hide code from email and PDF output.")
@click.option(
    "--prepare-notebook-only",
    is_flag=True,
    help='Used for debugging and testing. Whether to actually execute the notebook or just "prepare" it.',
)
@click.option(
    "--scheduler-job-id",
    default=None,
    help="If available, it stores the id of the scheduler job which triggered this execution as part of the report.",
)
@click.option(
    "--mailfrom",
    default=None,
    help="Use this email in the From header of any sent email. If not passed, --default-mailfrom will be used",
)
@click.option(
    "--is-slideshow",
    default=False,
    is_flag=True,
    help="If specified, the notebook template's output will be treated as a Reveal.js slideshow.",
)
@pass_config
def execute_notebook(
    config: BaseConfig,
    report_name,
    overrides_as_json,
    iterate_override_values_of,
    report_title,
    n_retries,
    job_id,
    mailto,
    error_mailto,
    email_subject,
    pdf_output,
    hide_code,
    prepare_notebook_only,
    scheduler_job_id,
    mailfrom,
    is_slideshow,
):
    if report_name is None:
        raise ValueError("Error! Please provide a --report-name.")
    return execute_notebook_entrypoint(
        config,
        report_name,
        overrides_as_json,
        iterate_override_values_of,
        report_title,
        n_retries,
        job_id,
        mailto,
        error_mailto,
        email_subject,
        pdf_output,
        hide_code,
        prepare_notebook_only,
        scheduler_job_id,
        mailfrom,
        is_slideshow=is_slideshow,
    )


@base_notebooker.command()
@click.option("--days", "--days-cutoff", "-d", type=int, required=True, help="Delete reports older than this many days")
@click.option(
    "--report-name", required=False, help="The name of the template to retrieve, relative to the template directory."
)
@click.option("--dry-run", is_flag=True, default=False, help="Show what would be deleted without actually deleting")
@pass_config
def cleanup_old_reports(config: BaseConfig, days: int, report_name: Optional[str], dry_run: bool):
    delete_old_reports(config, days_cutoff=days, report_name=report_name, dry_run=dry_run)


@base_notebooker.command()
@click.option(
    "--report-name", required=True, help="The name of the template to retrieve, relative to the template directory."
)
@pass_config
def snapshot_latest_successful_notebooks(config: BaseConfig, report_name):
    snap_latest_successful_notebooks(config, report_name)


if __name__ == "__main__":
    base_notebooker()
