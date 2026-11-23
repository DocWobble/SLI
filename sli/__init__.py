"""Local agent lineage instrument."""
from pathlib import Path
import hashlib
SOURCE_FILES={p.name:p.read_bytes() for p in Path(__file__).parent.iterdir() if p.suffix in ('.py','.html')}

def verify_sources():
    for name,data in SOURCE_FILES.items():
        if (Path(__file__).parent/name).read_bytes()!=data:
            raise ValueError('Controller source changed during execution: '+name)
