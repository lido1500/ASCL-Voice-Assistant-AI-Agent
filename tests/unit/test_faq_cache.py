import time

from ascl.cache.faq_cache import FAQCache


def test_put_and_get():
    c = FAQCache(max_size=4, ttl_seconds=60)
    c.put("k1", "v1")
    assert c.get("k1") == "v1"


def test_miss_returns_none():
    c = FAQCache()
    assert c.get("absent") is None


def test_ttl_expires():
    c = FAQCache(max_size=4, ttl_seconds=0)
    c.put("k", "v")
    time.sleep(0.01)
    assert c.get("k") is None


def test_lru_eviction():
    c = FAQCache(max_size=2, ttl_seconds=60)
    c.put("a", "1")
    c.put("b", "2")
    c.put("c", "3")   # evicts 'a'
    assert c.get("a") is None
    assert c.get("b") == "2"
    assert c.get("c") == "3"


def test_clear():
    c = FAQCache()
    c.put("k", "v")
    c.clear()
    assert c.get("k") is None
    assert len(c) == 0
