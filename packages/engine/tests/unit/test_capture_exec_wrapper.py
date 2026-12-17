import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell wrapper; runs on Linux CI and in Lambda")

WRAPPER = Path(__file__).resolve().parents[2] / "kasauti" / "capture" / "lambda_exec_wrapper.sh"
RUNTIME = (
    sys.executable,
    "-c",
    "import json, os, sys; "
    "print(json.dumps([sys.argv[1:], os.getenv('PYTHONPATH'), os.getenv('NEXT_WRAPPER_RAN')]))",
    "an argument with spaces",
    "",
    "$literal",
)


@pytest.fixture
def wrapper_env():
    env = os.environ.copy()
    for variable in ("KASAUTI_NEXT_WRAPPER", "KASAUTI_CAPTURE_SHIM_DIR", "PYTHONPATH", "NEXT_WRAPPER_RAN"):
        env.pop(variable, None)
    return env


def test_wrapper_preserves_runtime_arguments_and_existing_python_path(wrapper_env):
    wrapper_env["KASAUTI_CAPTURE_SHIM_DIR"] = "/opt/capture shim"
    wrapper_env["PYTHONPATH"] = "/var/runtime:/opt/python"
    result = subprocess.run([WRAPPER, *RUNTIME], env=wrapper_env, capture_output=True, text=True, check=True)

    assert json.loads(result.stdout) == [
        ["an argument with spaces", "", "$literal"],
        "/opt/capture shim:/var/runtime:/opt/python",
        None,
    ]


def test_wrapper_executes_next_wrapper_with_the_runtime_arguments(wrapper_env, tmp_path):
    next_wrapper = tmp_path / "next wrapper"
    next_wrapper.write_text('#!/bin/sh\nexport NEXT_WRAPPER_RAN=yes\nexec "$@"\n')
    next_wrapper.chmod(0o755)
    wrapper_env["KASAUTI_NEXT_WRAPPER"] = str(next_wrapper)
    wrapper_env["KASAUTI_CAPTURE_SHIM_DIR"] = "/opt/capture"
    result = subprocess.run([WRAPPER, *RUNTIME], env=wrapper_env, capture_output=True, text=True, check=True)

    assert json.loads(result.stdout) == [
        ["an argument with spaces", "", "$literal"],
        "/opt/capture",
        "yes",
    ]


def test_empty_settings_keep_path_absent_and_runtime_exit_code(wrapper_env):
    wrapper_env["KASAUTI_NEXT_WRAPPER"] = ""
    wrapper_env["KASAUTI_CAPTURE_SHIM_DIR"] = ""
    result = subprocess.run([WRAPPER, *RUNTIME], env=wrapper_env, capture_output=True, text=True, check=True)

    assert json.loads(result.stdout)[1:] == [None, None]
    result = subprocess.run([WRAPPER, "/bin/sh", "-c", "exit 23"], env=wrapper_env, check=False)
    assert result.returncode == 23


def test_next_wrapper_failure_is_preserved(wrapper_env, tmp_path):
    next_wrapper = tmp_path / "broken-wrapper"
    next_wrapper.write_text("#!/bin/sh\nexit 31\n")
    next_wrapper.chmod(0o755)
    wrapper_env["KASAUTI_NEXT_WRAPPER"] = str(next_wrapper)

    result = subprocess.run([WRAPPER, *RUNTIME], env=wrapper_env, capture_output=True, check=False)

    assert result.returncode == 31
    assert not result.stdout


def test_missing_runtime_command_fails_with_a_diagnostic(wrapper_env):
    result = subprocess.run([WRAPPER], env=wrapper_env, capture_output=True, text=True, check=False)

    assert result.returncode == 64
    assert "requires a runtime command" in result.stderr


def test_self_chain_through_symlink_is_rejected(wrapper_env, tmp_path):
    alias = tmp_path / "wrapper-alias"
    alias.symlink_to(WRAPPER)
    wrapper_env["KASAUTI_NEXT_WRAPPER"] = str(alias)

    result = subprocess.run([WRAPPER, *RUNTIME], env=wrapper_env, capture_output=True, text=True, check=False)

    assert result.returncode == 64
    assert "points to the Kasauti exec wrapper" in result.stderr


def test_relative_next_wrapper_is_rejected(wrapper_env):
    wrapper_env["KASAUTI_NEXT_WRAPPER"] = "next-wrapper"
    result = subprocess.run([WRAPPER, *RUNTIME], env=wrapper_env, capture_output=True, text=True, check=False)

    assert result.returncode == 64
    assert "must be an absolute path" in result.stderr
