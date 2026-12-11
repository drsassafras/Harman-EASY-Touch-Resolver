"""The logo files are what dev/icons.py draws (no Home Assistant or browser needed: the PNGs, which Chromium draws,
are checked by `python3 dev/icons.py check`)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).parent.parent
BRAND = ROOT / "custom_components" / "harman_easytouch_resolver" / "brand"


def _icons():
    spec = importlib.util.spec_from_file_location("harman_icons", ROOT / "dev" / "icons.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_logo_svgs_are_what_dev_icons_draws():
    for path, svg in _icons().svgs().items():
        assert Path(path).read_text(encoding="utf-8") == svg, f"{path}: remake it with python3 dev/icons.py"


def test_every_size_shows_one_drawing():
    icons = _icons()
    for svg in icons.svgs().values():
        assert svg.count('<g class="v s') == len(icons.FROM)


def test_brand_icons_light_and_dark_exist():
    for name in ("icon.png", "icon@2x.png", "dark_icon.png", "dark_icon@2x.png"):
        assert (BRAND / name).is_file(), name


def test_callboard_shows_the_tab_logo():
    assert 'icon = "docs/logo/stove-tab.svg"' in (ROOT / "callboard.toml").read_text(encoding="utf-8")
