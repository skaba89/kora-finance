"""Les exceptions SCA (`docs/securite/EXCEPTIONS_SCA.md`) ne survivent pas à leur cause.

Chaque exception vise une version précise : si elle n'est plus installée (correctif
publié et pris), l'exception doit être retirée du Makefile et du registre.
"""

import re
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXCEPTIONS = {"GHSA-rr9w-vmjp-9cg9": ("pillow", "13.0.0", date(2027, 1, 22))}


def test_exceptions_sca_alignees_et_encore_justifiees() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    line = re.search(r"^SCA_EXCEPTIONS :=(.*)$", makefile, re.MULTILINE)
    assert line is not None
    ignored = set(re.findall(r"--ignore-vuln (\S+)", line.group(1)))
    register = (ROOT / "docs/securite/EXCEPTIONS_SCA.md").read_text(encoding="utf-8")
    assert ignored == set(EXCEPTIONS)
    for identifier, (package, vulnerable, review) in EXCEPTIONS.items():
        assert identifier in register
        assert version(package) == vulnerable, (
            f"{package} n'est plus en {vulnerable} : retirer l'exception {identifier}"
        )
        assert datetime.now(UTC).date() <= review, f"exception {identifier} à réexaminer"
