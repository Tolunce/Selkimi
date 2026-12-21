"""Start Selkimi without cloud quota polling, cloud composition or external inference."""
import os
import runpy
from pathlib import Path

os.environ["SELKIMI_LOCAL_ONLY"]="1"
runpy.run_path(str(Path(__file__).with_name("main.pyw")),run_name="__main__")
