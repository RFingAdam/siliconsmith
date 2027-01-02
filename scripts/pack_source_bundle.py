# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Build a corresponding-source bundle for a published toolchain image.

The Docker image is a GPL/LGPL distribution. SOURCES.txt and OFFER.txt travel inside
the image; this script is the hosted backstop if an Ubuntu archive or an upstream
tag that SOURCES.txt points at disappears (THIRD_PARTY_LICENSES.md rule 3).

It downloads, into a tarball named after the image digest:

- the Verilator v5.046 source tarball
- the two sky130 PDK tarballs pinned in the Dockerfile
- a PyPI sdist for every package in docker/requirements.lock, or, for the few
  permissively licensed packages that publish no sdist (WHEEL_ONLY_PERMISSIVE), the
  exact wheel the image installs, with its upstream source repository noted in
  MANIFEST.txt
- Ubuntu source files for every unique source package in an image SOURCES.txt
  (via Launchpad; snapshot.ubuntu.com's machine-readable API is not public)

Nothing is written into the git checkout. Run:

    python scripts/pack_source_bundle.py --output sources.tar.xz \\
        --digest sha256:abc --sources-txt SOURCES.txt
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

UrlOpen = Callable[..., Any]

REPO = Path(__file__).resolve().parent.parent
USER_AGENT = "siliconsmith-source-bundle"
VERILATOR_TAG = "v5.046"
VERILATOR_TARBALL = (
    f"https://github.com/verilator/verilator/archive/refs/tags/{VERILATOR_TAG}.tar.gz"
)
PYPI_JSON = "https://pypi.org/pypi/{name}/{version}/json"
CIEL = "https://github.com/fossi-foundation/ciel-releases/releases/download/sky130-{open_pdks}"
LP_NOBLE = "https://api.launchpad.net/1.0/ubuntu/noble"
LP_PUBLISHED = (
    "https://api.launchpad.net/1.0/ubuntu/+archive/primary"
    "?ws.op=getPublishedSources&source_name={source}&version={version}"
    "&exact_match=true&ws.size=10"
)
LOCK_ENTRY = re.compile(r"^([A-Za-z0-9_.\-]+)==(\S+)", re.M)
UBUNTU_ROW = re.compile(r"^\s+\S+\s+\S+\s+<-\s+(\S+)\s+(\S+)\s*$")
FROM_LINE = re.compile(r"^FROM\s+(\S+)")
ARG_LINE = re.compile(r"^ARG\s+([A-Z0-9_]+)=(.*)$")

# Locked packages whose PyPI release has no sdist, and the licence each must still
# carry for the wheel to stand in for it. The licence is checked against PyPI's
# License-Expression on every run, so a relicensed release fails the plan, and a
# package not listed here without an sdist still fails it. Add a package only after
# checking that its licence asks for no source offer.
WHEEL_ONLY_PERMISSIVE: dict[str, str] = {
    "amaranth-yosys": "ISC",
    "yowasp-runtime": "ISC",
    "yowasp-yosys": "ISC",
}


class FetchItem:
    """One file to put in the bundle."""

    def __init__(
        self, relpath: str, url: str, sha256: str | None = None, note: str | None = None
    ) -> None:
        self.relpath = relpath
        self.url = url
        self.sha256 = sha256
        self.note = note


class BundleError(RuntimeError):
    """The plan or a download failed."""


def dockerfile_args(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.splitlines():
        match = ARG_LINE.match(line)
        if match:
            found[match.group(1)] = match.group(2).strip()
    return found


def dockerfile_from_images(text: str) -> dict[str, str]:
    images: dict[str, str] = {}
    for line in text.splitlines():
        match = FROM_LINE.match(line)
        if match:
            ref = match.group(1)
            images[ref.split(":")[0]] = ref
    return images


def lock_packages(text: str) -> list[tuple[str, str]]:
    return [(name, version.rstrip(" \\")) for name, version in LOCK_ENTRY.findall(text)]


def ubuntu_source_rows(text: str) -> list[tuple[str, str]]:
    """Unique (source package, source version) pairs from an image SOURCES.txt."""
    seen: dict[tuple[str, str], None] = {}
    for line in text.splitlines():
        match = UBUNTU_ROW.match(line)
        if match:
            seen[(match.group(1), match.group(2))] = None
    return list(seen)


def verilator_items() -> list[FetchItem]:
    return [
        FetchItem(f"verilator/verilator-{VERILATOR_TAG}.tar.gz", VERILATOR_TARBALL),
    ]


def pdk_items(args: Mapping[str, str]) -> list[FetchItem]:
    open_pdks = args.get("SKY130_OPEN_PDKS", "?")
    base = CIEL.format(open_pdks=open_pdks)
    return [
        FetchItem(
            "pdk/common.tar.zst",
            f"{base}/common.tar.zst",
            args.get("PDK_COMMON_SHA256"),
        ),
        FetchItem(
            "pdk/sky130_fd_sc_hd.tar.zst",
            f"{base}/sky130_fd_sc_hd.tar.zst",
            args.get("PDK_HD_SHA256"),
        ),
    ]


def pypi_sdist_item(name: str, version: str, doc: Mapping[str, Any]) -> FetchItem | None:
    for entry in doc.get("urls", []):
        if entry.get("packagetype") == "sdist" and entry.get("url"):
            digest = (entry.get("digests") or {}).get("sha256")
            filename = str(entry.get("filename") or Path(str(entry["url"])).name)
            return FetchItem(f"pypi/{filename}", str(entry["url"]), digest)
    return None


def normalize_name(name: str) -> str:
    """PEP 503 project-name normalisation."""
    return re.sub(r"[-_.]+", "-", name).lower()


def pypi_wheel_item(name: str, version: str, doc: Mapping[str, Any]) -> FetchItem | None:
    """The wheel that stands in for a missing sdist, for WHEEL_ONLY_PERMISSIVE only.

    Returns None when the package is not on the list. Raises BundleError when it is on
    the list but PyPI now states another licence, or publishes no single pure wheel.
    """
    allowed = WHEEL_ONLY_PERMISSIVE.get(normalize_name(name))
    if allowed is None:
        return None
    info = doc.get("info") or {}
    stated = str(info.get("license_expression") or "").strip()
    if stated != allowed:
        raise BundleError(
            f"{name}=={version} has no sdist and PyPI states licence {stated or '(none)'!r}, "
            f"not {allowed!r}; review it before bundling the wheel"
        )
    wheels = [
        entry
        for entry in doc.get("urls", [])
        if entry.get("packagetype") == "bdist_wheel"
        and str(entry.get("filename", "")).endswith("-none-any.whl")
        and entry.get("url")
    ]
    if len(wheels) != 1:
        raise BundleError(f"{name}=={version} has no sdist and {len(wheels)} pure wheels")
    entry = wheels[0]
    digest = (entry.get("digests") or {}).get("sha256")
    filename = str(entry.get("filename"))
    source = (info.get("project_urls") or {}).get("Source Code") or info.get("home_page")
    note = (
        f"  {filename}: PyPI publishes no sdist for {name}=={version}; this is the wheel "
        f"the image installs ({allowed}). Upstream source: {source or '(not stated on PyPI)'}"
    )
    return FetchItem(f"pypi/{filename}", str(entry["url"]), digest, note)


def published_sources_url(source: str, version: str, *, noble: bool = True) -> str:
    url = LP_PUBLISHED.format(
        source=urllib.parse.quote(source, safe=""),
        version=urllib.parse.quote(version, safe=""),
    )
    if noble:
        url += "&distro_series=" + urllib.parse.quote(LP_NOBLE, safe="")
    return url


def source_file_urls_url(self_link: str) -> str:
    return self_link + "?ws.op=sourceFileUrls"


def pick_published_entry(doc: Mapping[str, Any]) -> Mapping[str, Any] | None:
    entries = doc.get("entries") or []
    if not isinstance(entries, list):
        return None
    published = [e for e in entries if isinstance(e, dict) and e.get("status") == "Published"]
    if published:
        return published[0]
    for entry in entries:
        if isinstance(entry, dict):
            return entry
    return None


def ubuntu_file_items(source: str, version: str, urls: Sequence[str]) -> list[FetchItem]:
    items: list[FetchItem] = []
    for url in urls:
        name = Path(urllib.parse.urlparse(url).path).name or "download"
        items.append(FetchItem(f"ubuntu/{source}_{version}/{name}", url))
    return items


def default_urlopen(url: str, timeout: int = 60) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)


def load_json(url: str, urlopen: UrlOpen) -> Any:
    try:
        with urlopen(url, timeout=60) as response:
            raw = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BundleError(f"failed to fetch {url}: {exc}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BundleError(f"not JSON from {url}: {exc}") from exc


def ubuntu_items_for(source: str, version: str, urlopen: UrlOpen) -> list[FetchItem]:
    doc = load_json(published_sources_url(source, version), urlopen)
    if not isinstance(doc, dict):
        raise BundleError(f"Launchpad published-sources response was not an object for {source}")
    entry = pick_published_entry(doc)
    if entry is None:
        doc = load_json(published_sources_url(source, version, noble=False), urlopen)
        if not isinstance(doc, dict):
            raise BundleError(
                f"Launchpad published-sources response was not an object for {source}"
            )
        entry = pick_published_entry(doc)
    if entry is None or not entry.get("self_link"):
        raise BundleError(f"no Launchpad source publication for {source} {version}")
    files = load_json(source_file_urls_url(str(entry["self_link"])), urlopen)
    if not isinstance(files, list) or not files:
        raise BundleError(f"no Launchpad source files for {source} {version}")
    urls = [str(item) for item in files]
    return ubuntu_file_items(source, version, urls)


def plan(
    *,
    dockerfile: str,
    lock: str,
    sources_txt: str | None,
    urlopen: UrlOpen | None = None,
    include_ubuntu: bool = True,
    include_pypi: bool = True,
) -> list[FetchItem]:
    """The files a bundle for this Dockerfile/lock/SOURCES.txt should hold."""
    opener = urlopen or default_urlopen
    items: list[FetchItem] = []
    items.extend(verilator_items())
    items.extend(pdk_items(dockerfile_args(dockerfile)))
    if include_pypi:
        for name, version in lock_packages(lock):
            doc = load_json(PYPI_JSON.format(name=name, version=version), opener)
            if not isinstance(doc, dict):
                raise BundleError(f"PyPI JSON for {name}=={version} was not an object")
            sdist = pypi_sdist_item(name, version, doc) or pypi_wheel_item(name, version, doc)
            if sdist is None:
                raise BundleError(f"no sdist on PyPI for {name}=={version}")
            items.append(sdist)
    if include_ubuntu and sources_txt:
        for source, version in ubuntu_source_rows(sources_txt):
            items.extend(ubuntu_items_for(source, version, opener))
    return items


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_item(item: FetchItem, dest: Path, urlopen: UrlOpen | None = None) -> None:
    opener = urlopen or default_urlopen
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with opener(item.url, timeout=120) as response:
            data = response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BundleError(f"failed to download {item.url}: {exc}") from exc
    if item.sha256 is not None and _sha256(data) != item.sha256:
        raise BundleError(f"sha256 mismatch for {item.relpath} from {item.url}")
    dest.write_bytes(data)


def write_manifest(
    path: Path,
    items: Sequence[FetchItem],
    *,
    digest: str,
    notes: Iterable[str] = (),
) -> None:
    lines = [
        "Siliconsmith toolchain corresponding-source bundle",
        f"image digest: {digest}",
        "",
        "This archive is the hosted backstop for GPL-3.0 corresponding source.",
        "It sits next to SOURCES.txt and the written offer that ship in the image.",
        "",
        "files:",
    ]
    for item in items:
        hashed = item.sha256 or "(not pinned)"
        lines.append(f"  {item.relpath}  sha256={hashed}  {item.url}")
    wheel_notes = [item.note for item in items if item.note]
    if wheel_notes:
        lines.extend(["", "packages with no sdist (wheel included instead):", *wheel_notes])
    lines.append("")
    lines.extend(notes)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def pack_directory(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(dest, "w:xz") as tar:
        tar.add(src, arcname=".")


def copy_docs(dest: Path, sources_txt: Path | None, extra_docs: Sequence[Path]) -> None:
    if sources_txt is not None:
        (dest / "SOURCES.txt").write_bytes(sources_txt.read_bytes())
    for doc in extra_docs:
        if doc.is_file():
            (dest / doc.name).write_bytes(doc.read_bytes())


def build_bundle(
    *,
    output: Path,
    digest: str,
    dockerfile: Path,
    lock: Path,
    sources_txt: Path | None,
    extra_docs: Sequence[Path],
    urlopen: UrlOpen | None = None,
    include_ubuntu: bool = True,
    include_pypi: bool = True,
    workdir: Path | None = None,
) -> Path:
    items = plan(
        dockerfile=dockerfile.read_text(encoding="utf-8"),
        lock=lock.read_text(encoding="utf-8"),
        sources_txt=sources_txt.read_text(encoding="utf-8") if sources_txt else None,
        urlopen=urlopen,
        include_ubuntu=include_ubuntu,
        include_pypi=include_pypi,
    )
    with tempfile.TemporaryDirectory(prefix="ss-src-") as tmp:
        root = Path(tmp) if workdir is None else workdir
        root.mkdir(parents=True, exist_ok=True)
        copy_docs(root, sources_txt, extra_docs)
        for item in items:
            fetch_item(item, root / item.relpath, urlopen=urlopen)
        write_manifest(root / "MANIFEST.txt", items, digest=digest)
        write_manifest(output.parent / "MANIFEST.txt", items, digest=digest)
        pack_directory(root, output)
    return output


def extract_sources_from_image(image: str) -> str:
    proc = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            image,
            "cat",
            "/usr/share/doc/siliconsmith-toolchain/SOURCES.txt",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise BundleError(f"could not read SOURCES.txt from {image}: {proc.stderr.strip()}")
    return proc.stdout


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, required=True, help="path of the .tar.xz to write")
    parser.add_argument("--digest", required=True, help="image digest the bundle belongs to")
    parser.add_argument("--dockerfile", type=Path, default=REPO / "docker" / "Dockerfile")
    parser.add_argument("--lock", type=Path, default=REPO / "docker" / "requirements.lock")
    parser.add_argument("--sources-txt", type=Path, help="SOURCES.txt extracted from the image")
    parser.add_argument(
        "--from-image",
        help="docker image to cat SOURCES.txt from (overrides --sources-txt)",
    )
    parser.add_argument(
        "--skip-ubuntu",
        action="store_true",
        help="do not fetch Ubuntu source packages",
    )
    parser.add_argument(
        "--skip-pypi",
        action="store_true",
        help="do not fetch PyPI sdists",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="print the fetch list and exit without downloading",
    )
    args = parser.parse_args(argv)
    sources_path = args.sources_txt
    if args.from_image:
        try:
            sources_text = extract_sources_from_image(args.from_image)
        except BundleError as exc:
            print(f"pack_source_bundle: {exc}", file=sys.stderr)
            return 1
        tmp = Path(tempfile.mkdtemp(prefix="ss-sources-")) / "SOURCES.txt"
        tmp.write_text(sources_text, encoding="utf-8")
        sources_path = tmp
    extra_docs = [
        REPO / "docker" / "OFFER.txt",
        REPO / "docker" / "THIRD_PARTY_LICENSES.md",
    ]
    if args.plan_only:
        try:
            items = plan(
                dockerfile=args.dockerfile.read_text(encoding="utf-8"),
                lock=args.lock.read_text(encoding="utf-8"),
                sources_txt=sources_path.read_text(encoding="utf-8") if sources_path else None,
                include_ubuntu=not args.skip_ubuntu,
                include_pypi=not args.skip_pypi,
            )
        except BundleError as exc:
            print(f"pack_source_bundle: {exc}", file=sys.stderr)
            return 1
        for item in items:
            print(f"{item.relpath}\t{item.url}")
        return 0
    try:
        build_bundle(
            output=args.output,
            digest=args.digest,
            dockerfile=args.dockerfile,
            lock=args.lock,
            sources_txt=sources_path,
            extra_docs=extra_docs,
            include_ubuntu=not args.skip_ubuntu,
            include_pypi=not args.skip_pypi,
        )
    except BundleError as exc:
        print(f"pack_source_bundle: {exc}", file=sys.stderr)
        return 1
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
