# Data refresh: start, follow and cancel runs of pl_orchestrate (Focus ingestion, then dbt) in Azure Data Factory.
# The factory is the one in DATA_FACTORY_ID. server.py uses only start, status, recent and cancel, which return plain text.
# Every guardrail reads the factory's run history, so the server keeps no state of its own.
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone

from azure.identity import AzureCliCredential, ManagedIdentityCredential
from azure.mgmt.core.tools import parse_resource_id
from azure.mgmt.datafactory import DataFactoryManagementClient

PIPELINE = "pl_orchestrate"
COOLDOWN = timedelta(minutes=30)  # after a successful run; a failed or cancelled run can be retried at once
DAILY_CAP = 10  # manual runs in any 24 hours, including runs started by hand in ADF Studio
IST = timezone(timedelta(hours=5, minutes=30), "IST")
RUNNING = {"Queued", "InProgress", "Canceling"}
# pl_orchestrate's activities, by the step a business owner would recognise. Anything else is part of dbt.
STEPS = {"precheck_sqlserver": "checking the connection to Focus", "run_ingestion": "copying data from Focus to Cloud (ADF)"}
DBT_STEP = "Cleaning raw data (dbt)"

log = logging.getLogger(__name__)

factory = parse_resource_id(os.environ["DATA_FACTORY_ID"])
rg, name = factory["resource_group"], factory["name"]
# Signs in with az login locally, or as the managed identity in AZURE_CLIENT_ID when hosted (as sql_engine.py does).
client_id = os.environ.get("AZURE_CLIENT_ID")
credential = ManagedIdentityCredential(client_id=client_id) if client_id else AzureCliCredential()
adf = DataFactoryManagementClient(credential, factory["subscription"])
start_lock = threading.Lock()  # two start requests at once can't both pass the checks


def _time(t: datetime) -> str:
    return t.astimezone(IST).strftime("%d %b %H:%M IST")


def _minutes(a: datetime, b: datetime) -> str:
    return f"{max(1, round((b - a).total_seconds() / 60))} min"


def _runs(since: timedelta) -> list:
    """pl_orchestrate runs updated in the last `since`, newest first."""
    now = datetime.now(timezone.utc)
    result = adf.pipeline_runs.query_by_factory(rg, name, {
        "lastUpdatedAfter": now - since,
        "lastUpdatedBefore": now,
        "filters": [{"operand": "PipelineName", "operator": "Equals", "values": [PIPELINE]}],
        "orderBy": [{"orderBy": "RunStart", "order": "DESC"}],
    })
    return result.value


def _activities(run) -> list:
    return adf.activity_runs.query_by_pipeline_run(rg, name, run.run_id, {
        "lastUpdatedAfter": run.run_start - timedelta(minutes=1),
        "lastUpdatedBefore": datetime.now(timezone.utc) + timedelta(minutes=1),
    }).value


def _step(activity_name: str) -> str:
    return STEPS.get(activity_name, DBT_STEP)


def _short_error(message: str) -> str:
    """The first sentence of ADF's error, without its type names and connection details."""
    found = re.search(r"Message=([^.]*)", message)
    return (found.group(1) if found else message.split("\n")[0])[:200].strip()


def _how(run) -> str:
    return "scheduled" if run.invoked_by.invoked_by_type == "ScheduleTrigger" else "by hand"


def _describe(run) -> str:
    head = f"Data refresh {run.run_id} ({_how(run)}, started {_time(run.run_start)})"
    if run.status in RUNNING:
        latest = max(_activities(run), key=lambda a: a.activity_run_start, default=None)
        step = _step(latest.activity_name) if latest else "starting"
        so_far = _minutes(run.run_start, datetime.now(timezone.utc))
        if run.status == "Canceling":
            return f"{head} is being cancelled, {so_far} after it started."
        return f"{head} is running: {step}, {so_far} so far. A full refresh takes about 5 minutes."
    took = _minutes(run.run_start, run.run_end)
    if run.status == "Succeeded":
        return f"{head} finished at {_time(run.run_end)} after {took}. The data is up to date as of then."
    if run.status == "Cancelled":
        return f"{head} was cancelled at {_time(run.run_end)}. The data was not refreshed."
    failed = [a for a in _activities(run) if a.status == "Failed"]
    if not failed:
        return f"{head} failed at {_time(run.run_end)}: {_short_error(run.message or '')}"
    first = min(failed, key=lambda a: a.activity_run_start)
    return f"{head} failed at {_time(run.run_end)} while {_step(first.activity_name)}: {_short_error(first.error.get('message', ''))}"


def _refusal(runs: list) -> str | None:
    """Why a new run can't start now, or None."""
    now = datetime.now(timezone.utc)
    running = [r for r in runs if r.status in RUNNING]
    if running:
        return "Not started: a refresh is already running. " + _describe(running[0])
    done = [r for r in runs if r.status == "Succeeded"]
    if done and now - done[0].run_end < COOLDOWN:
        return (f"Not started: the data was last refreshed at {_time(done[0].run_end)}. "
                f"The next refresh can start after {_time(done[0].run_end + COOLDOWN)}.")
    manual = [r for r in runs if r.invoked_by.invoked_by_type == "Manual" and now - r.run_start < timedelta(hours=24)]
    if len(manual) >= DAILY_CAP:
        return (f"Not started: {DAILY_CAP} refreshes have been started by hand in the last 24 hours, the most allowed. "
                f"The next one can start after {_time(manual[DAILY_CAP - 1].run_start + timedelta(hours=24))}.")
    return None


def start() -> str:
    with start_lock:
        refusal = _refusal(_runs(timedelta(hours=24)))
        if refusal:
            log.info("data refresh refused: %s", refusal)
            return refusal
        run_id = adf.pipelines.create_run(rg, name, PIPELINE).run_id
    log.info("data refresh started: %s", run_id)
    return f"Data refresh {run_id} started. It takes about 5 minutes; ask for its status to follow it."


def status(run_id: str | None) -> str:
    if run_id:
        run = adf.pipeline_runs.get(rg, name, run_id)
        if run.pipeline_name != PIPELINE:
            return f"Run {run_id} is not a data refresh."
        return _describe(run)
    runs = _runs(timedelta(days=7))
    return _describe(runs[0]) if runs else "No data refresh has run in the last 7 days."


def recent(limit: int) -> str:
    runs = _runs(timedelta(days=7))[:limit]
    if not runs:
        return "No data refresh has run in the last 7 days."
    lines = []
    for r in runs:
        end = f", ended {_time(r.run_end)}" if r.run_end else ""
        lines.append(f"- {_time(r.run_start)} ({_how(r)}): {r.status}{end}. Run ID {r.run_id}")
    return "Data refreshes in the last 7 days, newest first:\n" + "\n".join(lines)


def cancel(run_id: str | None) -> str:
    if run_id:
        run = adf.pipeline_runs.get(rg, name, run_id)
        if run.pipeline_name != PIPELINE:
            return f"Not cancelled: run {run_id} is not a data refresh."
    else:
        running = [r for r in _runs(timedelta(hours=24)) if r.status in RUNNING]
        if not running:
            return "No data refresh is running, so there is nothing to cancel."
        run = running[0]
    if run.status not in RUNNING:
        return "Not cancelled: " + _describe(run)
    latest = max(_activities(run), key=lambda a: a.activity_run_start, default=None)
    # Recursive, so the ingestion pipeline stops too. A dbt job that has started is not stopped.
    adf.pipeline_runs.cancel(rg, name, run.run_id, is_recursive=True)
    log.info("data refresh cancelled: %s", run.run_id)
    note = ""
    if latest and _step(latest.activity_name) == DBT_STEP:
        note = " The data marts were already being rebuilt; that last step finishes on its own in about a minute."
    return f"Data refresh {run.run_id} is being cancelled.{note}"
