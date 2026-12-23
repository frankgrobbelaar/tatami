"""The licence check and the notices file that every installer and release carries."""

from pathlib import Path

import pytest
from third_party_notices import (
    MICROSOFT,
    WINDOWS,
    Part,
    allowed,
    cpp_runtime,
    downloaded_only,
    downloaded_parts,
    is_licence_file,
    is_windows_runtime,
    render,
    sources_in,
)

MIT = """MIT License

Copyright (c) 2020 Someone

Permission is hereby granted, free of charge, to any person obtaining a copy..."""


@pytest.mark.parametrize(
    "expression",
    [
        "MIT",
        "MIT OR Apache-2.0",
        "MIT/Apache-2.0",  # Cargo's old spelling
        "Apache-2.0 / MIT",
        "(MIT OR Apache-2.0) AND Unicode-3.0",
        "Apache-2.0 WITH LLVM-exception",
        "GPL-2.0-or-later WITH Bootloader-exception",  # PyInstaller
        "MIT OR GPL-3.0-only",  # Tatami takes the MIT choice
        "MPL-2.0",
        MICROSOFT,  # not open source, but free to pass on: its C++ runtime
        f"MIT AND {MICROSOFT}",  # ONNX Runtime, with Microsoft's DirectML inside
    ],
)
def test_licences_tatami_can_meet(expression: str):
    assert allowed(expression)


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "GPL-3.0-only",
        "LGPL-2.1-or-later",
        "MIT AND GPL-3.0-only",  # both apply, and one can't be met
        "GPL-3.0-only WITH Classpath-exception-2.0",
        "LicenseRef-Proprietary",
        "MIT OR",
        "(MIT",
        "MIT Apache-2.0",  # no operator between them
    ],
)
def test_licences_that_stop_the_build(expression: str):
    assert not allowed(expression)


@pytest.mark.parametrize(
    "name",
    [
        "LICENSE",
        "LICENSE.txt",
        "LICENSE-MIT",
        "license-apache.md",
        "LICENCE",
        "LICENSES.txt",
        "UNLICENSE",
        "COPYING",
        "NOTICE",
        "AUTHORS.md",
        "ThirdPartyNotices.txt",  # ONNX Runtime's, for what's built into it
        "THIRD-PARTY-NOTICES.txt",
    ],
)
def test_licence_files_are_recognised(name: str):
    assert is_licence_file(name)


@pytest.mark.parametrize(
    "name",
    ["license.py", "license.rs", "README.md", "Cargo.toml", "lib.rs", "third_party_notices.py"],
)
def test_other_files_are_not(name: str):
    assert not is_licence_file(name)


def test_files_are_read_from_pyinstallers_records():
    fastapi = r"C:\venv\Lib\site-packages\fastapi\__init__.py"
    record = (
        r"C:\build\PYZ-00.pyz",
        [
            ("fastapi", fastapi, "PYMODULE"),
            ("W ignore", "", "OPTION"),  # not a file
            ("pyi_rth_inspect", ("nested", r"C:\x\pyi_rth_inspect.py", "PYSOURCE"), "X"),
        ],
    )

    assert list(sources_in(record)) == [Path(fastapi), Path(r"C:\x\pyi_rth_inspect.py")]


def test_microsofts_cpp_runtime_is_known_only_as_windows_own_copy():
    """Python needs it; a copy another program left on PATH could be any version."""
    assert is_windows_runtime(WINDOWS / "MSVCP140_1.dll")
    assert is_windows_runtime(Path(str(WINDOWS).upper()) / "vcruntime140.dll")
    assert not is_windows_runtime(Path(r"C:\Program Files\ImageMagick-7.1\MSVCP140_1.dll"))
    assert not is_windows_runtime(Path(r"C:\Program Files\Java\jdk-25\bin\msvcp140.dll"))
    assert not is_windows_runtime(WINDOWS / "d3d12.dll")  # Windows' own, never carried


def test_microsofts_cpp_runtime_is_one_part_of_the_engine():
    (part,) = cpp_runtime(["vcruntime140.dll", "msvcp140_1.dll", "msvcp140.dll"])

    assert (
        part.name == "Microsoft Visual C++ runtime (msvcp140.dll, msvcp140_1.dll, vcruntime140.dll)"
    )
    assert part.licence == MICROSOFT
    assert "Tatami's licence doesn't cover it" in " ".join(part.texts[0].split())
    assert cpp_runtime([]) == []


def test_the_notices_show_each_licence_text_once():
    sections = {
        "The shell (Rust)": [
            Part("a", "1.0.0", "MIT", "https://crates.io/crates/a/1.0.0", (MIT,)),
            Part("b", "2.0.0", "MIT", "https://crates.io/crates/b/2.0.0", (MIT + "\n",)),
            Part("NSIS", "", "Zlib", "https://nsis.sourceforge.io"),
        ]
    }

    text = render("0.1.0", sections)

    assert text.startswith("Third-party notices for Tatami 0.1.0\n")
    assert "  1. The shell (Rust): 3\n" in text
    assert text.count("Copyright (c) 2020 Someone") == 1
    assert "b 2.0.0\nLicence: MIT\nSource: https://crates.io/crates/b/2.0.0\n" in text
    assert "(The licence text is the same as for a 1.0.0, above.)" in text
    assert "NSIS\nLicence: Zlib\n" in text
    assert "It comes with no licence file; the licence named above applies." in text


def test_what_tatami_downloads_is_told_apart_from_what_it_ships():
    found = {part.name: part for part in downloaded_parts()}

    # WebView2 is the installer's to fetch, not Tatami's
    assert list(found) == ["ffmpeg", "dovi_tool", "hdr10plus_tool", "Whisper small"]
    ffmpeg = found["ffmpeg"]
    assert (ffmpeg.version, ffmpeg.licence) == ("9.1", "LGPL-3.0-or-later")
    assert ffmpeg.source == "https://ffmpeg.org"
    assert not allowed(ffmpeg.licence)  # Tatami couldn't ship it: it never does
    note = " ".join(ffmpeg.texts[0].split())
    assert note.startswith("Not inside Tatami: the PC downloads it from https://github.com/BtbN/")
    assert "the first time it starts" in note
    assert "size and SHA-256 match the list" in note
    assert "keeps its licence files beside it in Tatami's tools folder" in note
    for name in ("dovi_tool", "hdr10plus_tool"):  # their licence fetched beside them
        tool = found[name]
        assert tool.licence == "MIT"
        assert allowed(tool.licence)
        assert tool.source == f"https://github.com/quietvoid/{name}"
        told = " ".join(tool.texts[0].split())
        assert "the first time it starts" in told
        assert "keeps its licence files beside it in Tatami's tools folder" in told

    whisper = found["Whisper small"]
    assert (whisper.licence, whisper.source) == ("MIT", "https://github.com/openai/whisper")
    assert allowed(whisper.licence)
    note = " ".join(whisper.texts[0].split())
    assert note.startswith("Not inside Tatami: the PC downloads it from https://huggingface.co/")
    assert "the first time it's needed" in note

    text = render("0.2.0", {"The installer": []}, list(found.values()))

    assert "  2. Downloaded to the PC, never shipped: 4\n" in text
    assert text.index("Downloaded to the PC, never shipped") > text.index("1. The installer")
    assert "ffmpeg 9.1\nLicence: LGPL-3.0-or-later\nSource: https://ffmpeg.org\n" in text
    assert "None of them ships inside" in " ".join(text.split())


def test_without_downloads_the_notices_list_only_what_ships():
    text = render("0.2.0", {"The installer": []})

    assert "Downloaded to the PC" not in text


@pytest.mark.parametrize(
    "name",
    [
        "ffmpeg.exe",
        "ffprobe.exe",
        "ffplay.exe",
        "avcodec-63.dll",
        "AVFORMAT-63.DLL",
        "avfilter-12.dll",
        "avutil-61.dll",
        "avdevice-63.dll",
        "swresample-7.dll",
        "swscale-10.dll",
    ],
)
def test_a_bundle_carrying_what_tatami_only_downloads_stops_the_build(name: str):
    assert downloaded_only(Path(r"C:\build\_internal") / name)


@pytest.mark.parametrize(
    "name", ["python314.dll", "vcruntime140.dll", "sqlite3.dll", "libcrypto-3.dll", "_avx.pyd"]
)
def test_what_tatami_ships_isnt_taken_for_a_download(name: str):
    assert not downloaded_only(Path(r"C:\build\_internal") / name)
