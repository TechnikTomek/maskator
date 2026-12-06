import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "engine"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from maskator_engine.rpc import Engine  # noqa: E402

PASSWORD = "bardzo-tajne-haslo"


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    import make_samples

    out = tmp_path_factory.mktemp("samples")
    make_samples.OUT = str(out)
    make_samples.make_txt()
    make_samples.make_csv()
    make_samples.make_xlsx()
    make_samples.make_docx()
    make_samples.make_pptx()
    make_samples.make_pdf()
    return {"dir": str(out), "facts": make_samples.FACTS}


@pytest.fixture
def engine(tmp_path):
    eng = Engine(str(tmp_path / "data"))
    eng.vault_init(PASSWORD)
    yield eng
    eng.vault.close()


@pytest.fixture
def work(tmp_path, samples):
    d = tmp_path / "work"
    shutil.copytree(samples["dir"], d)
    return str(d)
