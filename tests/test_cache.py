from dibs.cache import Cache


def test_ttl(tmp_path):
    c = Cache(tmp_path / "c.sqlite3", ttl_seconds=10)
    c.set("k", {"a": 1}, now=100.0)
    assert c.get("k", now=105.0) == {"a": 1}
    assert c.get("k", now=111.0) is None
    assert c.get("missing") is None
    c.close()


def test_clear_and_keys(tmp_path):
    c = Cache(tmp_path / "c.sqlite3")
    c.set(Cache.make_key("q", {"x": 1}), [1])
    assert Cache.make_key("q", {"x": 1}) != Cache.make_key("q", {"x": 2})
    assert c.clear() == 1
    c.close()
