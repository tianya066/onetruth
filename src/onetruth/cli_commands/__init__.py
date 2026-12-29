"""ott 子命令实现包（由 cli.py 按功能拆分）。"""

from .core import cmd_casegen, cmd_do, cmd_ingest, cmd_init, cmd_report, cmd_run, cmd_trace
from .insight import cmd_data, cmd_logs, cmd_predict, cmd_regress, cmd_review, cmd_skillopt
from .platform import cmd_chain, cmd_compile, cmd_diff, cmd_serve, cmd_site
from .quality import cmd_caps, cmd_eval, cmd_locator, cmd_secure, cmd_status
from .targets import (
    cmd_a11y,
    cmd_app,
    cmd_db,
    cmd_mp,
    cmd_perf,
    cmd_run_h5,
    cmd_run_unified,
    cmd_run_web,
)

__all__ = ['cmd_a11y', 'cmd_app', 'cmd_caps', 'cmd_casegen', 'cmd_chain', 'cmd_compile', 'cmd_data', 'cmd_db', 'cmd_diff', 'cmd_do', 'cmd_eval', 'cmd_ingest', 'cmd_init', 'cmd_locator', 'cmd_logs', 'cmd_mp', 'cmd_perf', 'cmd_predict', 'cmd_regress', 'cmd_report', 'cmd_review', 'cmd_run', 'cmd_run_h5', 'cmd_run_unified', 'cmd_run_web', 'cmd_secure', 'cmd_serve', 'cmd_site', 'cmd_skillopt', 'cmd_status', 'cmd_trace']
