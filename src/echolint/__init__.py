"""Find wording that repeats across a whole set of texts when nobody meant it to."""

__version__ = "0.1.0"

from .config import Config, load_config
from .findings import Example, Finding, Kind, Report, Section, SetAside
from .records import Record
from .scan import scan
from .settings import PROFILES, CustomRule, Settings, settings_for

__all__ = [
    "PROFILES",
    "Config",
    "CustomRule",
    "Example",
    "Finding",
    "Kind",
    "Record",
    "Report",
    "Section",
    "SetAside",
    "Settings",
    "__version__",
    "load_config",
    "scan",
    "settings_for",
]
