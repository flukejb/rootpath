"""Settings. The app's display name lives here and nowhere else."""
import os
from pathlib import Path

APP_NAME = os.environ.get("APP_NAME", "RootPath")
TAGLINE = "From your first command down to the packet filter."

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"
LAB_DIR = ROOT / "lab"
WEB_DIR = ROOT / "web"

PORT = int(os.environ.get("LAB_PORT", "4600"))
DATA_DIR = Path(
    os.environ.get("LAB_DATA_DIR")
    or Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "rootpath"
)
# Set to 1 only behind a proxy that adds HTTPS and a login, such as deploy/aws.
BEHIND_PROXY = os.environ.get("LAB_BEHIND_PROXY") == "1"
CONTAINER = os.environ.get("LAB_CONTAINER", "rootpath")
IMAGE = "localhost/rootpath"
