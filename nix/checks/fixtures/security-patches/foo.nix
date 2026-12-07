{ fetchpatch }:
{
  version = "1.0.0";
  fixedIn = [ "1.0.1" ];
  advisories = [ "CVE-2026-0001" ];
  patches = [ (fetchpatch { name = "CVE-2026-0001.patch"; }) ];
}
