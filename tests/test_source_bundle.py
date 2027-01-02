# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The hosted corresponding-source bundle planner, without network or Docker."""

from __future__ import annotations

import hashlib
import io
import json
import re
import tarfile
from pathlib import Path
from typing import Any

import pytest
from conftest import REPO_ROOT

DOCKERFILE = """\
ARG SKY130_OPEN_PDKS=abc123
ARG PDK_COMMON_SHA256=11
ARG PDK_HD_SHA256=22
FROM verilator/verilator:v5.046@sha256:deadbeef AS verilator
FROM ubuntu:24.04@sha256:cafe
"""
LOCK = """\
cocotb==2.1.0 \\
    --hash=sha256:00
pytest==9.2.0 \\
    --hash=sha256:01
"""
SOURCES = """\
Ubuntu packages: binary package, version, source package, source version.
  make 4.3-4.1build2  <-  make-dfsg 4.3-4.1build2
  gcc-13-base 13.3.0-6ubuntu2  <-  gcc-13 13.3.0-6ubuntu2
  g++ 13.3.0-6ubuntu2  <-  gcc-13 13.3.0-6ubuntu2
"""


class FakeResponse(io.BytesIO):
    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class FakeOpen:
    def __init__(self, mapping: dict[str, bytes]) -> None:
        self.mapping = mapping
        self.calls: list[str] = []

    def __call__(self, url: str, timeout: int = 60) -> FakeResponse:
        self.calls.append(url)
        if url not in self.mapping:
            raise OSError(f"unexpected url {url}")
        return FakeResponse(self.mapping[url])


def _json(data: object) -> bytes:
    return json.dumps(data).encode()


@pytest.fixture
def pack(load_script: Any) -> Any:
    return load_script("pack_source_bundle")


def test_dockerfile_args_and_from_images(pack: Any) -> None:
    args = pack.dockerfile_args(DOCKERFILE)
    assert args["SKY130_OPEN_PDKS"] == "abc123"
    assert args["PDK_COMMON_SHA256"] == "11"
    images = pack.dockerfile_from_images(DOCKERFILE)
    assert images["verilator/verilator"].startswith("verilator/verilator:v5.046@sha256:")
    assert images["ubuntu"].startswith("ubuntu:24.04@sha256:")


def test_lock_packages_and_ubuntu_rows(pack: Any) -> None:
    assert pack.lock_packages(LOCK) == [("cocotb", "2.1.0"), ("pytest", "9.2.0")]
    rows = pack.ubuntu_source_rows(SOURCES)
    assert rows == [("make-dfsg", "4.3-4.1build2"), ("gcc-13", "13.3.0-6ubuntu2")]


def test_pdk_and_verilator_items_use_pins(pack: Any) -> None:
    verilator = pack.verilator_items()
    assert verilator[0].url.endswith("/v5.046.tar.gz")
    pdks = pack.pdk_items(pack.dockerfile_args(DOCKERFILE))
    assert pdks[0].sha256 == "11"
    assert "sky130-abc123/common.tar.zst" in pdks[0].url
    assert pdks[1].sha256 == "22"


def test_pypi_sdist_item_picks_the_sdist(pack: Any) -> None:
    item = pack.pypi_sdist_item(
        "cocotb",
        "2.1.0",
        {
            "urls": [
                {"packagetype": "bdist_wheel", "url": "https://example/c.whl"},
                {
                    "packagetype": "sdist",
                    "url": "https://files.pythonhosted.org/cocotb-2.1.0.tar.gz",
                    "filename": "cocotb-2.1.0.tar.gz",
                    "digests": {"sha256": "ab"},
                },
            ]
        },
    )
    assert item is not None
    assert item.relpath == "pypi/cocotb-2.1.0.tar.gz"
    assert item.sha256 == "ab"
    assert pack.pypi_sdist_item("x", "1", {"urls": []}) is None


def test_pick_published_prefers_published(pack: Any) -> None:
    entry = pack.pick_published_entry(
        {
            "entries": [
                {"status": "Deleted", "self_link": "https://lp/old"},
                {"status": "Published", "self_link": "https://lp/now"},
            ]
        }
    )
    assert entry is not None
    assert entry["self_link"] == "https://lp/now"
    assert pack.pick_published_entry({"entries": []}) is None


def test_plan_fetches_pypi_and_launchpad(pack: Any) -> None:
    web = FakeOpen(
        {
            "https://pypi.org/pypi/cocotb/2.1.0/json": _json(
                {
                    "urls": [
                        {
                            "packagetype": "sdist",
                            "url": "https://files.pythonhosted.org/cocotb-2.1.0.tar.gz",
                            "filename": "cocotb-2.1.0.tar.gz",
                            "digests": {"sha256": "aa"},
                        }
                    ]
                }
            ),
            "https://pypi.org/pypi/pytest/9.2.0/json": _json(
                {
                    "urls": [
                        {
                            "packagetype": "sdist",
                            "url": "https://files.pythonhosted.org/pytest-9.2.0.tar.gz",
                            "filename": "pytest-9.2.0.tar.gz",
                            "digests": {"sha256": "bb"},
                        }
                    ]
                }
            ),
            pack.published_sources_url("make-dfsg", "4.3-4.1build2"): _json(
                {
                    "entries": [
                        {
                            "status": "Published",
                            "self_link": "https://lp/pub/1",
                        }
                    ]
                }
            ),
            pack.source_file_urls_url("https://lp/pub/1"): _json(
                ["https://launchpad.net/ubuntu/+sourcefiles/make-dfsg_4.3.orig.tar.gz"]
            ),
            pack.published_sources_url("gcc-13", "13.3.0-6ubuntu2"): _json(
                {
                    "entries": [
                        {
                            "status": "Published",
                            "self_link": "https://lp/pub/2",
                        }
                    ]
                }
            ),
            pack.source_file_urls_url("https://lp/pub/2"): _json(
                ["https://launchpad.net/ubuntu/+sourcefiles/gcc-13_13.3.0.orig.tar.gz"]
            ),
        }
    )
    items = pack.plan(
        dockerfile=DOCKERFILE,
        lock=LOCK,
        sources_txt=SOURCES,
        urlopen=web,
    )
    rels = [item.relpath for item in items]
    assert "verilator/verilator-v5.046.tar.gz" in rels
    assert "pdk/common.tar.zst" in rels
    assert "pypi/cocotb-2.1.0.tar.gz" in rels
    assert "pypi/pytest-9.2.0.tar.gz" in rels
    assert any(rel.startswith("ubuntu/make-dfsg_4.3-4.1build2/") for rel in rels)
    assert any(rel.startswith("ubuntu/gcc-13_13.3.0-6ubuntu2/") for rel in rels)


def test_plan_without_sdist_raises(pack: Any) -> None:
    web = FakeOpen({"https://pypi.org/pypi/cocotb/2.1.0/json": _json({"urls": []})})
    with pytest.raises(pack.BundleError, match="no sdist"):
        pack.plan(
            dockerfile=DOCKERFILE,
            lock="cocotb==2.1.0 \\\n    --hash=sha256:00\n",
            sources_txt=None,
            urlopen=web,
            include_ubuntu=False,
        )


def _wheel_doc(name: str, license_expression: str, filenames: list[str]) -> dict[str, Any]:
    return {
        "info": {
            "license_expression": license_expression,
            "project_urls": {"Source Code": f"https://github.com/example/{name}"},
        },
        "urls": [
            {
                "packagetype": "bdist_wheel",
                "url": f"https://files.pythonhosted.org/{filename}",
                "filename": filename,
                "digests": {"sha256": "cc"},
            }
            for filename in filenames
        ],
    }


def test_wheel_only_permissive_package_bundles_its_wheel(pack: Any, tmp_path: Path) -> None:
    doc = _wheel_doc("yowasp-yosys", "ISC", ["yowasp_yosys-0.62-py3-none-any.whl"])
    web = FakeOpen({"https://pypi.org/pypi/yowasp-yosys/0.62/json": _json(doc)})
    items = pack.plan(
        dockerfile=DOCKERFILE,
        lock="yowasp-yosys==0.62 \\\n    --hash=sha256:00\n",
        sources_txt=None,
        urlopen=web,
        include_ubuntu=False,
    )
    wheel = [item for item in items if item.relpath.startswith("pypi/")]
    assert [item.relpath for item in wheel] == ["pypi/yowasp_yosys-0.62-py3-none-any.whl"]
    assert wheel[0].sha256 == "cc"
    manifest = tmp_path / "MANIFEST.txt"
    pack.write_manifest(manifest, items, digest="sha256:abc")
    text = manifest.read_text(encoding="utf-8")
    assert "packages with no sdist (wheel included instead):" in text
    assert "https://github.com/example/yowasp-yosys" in text


def test_wheel_only_package_with_changed_licence_fails(pack: Any) -> None:
    doc = _wheel_doc("amaranth-yosys", "GPL-3.0-only", ["amaranth_yosys-1-py3-none-any.whl"])
    web = FakeOpen({"https://pypi.org/pypi/amaranth_yosys/1/json": _json(doc)})
    with pytest.raises(pack.BundleError, match=re.escape("GPL-3.0-only")):
        pack.plan(
            dockerfile=DOCKERFILE,
            lock="amaranth_yosys==1 \\\n    --hash=sha256:00\n",
            sources_txt=None,
            urlopen=web,
            include_ubuntu=False,
        )


def test_wheel_only_package_needs_exactly_one_pure_wheel(pack: Any) -> None:
    doc = _wheel_doc(
        "yowasp-runtime",
        "ISC",
        ["yowasp_runtime-1-cp312-abi3-manylinux_x86_64.whl"],
    )
    web = FakeOpen({"https://pypi.org/pypi/yowasp-runtime/1/json": _json(doc)})
    with pytest.raises(pack.BundleError, match="0 pure wheels"):
        pack.plan(
            dockerfile=DOCKERFILE,
            lock="yowasp-runtime==1 \\\n    --hash=sha256:00\n",
            sources_txt=None,
            urlopen=web,
            include_ubuntu=False,
        )


def test_repo_lock_packages_without_sdist_are_on_the_wheel_list(pack: Any) -> None:
    # The allowlist names only packages the lock really pins, so a stale entry
    # can't quietly excuse a future package of the same name.
    lock = (REPO_ROOT / "docker" / "requirements.lock").read_text(encoding="utf-8")
    locked = {pack.normalize_name(name) for name, _ in pack.lock_packages(lock)}
    assert set(pack.WHEEL_ONLY_PERMISSIVE) <= locked


def test_fetch_item_checks_sha256(pack: Any, tmp_path: Path) -> None:
    payload = b"hello-source"
    digest = hashlib.sha256(payload).hexdigest()
    web = FakeOpen({"https://example/a.tar.gz": payload})
    dest = tmp_path / "a.tar.gz"
    pack.fetch_item(
        pack.FetchItem("a.tar.gz", "https://example/a.tar.gz", digest), dest, urlopen=web
    )
    assert dest.read_bytes() == payload
    with pytest.raises(pack.BundleError, match="sha256 mismatch"):
        pack.fetch_item(
            pack.FetchItem("a.tar.gz", "https://example/a.tar.gz", "00" * 32),
            tmp_path / "bad.tar.gz",
            urlopen=web,
        )


def test_build_bundle_writes_tarball_and_manifest(pack: Any, tmp_path: Path) -> None:
    payload = b"body"
    digest = hashlib.sha256(payload).hexdigest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        f"ARG SKY130_OPEN_PDKS=abc\nARG PDK_COMMON_SHA256={digest}\nARG PDK_HD_SHA256={digest}\n"
    )
    lock = tmp_path / "requirements.lock"
    lock.write_text("cocotb==2.1.0 \\\n    --hash=sha256:00\n")
    sources = tmp_path / "SOURCES.txt"
    sources.write_text("  make 1  <-  make-dfsg 1\n")
    offer = tmp_path / "OFFER.txt"
    offer.write_text("offer\n")
    ciel = "https://github.com/fossi-foundation/ciel-releases/releases/download/sky130-abc"
    web = FakeOpen(
        {
            pack.VERILATOR_TARBALL: payload,
            f"{ciel}/common.tar.zst": payload,
            f"{ciel}/sky130_fd_sc_hd.tar.zst": payload,
            "https://pypi.org/pypi/cocotb/2.1.0/json": _json(
                {
                    "urls": [
                        {
                            "packagetype": "sdist",
                            "url": "https://files.pythonhosted.org/cocotb-2.1.0.tar.gz",
                            "filename": "cocotb-2.1.0.tar.gz",
                            "digests": {"sha256": digest},
                        }
                    ]
                }
            ),
            "https://files.pythonhosted.org/cocotb-2.1.0.tar.gz": payload,
            pack.published_sources_url("make-dfsg", "1"): _json(
                {"entries": [{"status": "Published", "self_link": "https://lp/pub"}]}
            ),
            pack.source_file_urls_url("https://lp/pub"): _json(["https://lp/make.dsc"]),
            "https://lp/make.dsc": payload,
        }
    )
    output = tmp_path / "sources.tar.xz"
    pack.build_bundle(
        output=output,
        digest="sha256:abc",
        dockerfile=dockerfile,
        lock=lock,
        sources_txt=sources,
        extra_docs=[offer],
        urlopen=web,
        workdir=tmp_path / "tree",
    )
    assert output.is_file()
    manifest = (tmp_path / "MANIFEST.txt").read_text()
    assert "sha256:abc" in manifest
    assert "cocotb-2.1.0.tar.gz" in manifest
    with tarfile.open(output, "r:xz") as tar:
        names = tar.getnames()
    assert any(name.endswith("OFFER.txt") for name in names)
    assert any(name.endswith("SOURCES.txt") for name in names)
    assert any(name.endswith("MANIFEST.txt") for name in names)


def test_plan_only_prints_urls(
    pack: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        "ARG SKY130_OPEN_PDKS=x\nARG PDK_COMMON_SHA256=00\nARG PDK_HD_SHA256=00\n"
    )
    lock = tmp_path / "lock"
    lock.write_text("")
    assert (
        pack.main(
            [
                "--plan-only",
                "--skip-pypi",
                "--skip-ubuntu",
                "--digest",
                "sha256:x",
                "--output",
                str(tmp_path / "out.tar.xz"),
                "--dockerfile",
                str(dockerfile),
                "--lock",
                str(lock),
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "verilator-v5.046.tar.gz" in out
    assert "pdk/common.tar.zst" in out


def test_extract_sources_from_image_reports_docker_errors(
    pack: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Result:
        returncode = 1
        stderr = "no such image"
        stdout = ""

    monkeypatch.setattr(pack.subprocess, "run", lambda *a, **k: Result())
    with pytest.raises(pack.BundleError, match=r"SOURCES\.txt"):
        pack.extract_sources_from_image("missing:tag")


def test_repo_dockerfile_pins_are_in_the_packer(pack: Any) -> None:
    text = (REPO_ROOT / "docker" / "Dockerfile").read_text()
    args = pack.dockerfile_args(text)
    assert re.fullmatch(r"[0-9a-f]{40}", args["SKY130_OPEN_PDKS"])
    items = pack.pdk_items(args)
    assert items[0].sha256 == args["PDK_COMMON_SHA256"]
    assert args["SKY130_OPEN_PDKS"] in items[0].url
