import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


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


class ParseReportTest(unittest.TestCase):
    def test_collects_active_advisories_per_package(self):
        report = json.dumps([entry("openssl", "CVE-1", "CVE-2"), entry("curl", "CVE-3")])
        self.assertEqual(vulnix_scan.parse_report(report),
                         {"openssl": ["CVE-1", "CVE-2"], "curl": ["CVE-3"]})

    def test_ignores_packages_with_only_whitelisted_advisories(self):
        report = json.dumps([entry("zlib", whitelisted=["CVE-9"])])
        self.assertEqual(vulnix_scan.parse_report(report), {})

    def test_merges_versions_of_the_same_package(self):
        report = json.dumps([entry("perl", "CVE-2"), entry("perl", "CVE-1", "CVE-2")])
        self.assertEqual(vulnix_scan.parse_report(report), {"perl": ["CVE-1", "CVE-2"]})

    def test_rejects_output_that_is_not_a_report(self):
        for output in ["", "Traceback", "{}", '[{"pname": "x"}]']:
            with self.subTest(output=output):
                with self.assertRaises(ValueError):
                    vulnix_scan.parse_report(output)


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


class SummaryTest(unittest.TestCase):
    def test_names_packages_and_counts(self):
        self.assertEqual(vulnix_scan.summary({"openssl": ["CVE-1", "CVE-2"], "curl": ["CVE-3"]}),
                         "3 new advisories: curl, openssl")


if __name__ == "__main__":
    unittest.main()
