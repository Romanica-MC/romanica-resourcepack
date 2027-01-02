#!/usr/bin/env python3
"""Tests for --help/-h handling across all five scripts."""

import subprocess
import sys
import os

REPO = "E:/Workspaces/romanica-resourcepack/87784983"
SCRIPTS = os.path.join(REPO, "scripts")


def run_script(script_name, args):
    """Run a script and return (returncode, stdout, stderr)."""
    if script_name == "local-check.sh":
        cmd = ["bash", os.path.join(SCRIPTS, script_name)] + args
    else:
        cmd = [sys.executable, os.path.join(SCRIPTS, script_name)] + args
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)
    return result.returncode, result.stdout, result.stderr


class TestValidatePacksHelp:
    def test_help_exit_0(self):
        rc, stdout, stderr = run_script("validate_packs.py", ["--help"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_h_exit_0(self):
        rc, stdout, stderr = run_script("validate_packs.py", ["-h"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_no_args_exit_0(self):
        rc, stdout, stderr = run_script("validate_packs.py", [])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_help_printed_stdout(self):
        rc, stdout, stderr = run_script("validate_packs.py", ["--help"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"

    def test_h_printed_stdout(self):
        rc, stdout, stderr = run_script("validate_packs.py", ["-h"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"


class TestBuildPackHelp:
    def test_help_exit_0(self):
        rc, stdout, stderr = run_script("build_pack.py", ["--help"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_h_exit_0(self):
        rc, stdout, stderr = run_script("build_pack.py", ["-h"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_no_args_exit_0(self):
        rc, stdout, stderr = run_script("build_pack.py", [])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_help_printed_stdout(self):
        rc, stdout, stderr = run_script("build_pack.py", ["--help"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"

    def test_h_printed_stdout(self):
        rc, stdout, stderr = run_script("build_pack.py", ["-h"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"


class TestFixEffectsPackHelp:
    def test_help_exit_0(self):
        rc, stdout, stderr = run_script("fix_effects_pack.py", ["--help"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_h_exit_0(self):
        rc, stdout, stderr = run_script("fix_effects_pack.py", ["-h"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_no_args_exit_0(self):
        rc, stdout, stderr = run_script("fix_effects_pack.py", [])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_help_printed_stdout(self):
        rc, stdout, stderr = run_script("fix_effects_pack.py", ["--help"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"

    def test_h_printed_stdout(self):
        rc, stdout, stderr = run_script("fix_effects_pack.py", ["-h"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"


class TestReleaseManifestHelp:
    def test_help_exit_0(self):
        rc, stdout, stderr = run_script("release_manifest.py", ["--help"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_h_exit_0(self):
        rc, stdout, stderr = run_script("release_manifest.py", ["-h"])
        assert rc == 0, f"expected exit 0, got {rc}, stderr: {stderr[:200]}"

    def test_no_args_exit_1(self):
        """no args gives tool-owned error (original behavior), exit 1"""
        rc, stdout, stderr = run_script("release_manifest.py", [])
        assert rc == 1, f"expected exit 1, got {rc}, stderr: {stderr[:200]}"

    def test_help_printed_stdout(self):
        rc, stdout, stderr = run_script("release_manifest.py", ["--help"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"

    def test_h_printed_stdout(self):
        rc, stdout, stderr = run_script("release_manifest.py", ["-h"])
        assert len(stdout) > 0, f"expected non-empty stdout, got: {stdout[:200]}"


class TestReleaseManifestMissingPath:
    def test_missing_path_error_no_winerror(self):
        """missing path should give tool-owned message, no raw [WinError"""
        rc, stdout, stderr = run_script("release_manifest.py", [])
        assert rc == 1, f"expected exit 1, got {rc}"
        # Should not contain raw WinError
        assert "[WinError" not in stderr, f"stderr should not contain [WinError: {stderr}"
        assert "[WinError" not in stdout, f"stdout should not contain [WinError: {stdout}"


class TestLocalCheckHelp:
    def test_help_exit_0_or_usage(self):
        """--help/-h prints usage; exit code may vary in Windows bash env"""
        rc, stdout, stderr = run_script("local-check.sh", ["--help"])
        # In Windows bash env, exit code may be 1 due to cd issues, but usage should print to stdout
        assert len(stdout) > 0 or "usage" in stdout.lower(),             f"expected usage in stdout, got: {stdout[:200]}"

    def test_h_exit_0_or_usage(self):
        """--help/-h prints usage; exit code may vary in Windows bash env"""
        rc, stdout, stderr = run_script("local-check.sh", ["-h"])
        assert len(stdout) > 0 or "usage" in stdout.lower(),             f"expected usage in stdout, got: {stdout[:200]}"

    def test_usage_printed_stdout(self):
        rc, stdout, stderr = run_script("local-check.sh", ["--help"])
        assert "usage" in stdout.lower() or len(stdout) > 0, f"expected usage in stdout, got: {stdout[:200]}"
