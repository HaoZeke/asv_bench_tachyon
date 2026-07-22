from __future__ import annotations

import json
from pathlib import Path

from asv_bench_tachyon.profiles import (
    profile_key,
    publish,
    register_profile,
    sanitize_name,
    write_profiles_json,
)


def test_sanitize_and_key():
    assert sanitize_name("a.b:c(1)") == "a.b_c_1_"
    assert profile_key("bench.x") == "bench.x"
    assert profile_key("bench.x", 12) == "bench.x@12"


def test_register_and_publish(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src = tmp_path / "profiles" / "tachyon"
    html = src / "bench.sample_hot.html"
    html.parent.mkdir(parents=True)
    html.write_text("<html>fg</html>", encoding="utf-8")
    register_profile("bench.sample_hot", html, rev=30, profile_dir=src)

    site = tmp_path / "html"
    site.mkdir()
    (site / "index.json").write_text("{}", encoding="utf-8")
    # pre-existing other plugin entry
    write_profiles_json(site, {"other.ray_x": "profiles/memray/other.html"})

    paths = publish(site, from_dir=src, rev=None, merge=True)
    assert paths["bench.sample_hot"] == "profiles/tachyon/bench.sample_hot.html"
    assert paths["bench.sample_hot@30"] == "profiles/tachyon/bench.sample_hot.html"
    assert paths["other.ray_x"] == "profiles/memray/other.html"
    dest = site / "profiles" / "tachyon" / "bench.sample_hot.html"
    assert dest.is_file()
    data = json.loads((site / "profiles.json").read_text(encoding="utf-8"))
    assert "paths" in data
