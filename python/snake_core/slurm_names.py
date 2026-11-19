"""Informative Slurm job names for the Slurm executor plugin.

The Slurm executor (snakemake-executor-plugin-slurm) names every job of a run
``<prefix>_<run id>`` and finds its jobs again with ``sacct/squeue --name
<run id>``, so the name cannot differ per job. ``name_slurm_jobs`` changes
both, from the Snakefile (which runs in the same Python process as the
executor):

- each job is submitted as ``<rule>.<wildcard values>.<prefix>``, e.g.
  ``cellranger_multi.d1.25_13_1205.rat-snake_myproject_v1``; array jobs and
  group jobs get ``<rule or group>.<prefix>``;
- job status is looked up for the user's jobs (``sacct/squeue --user``)
  instead of by name. The executor matches the results by job ID, so other
  jobs of the user in that list are ignored.

If the installed plugin does not look the way this module expects, nothing is
changed and jobs keep the executor's own names (a warning says so).
"""

import getpass
import os
import re
import shlex

_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def slurm_job_name(job, prefix, array=False):
    """Return the Slurm job name of a Snakemake job.

    Args:
        job: the Snakemake job (or the first job of an array).
        prefix: ``<pipeline>_<project>``, added at the end.
        array: True for an array job (several wildcard sets, so none is shown).

    Returns:
        ``<rule>.<wildcard values>.<prefix>`` with characters other than
        letters, digits, ``_``, ``.`` and ``-`` replaced by ``_``.
    """
    parts = [f"group_{job.name}" if job.is_group() else job.name]
    if not array and not job.is_group():
        try:
            parts += [str(v) for v in job.wildcards]
        except (AttributeError, TypeError):
            pass
    parts.append(prefix)
    return _UNSAFE.sub("_", ".".join(p for p in parts if p))


def _user():
    return os.environ.get("USER") or getpass.getuser()


def name_slurm_jobs(prefix, logger=None):
    """Patch the Slurm executor so each job's name shows its rule and wildcards.

    Args:
        prefix: ``<pipeline>_<project>``, the end of every job name.
        logger: optional callable(msg, level) for a warning when the plugin
            cannot be patched.

    Returns:
        True if the executor was patched, False otherwise (plugin missing or
        not as expected; jobs then keep the executor's names).
    """
    try:
        import snakemake_executor_plugin_slurm as slurm
    except ImportError:
        return False
    if getattr(slurm, "_snake_core_named", False):
        return True

    def warn(msg):
        if logger:
            logger(msg, "WARN")

    needed = ("get_submit_command", "query_job_status_sacct", "query_job_status_squeue")
    if not all(hasattr(slurm, n) for n in needed):
        warn("Slurm job names: unexpected Slurm executor version; jobs keep its own names")
        return False

    orig_submit = slurm.get_submit_command
    orig_sacct = slurm.query_job_status_sacct
    orig_squeue = slurm.query_job_status_squeue

    # Status queries: by user instead of by run name. Check the plugin's
    # commands look as expected before changing anything.
    def by_user(command, runid):
        old = f"--name {shlex.quote(str(runid))}"
        if old not in command:
            return None
        return command.replace(old, f"--user {shlex.quote(_user())}")

    probe = "probe_0000"
    if by_user(orig_sacct(probe), probe) is None or by_user(orig_squeue(probe), probe) is None:
        warn("Slurm job names: unexpected Slurm executor status command; jobs keep its own names")
        return False

    def sacct(runid):
        return by_user(orig_sacct(runid), runid) or orig_sacct(runid)

    def squeue(runid):
        return by_user(orig_squeue(runid), runid) or orig_squeue(runid)

    def submit(job, params, *args, **kwargs):
        call = orig_submit(job, params, *args, **kwargs)
        runid = params.get("run_uuid") if isinstance(params, dict) else None
        if not runid:
            return call
        old = f"--job-name {shlex.quote(str(runid))}"
        array = "%a" in str(params.get("slurm_logfile", ""))
        new = f"--job-name {shlex.quote(slurm_job_name(job, prefix, array=array))}"
        # unchanged if the plugin builds the call differently; the job is
        # still found, since status is looked up by user
        return call.replace(old, new, 1)

    slurm.get_submit_command = submit
    slurm.query_job_status_sacct = sacct
    slurm.query_job_status_squeue = squeue
    slurm._snake_core_named = True
    return True
