import os
import subprocess
import sys

NAMES = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def limits(environment):
    code = f"import os, cycling_ratings; print(*(os.environ[name] for name in {NAMES!r}))"
    found = subprocess.run(
        [sys.executable, "-c", code], env=environment, capture_output=True, text=True, check=True
    )
    return found.stdout.split()


def test_a_process_that_imports_the_package_computes_on_one_thread():
    environment = {key: value for key, value in os.environ.items() if key not in NAMES}

    assert limits(environment) == ["1"] * len(NAMES)


def test_a_limit_set_by_hand_is_kept():
    environment = {**os.environ, "OPENBLAS_NUM_THREADS": "4"}

    assert limits(environment)[0] == "4"
