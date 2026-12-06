"""ONE TRUTH (OTT) - an auditable, project-agnostic test platform."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _distribution_version

try:
    # Single source of truth: pyproject.toml. Never hardcode a second copy here.
    __version__ = _distribution_version("onetruth")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0+source"

STATES = (
    "PASS",
    "FAIL",
    "BLOCKED",
    "NOT_RUN",
    "OBSERVATION",
    "NON_DEFECT",
    "KNOWN_GAP",
)

STATE_ZH = {
    "PASS": "通过",
    "FAIL": "失败",
    "BLOCKED": "阻塞",
    "NOT_RUN": "未执行",
    "OBSERVATION": "观察项",
    "NON_DEFECT": "非缺陷",
    "KNOWN_GAP": "已知缺口",
}
