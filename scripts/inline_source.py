#!/usr/bin/env python3
"""Print the service as the one file an inline module needs: layout.py and module/loading.py joined, with the class name and MODEL line of the template that the new inline module came with.
usage: inline_source.py TEMPLATE.py > service.py      (TEMPLATE.py: the class line and the MODEL line of the new module's source, indentation kept)"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def bundle(template):
    cls, model = re.search(r"^class (\w+)\(", template, re.M), re.search(r"^\s+MODEL: ClassVar\[Model\] = .*$", template, re.M)
    if not cls or not model:
        sys.exit("the template has no class or no MODEL line")
    layout, service = (ROOT / "layout.py").read_text(), (ROOT / "module" / "loading.py").read_text(); head, body = service.split("import layout as L\n"); layout = re.sub(r'\A""".*?"""\n', "", layout, flags=re.S); names = sorted(set(re.findall(r"\bL\.([A-Za-z_]\w*)", body)))
    body = re.sub(r"^class Loading\(", f"class {cls.group(1)}(", body, count=1, flags=re.M); body = re.sub(r"^\s+MODEL: ClassVar\[Model\] = .*$", lambda _: model.group(0), body, count=1, flags=re.M)
    space = "from types import SimpleNamespace\n"; layout = re.sub(r"^import (random|numpy as np)\n", "", layout, flags=re.M); inner = "\n".join("    " + x if x.strip() else "" for x in layout.strip().splitlines())
    return f"{head.rstrip()}\n{space}\n\ndef _layout():\n{inner}\n    return SimpleNamespace(**locals())\n\n\nL = _layout()\n# uses: {', '.join(names)}\n{body}"


if __name__ == "__main__":
    sys.stdout.write(bundle(Path(sys.argv[1]).read_text()))
