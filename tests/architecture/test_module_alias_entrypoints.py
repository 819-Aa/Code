"""Compatibility aliases support imports and executable module entrypoints."""

import importlib
import runpy
import subprocess
import sys
from pathlib import Path

import pytest


def test_legacy_rebuild_cli_help_matches_canonical_entrypoint():
    root = Path(__file__).resolve().parents[2]
    results = [
        subprocess.run(
            [sys.executable, "-m", name, "--help"],
            cwd=root, capture_output=True, text=True, timeout=15,
        )
        for name in (
            "food_agent_v2.b1.rebuild", "food_agent_v2.data_pipeline.rebuild"
        )
    ]
    for result in results:
        assert result.returncode == 0, result.stderr
    assert results[0].stdout == results[1].stdout
    assert "--staging-dir" in results[0].stdout


@pytest.mark.parametrize("preload_alias", [False, True])
@pytest.mark.filterwarnings("ignore:.*found in sys.modules.*:RuntimeWarning")
def test_legacy_run_module_preserves_source_filename_and_import_identity(preload_alias):
    if preload_alias:
        importlib.import_module("food_agent_v2.c4.event_notifier")
    canonical = importlib.import_module("food_agent_v2.context.event_notifier")
    namespace = runpy.run_module(
        "food_agent_v2.c4.event_notifier", run_name="alias-entrypoint-test", alter_sys=True
    )
    assert Path(namespace["__file__"]).resolve() == Path(canonical.__file__).resolve()
    # Cached aliases may expose the canonical spec; both parents must resolve identically.
    assert importlib.import_module(namespace["__package__"]) is importlib.import_module(
        "food_agent_v2.context"
    )
    assert importlib.import_module("food_agent_v2.c4.event_notifier") is canonical
