import importlib.util
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "vulnix-scan.py"
SPEC = importlib.util.spec_from_file_location("vulnix_scan", SCRIPT)
vulnix_scan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vulnix_scan)


def entry(pname, *cves, whitelisted=()):
    return {
        "name": f"{pname}-1.0",
        "pname": pname,
        "version": "1.0",
        "derivation": f"/nix/store/x-{pname}-1.0.drv",
        "affected_by": list(cves),
        "whitelisted": list(whitelisted),
    }


def findings(*entries):
    return vulnix_scan.findings_of(vulnix_scan.read_report(json.dumps(list(entries))))


class ReportTest(unittest.TestCase):
    def test_collects_active_advisories_per_package(self):
        self.assertEqual(findings(entry("openssl", "CVE-1", "CVE-2"), entry("curl", "CVE-3")),
                         {"openssl": ["CVE-1", "CVE-2"], "curl": ["CVE-3"]})

    def test_ignores_packages_with_only_whitelisted_advisories(self):
        self.assertEqual(findings(entry("zlib", whitelisted=["CVE-9"])), {})

    def test_merges_versions_of_the_same_package(self):
        self.assertEqual(findings(entry("perl", "CVE-2"), entry("perl", "CVE-1", "CVE-2")),
                         {"perl": ["CVE-1", "CVE-2"]})

    def test_rejects_output_that_is_not_a_report(self):
        without_whitelisted = {k: v for k, v in entry("x").items() if k != "whitelisted"}
        for output in ["", "Traceback", "{}", '[{"pname": "x"}]', json.dumps([without_whitelisted])]:
            with self.subTest(output=output):
                with self.assertRaises(ValueError):
                    vulnix_scan.read_report(output)

    def test_exit_code_follows_the_report(self):
        for entries, code in (([], 0), ([entry("zlib", whitelisted=["CVE-9"])], 1),
                              ([entry("zlib", whitelisted=["CVE-9"]), entry("curl", "CVE-3")], 2)):
            with self.subTest(entries=entries):
                self.assertEqual(vulnix_scan.exit_code_for(entries), code)


def completed(entries, returncode, stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout=json.dumps(entries), stderr=stderr)


class RunVulnixTest(unittest.TestCase):
    def run_with(self, result):
        with patch.object(vulnix_scan.subprocess, "run", return_value=result) as run:
            outcome = vulnix_scan.run_vulnix(Path("/run/current-system"), Path("whitelist.toml"))
        self.assertIn("--show-whitelisted", run.call_args.args[0])
        return outcome

    def test_accepts_a_status_that_matches_the_report(self):
        report = [entry("curl", "CVE-3"), entry("zlib", whitelisted=["CVE-9"])]
        _, current = self.run_with(completed(report, 2))
        self.assertEqual(current, {"curl": ["CVE-3"]})

    def test_rejects_a_failure_after_the_report(self):
        for result in (completed([entry("zlib", whitelisted=["CVE-9"])], 2),
                       completed([], 1),
                       completed([entry("curl", "CVE-3")], 2,
                                 "Traceback (most recent call last):\n  ZODB.POSException\n")):
            with self.subTest(result=result), self.assertRaises(RuntimeError):
                self.run_with(result)


class NewFindingsTest(unittest.TestCase):
    def test_reports_only_advisories_not_seen_before(self):
        previous = {"openssl": ["CVE-1"]}
        current = {"openssl": ["CVE-1", "CVE-2"], "curl": ["CVE-3"]}
        self.assertEqual(vulnix_scan.new_findings(previous, current),
                         {"openssl": ["CVE-2"], "curl": ["CVE-3"]})

    def test_fixed_advisories_are_not_findings(self):
        self.assertEqual(vulnix_scan.new_findings({"openssl": ["CVE-1"]}, {}), {})


class StateTest(unittest.TestCase):
    def test_missing_state_means_no_previous_findings(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(vulnix_scan.load_findings(Path(directory) / "findings.json"), {})

    def test_saved_findings_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state" / "findings.json"
            vulnix_scan.save_findings(path, {"curl": ["CVE-3"]})
            self.assertEqual(vulnix_scan.load_findings(path), {"curl": ["CVE-3"]})


class ScanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name)

    def scan(self, current, notified):
        report = json.dumps([entry(name, *cves) for name, cves in current.items()])
        with patch.object(vulnix_scan, "run_vulnix", return_value=(report, current)), \
                patch.object(vulnix_scan, "notify", return_value=notified) as notify, \
                redirect_stdout(StringIO()):
            vulnix_scan.scan(Path("/run/current-system"), Path("whitelist.toml"), self.state)
        return notify

    def test_records_advisories_after_notifying(self):
        notify = self.scan({"curl": ["CVE-3"]}, notified=True)
        notify.assert_called_once()
        self.assertEqual(vulnix_scan.load_findings(self.state / "findings.json"), {"curl": ["CVE-3"]})

    def test_keeps_advisories_unrecorded_when_the_notification_fails(self):
        with self.assertRaises(RuntimeError):
            self.scan({"curl": ["CVE-3"]}, notified=False)
        self.assertEqual(vulnix_scan.load_findings(self.state / "findings.json"), {})
        self.assertTrue((self.state / "report.json").exists())
        self.scan({"curl": ["CVE-3"]}, notified=True).assert_called_once()


class SummaryTest(unittest.TestCase):
    def test_names_packages_and_counts(self):
        self.assertEqual(vulnix_scan.summary({"openssl": ["CVE-1", "CVE-2"], "curl": ["CVE-3"]}),
                         "3 new advisories: curl, openssl")


if __name__ == "__main__":
    unittest.main()
