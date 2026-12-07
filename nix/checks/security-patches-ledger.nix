# 緊急パッチの台帳 (nix/security-patches) の契約と状態の判定を検査する。
# nix flake check から呼ばれる。評価だけで済み, パッケージはビルドしない。
{ pkgs, lib }:

let
  ledger = import ../security-patches { inherit lib; };

  entry = {
    version = "1.0.0";
    fixedIn = [ "1.0.1" ];
    advisories = [ "CVE-2026-0001" ];
    patches = [ { name = "CVE-2026-0001.patch"; } ];
  };
  twoSeries = entry // { version = "3.0.17"; fixedIn = [ "3.0.18" "3.5.4" ]; };
  singleLine = entry // { version = "12.9.0"; fixedIn = [ "12.10.0" ]; singleReleaseLine = true; };

  derivation = { version = "1.0.0"; overrideAttrs = f: derivation; };

  stateOf = candidate: nixpkgsVersion:
    (ledger.status { foo.version = nixpkgsVersion; } "foo" candidate).state;
  rejects = candidate: !(builtins.tryEval (ledger.validate "foo" candidate)).success;
  loaded = ledger.load ./fixtures/security-patches (args: args);

  failures = lib.runTests {
    testActiveWhenVersionMatches = { expr = stateOf entry "1.0.0"; expected = "active"; };
    testFixedAtFixedIn = { expr = stateOf entry "1.0.1"; expected = "fixed"; };
    testFixedLaterInSeries = { expr = stateOf entry "1.0.9"; expected = "fixed"; };
    testMovedWithExtraComponent = { expr = stateOf entry "1.0.1.1"; expected = "moved"; };
    testMovedBelowFixedIn = { expr = stateOf entry "1.0.0.1"; expected = "moved"; };
    testMovedWhenDowngraded = { expr = stateOf entry "0.9.0"; expected = "moved"; };
    testMovedForPrerelease = { expr = stateOf entry "1.0.1-rc1"; expected = "moved"; };
    testMovedForNumericPrerelease = { expr = stateOf entry "1.0.1-1"; expected = "moved"; };
    testMovedForAnotherSeries = { expr = stateOf entry "1.1.0"; expected = "moved"; };
    testMovedForLongerVersionOfAnotherSeries = {
      expr = stateOf (entry // { version = "3.1"; fixedIn = [ "3.2" ]; }) "3.5.0";
      expected = "moved";
    };
    testFixedInEachListedSeries = {
      expr = map (stateOf twoSeries) [ "3.0.18" "3.5.4" "3.5.3" "3.6.0" ];
      expected = [ "fixed" "fixed" "moved" "moved" ];
    };
    testSingleLineFixedInLaterSeries = {
      expr = map (stateOf singleLine) [ "12.10.0" "12.11.0" "13.0.0" ];
      expected = [ "fixed" "fixed" "fixed" ];
    };
    testSingleLineStillNeedsReview = {
      expr = map (stateOf singleLine) [ "12.9.0" "12.9.1" "12.11.0-rc1" "12.11.0-1" ];
      expected = [ "active" "moved" "moved" "moved" ];
    };
    testSeriesRuleWithoutSingleLine = {
      expr = stateOf (removeAttrs singleLine [ "singleReleaseLine" ]) "12.11.0";
      expected = "moved";
    };
    testSingleLineFalseKeepsSeriesRule = {
      expr = stateOf (singleLine // { singleReleaseLine = false; }) "12.11.0";
      expected = "moved";
    };
    testMissingAttribute = {
      expr = ledger.status { } "foo" entry;
      expected = { state = "missing"; nixpkgsVersion = null; };
    };
    testMissingForThrowingAlias = {
      expr = (ledger.status { foo = throw "foo was removed"; } "foo" entry).state;
      expected = "missing";
    };
    testMissingWithoutVersion = { expr = (ledger.status { foo = { }; } "foo" entry).state; expected = "missing"; };

    testAcceptsValidEntry = { expr = ledger.validate "foo" entry; expected = entry; };
    testAcceptsTwoSeries = { expr = ledger.validate "foo" twoSeries; expected = twoSeries; };
    testAcceptsSingleLine = { expr = ledger.validate "foo" singleLine; expected = singleLine; };
    testRejectsNonBoolSingleLine = { expr = rejects (singleLine // { singleReleaseLine = "yes"; }); expected = true; };
    testRejectsSingleLineWithTwoFixedIn = {
      expr = rejects (singleLine // { fixedIn = [ "12.10.0" "13.0.0" ]; });
      expected = true;
    };
    testRejectsSingleLineVersionAlreadyFixed = {
      expr = rejects (singleLine // { version = "12.11.0"; });
      expected = true;
    };
    testRejectsTwoFixedInOfOneSeries = {
      expr = rejects (entry // { fixedIn = [ "1.0.1" "1.0.4" ]; });
      expected = true;
    };
    testRejectsTwoFixedInOfOneTwoComponentSeries = {
      expr = rejects (entry // { version = "3.1"; fixedIn = [ "3.2" "3.4" ]; });
      expected = true;
    };

    testPatchableDerivation = { expr = ledger.unpatchableReason derivation; expected = null; };
    testUnpatchableWrapper = {
      expr = ledger.unpatchableReason (derivation // { buildCommand = "lndir ..."; }) != null;
      expected = true;
    };
    testUnpatchableWithDontPatch = {
      expr = ledger.unpatchableReason (derivation // { dontPatch = true; }) != null;
      expected = true;
    };
    testUnpatchableWithoutPatchPhaseInPhases = {
      expr = ledger.unpatchableReason (derivation // { phases = [ "unpackPhase" "installPhase" ]; }) != null;
      expected = true;
    };
    testUnpatchableWithoutPatchPhaseInPhasesString = {
      expr = ledger.unpatchableReason (derivation // { phases = "unpackPhase installPhase"; }) != null;
      expected = true;
    };
    testPatchableWithPatchPhaseInPhases = {
      expr = ledger.unpatchableReason (derivation // { phases = [ "unpackPhase" "patchPhase" "installPhase" ]; });
      expected = null;
    };
    testPatchableWithPatchPhaseInPhasesString = {
      expr = ledger.unpatchableReason (derivation // { phases = "$prePhases unpackPhase patchPhase installPhase"; });
      expected = null;
    };
    testUnpatchableWithCustomPatchPhase = {
      expr = ledger.unpatchableReason (derivation // { patchPhase = "true"; }) != null;
      expected = true;
    };
    testUnpatchableWithoutOverrideAttrs = {
      expr = ledger.unpatchableReason { version = "1.0.0"; } != null;
      expected = true;
    };
    testRejectsMissingFixedIn = { expr = rejects (removeAttrs entry [ "fixedIn" ]); expected = true; };
    testRejectsScalarFixedIn = { expr = rejects (entry // { fixedIn = "1.0.1"; }); expected = true; };
    testRejectsEmptyFixedIn = { expr = rejects (entry // { fixedIn = [ ]; }); expected = true; };
    testRejectsPrereleaseFixedIn = { expr = rejects (entry // { fixedIn = [ "1.0.1-rc1" ]; }); expected = true; };
    testRejectsNumericPrereleaseFixedIn = { expr = rejects (entry // { fixedIn = [ "1.0.1-1" ]; }); expected = true; };
    testRejectsAlreadyFixedVersion = { expr = rejects (entry // { fixedIn = [ "1.0.0" ]; }); expected = true; };
    testRejectsUnknownField = { expr = rejects (entry // { note = "x"; }); expected = true; };
    testRejectsEmptyAdvisories = { expr = rejects (entry // { advisories = [ ]; }); expected = true; };
    testRejectsNonCveAdvisory = { expr = rejects (entry // { advisories = [ "GHSA-jg5c-8mvg-5wph" ]; }); expected = true; };
    testRejectsEmptyPatches = { expr = rejects (entry // { patches = [ ]; }); expected = true; };
    testRejectsAdvisoryWithoutNamedPatch = {
      expr = rejects (entry // { advisories = [ "CVE-2026-0001" "CVE-2026-0002" ]; });
      expected = true;
    };
    testRejectsLongerCveInPatchName = {
      expr = rejects (entry // { advisories = [ "CVE-2026-1234" ]; patches = [ { name = "CVE-2026-12345.patch"; } ]; });
      expected = true;
    };
    testAcceptsSeveralCvesInOnePatchName = {
      expr = (ledger.validate "foo" (entry // {
        advisories = [ "CVE-2026-0001" "CVE-2026-0002" ];
        patches = [ { name = "CVE-2026-0001-CVE-2026-0002.patch"; } ];
      })).advisories;
      expected = [ "CVE-2026-0001" "CVE-2026-0002" ];
    };

    testLoadsOnlyNixFiles = { expr = builtins.attrNames loaded; expected = [ "foo" ]; };
    testLoadPassesFetchpatch = {
      expr = (builtins.head loaded.foo.patches).name;
      expected = "CVE-2026-0001.patch";
    };
  };
in
if failures == [ ] then pkgs.runCommand "security-patches-ledger" { } "touch $out"
else throw "security-patches-ledger: ${builtins.toJSON failures}"
