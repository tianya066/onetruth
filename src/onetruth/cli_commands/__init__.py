"""ott 子命令实现包（由 cli.py 按功能拆分）。"""

from .core import cmd_init, cmd_ingest, cmd_casegen, cmd_run, cmd_report, cmd_trace, cmd_do
from .quality import cmd_secure, cmd_status, cmd_eval, cmd_caps, cmd_locator
from .targets import cmd_run_web, cmd_run_h5, cmd_mp, cmd_perf, cmd_db, cmd_a11y, cmd_app, cmd_run_unified
from .insight import cmd_predict, cmd_logs, cmd_data, cmd_review, cmd_regress, cmd_skillopt
from .platform import cmd_site, cmd_compile, cmd_chain, cmd_serve, cmd_diff

__all__ = ['cmd_init', 'cmd_ingest', 'cmd_casegen', 'cmd_run', 'cmd_report', 'cmd_trace', 'cmd_do', 'cmd_secure', 'cmd_status', 'cmd_eval', 'cmd_caps', 'cmd_locator', 'cmd_run_web', 'cmd_run_h5', 'cmd_mp', 'cmd_perf', 'cmd_db', 'cmd_a11y', 'cmd_app', 'cmd_run_unified', 'cmd_predict', 'cmd_logs', 'cmd_data', 'cmd_review', 'cmd_regress', 'cmd_skillopt', 'cmd_site', 'cmd_compile', 'cmd_chain', 'cmd_serve', 'cmd_diff']
