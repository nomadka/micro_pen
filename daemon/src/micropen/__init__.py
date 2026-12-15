"""micro pen daemon package."""

__version__ = "0.1.0"

from .paths import attachments_dir, data_dir, profile_dir, profile_path

__all__ = [
    "attachments_dir",
    "data_dir",
    "profile_dir",
    "profile_path",
]
