from __future__ import annotations

from pathlib import Path


def main() -> None:
    repository = Path(__file__).resolve().parents[2]
    firmware_source = (
        repository
        / "CrowPanel Firmware"
        / "CrowPanelSpotify V2"
        / "src"
    )
    source = (firmware_source / "SpotifyUI.cpp").read_text(encoding="utf-8")
    pages = (firmware_source / "SpotifyUIPages.cpp").read_text(encoding="utf-8")

    required = (
        "bool queueStateChanged(",
        "bool mixerStateChanged(",
        "bool statusStateChanged(",
        "if (queueChanged)",
        "if (mixerChanged)",
        "if (metadataChanged)",
        "if (progressChanged)",
    )

    for marker in required:
        assert marker in source, marker

    visibility = pages[
        pages.index("void SpotifyUI::updatePageVisibility()"):
        pages.index("\n}", pages.index("void SpotifyUI::updatePageVisibility()"))
    ]
    assert "lv_obj_move_background(backgroundImageObject_);" not in visibility

    print("V9 render-cache source test passed.")


if __name__ == "__main__":
    main()
