from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pipeline"))
from sweflip.round_revision_export import main
if __name__ == "__main__": main(default_package=HERE)
