"""Build-time Swiss bundle and launcher. No downloads on the western request path."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

import swisseph as swe

BUNDLE = Path(__file__).resolve().parent / "western-de441-18-v1"
EPHE_SOURCE = "https://raw.githubusercontent.com/aloistr/swisseph/{}/ephe/"
# Approved DE441 inputs for the 1800-2399 block. Preserve the pilot's exact bytes.
EPHE_MANIFEST = {
    "sepl_18.se1": ("cae9ecd4b201544d85e411aced17660932514d43",
                    "ca1393ceab3a44fbc895887cf789c68819ae6a1cbc9b22225872dbe4ccd99a66"),
    "semo_18.se1": ("cae9ecd4b201544d85e411aced17660932514d43",
                    "1ca07bd67c24374d77226180c20a4f9996cba013697894810518e7eb582ca4f7"),
    "seas_18.se1": ("4fc6c029332d8fbbf2915319d6696c318a57040b",
                    "911a60ed2d706049dab426c03ebc58978fbef20ffd22f9ad957daa2a721e7d89"),
}


def verify(folder=BUNDLE):
    for name, (_, expected) in EPHE_MANIFEST.items():
        path = folder / name
        if not path.is_file():
            raise RuntimeError("missing " + name)
        with path.open("rb") as stream:
            if hashlib.sha256(stream.read(2_000_001)).hexdigest() != expected:
                raise RuntimeError("checksum mismatch " + name)
    swe.set_ephe_path(str(folder))
    flags = {}
    for i, (name, body) in enumerate(zip(EPHE_MANIFEST, (swe.SUN, swe.MOON, swe.CHIRON))):
        _, flag = swe.calc_ut(2451545., body, swe.FLG_SWIEPH)
        source = swe.get_current_file_data(i)
        if flag & 7 != swe.FLG_SWIEPH or Path(source[0]).resolve() != (folder / name).resolve():
            raise RuntimeError("unexpected Swiss source " + name)
        flags[name] = flag
    return {"ready": True, "jd_ut": 2451545., "flags": flags, "bundle": BUNDLE.name}


def build():
    if BUNDLE.exists():
        verify()
        return
    with tempfile.TemporaryDirectory(dir=BUNDLE.parent) as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        for name, (revision, _) in EPHE_MANIFEST.items():
            with urllib.request.urlopen(EPHE_SOURCE.format(revision) + name, timeout=60) as r:
                (stage / name).write_bytes(r.read(2_000_001))
        verify(stage)
        swe.close()
        stage.rename(BUNDLE)


if __name__ == "__main__":
    # Swiss gives SE_EPHE_PATH priority even over set_ephe_path. Scope the
    # change to this launcher process. All legacy requests use the saved path.
    legacy = os.environ.pop("SE_EPHE_PATH", "")
    os.environ["ASTRO_LEGACY_SWISS_PATH"] = legacy
    if sys.argv[1:] == ["build"]:
        build()
    elif sys.argv[1:] == ["check"]:
        print(verify())
    elif sys.argv[1:2] == ["run"] and len(sys.argv) >= 3:
        verify()
        os.execvp(sys.argv[2], sys.argv[2:])
    else:
        raise SystemExit("western.py build | check | run COMMAND [ARGS...]")
