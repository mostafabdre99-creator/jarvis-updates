import pytest

from backend import quick, tabs
from tools import open_item


@pytest.mark.parametrize("title,site", [
    ("cats - YouTube - Brave", "youtube"), ("(3) قطط - YouTube - Brave", "youtube"), ("YouTube - Brave", "youtube"),
    ("كيف تتعلم YouTube بسرعة - منتدى - Brave", None), ("قطط - Google Search - Brave", "google"), ("قطط - بحث Google‏ - Brave", "google"),
    ("Home / X - Brave", "x"), ("torvalds/linux - GitHub - Google Chrome", "github"), ("New Tab - Brave", None),
    ("(1) Facebook - Brave", "facebook"), ("Facebook - Brave", "facebook"), ("Google Drive - Brave", "drive"),
])
def test_site_from_title(title, site):
    assert tabs.site_of_title(title.replace("\u200f", "")) == site


@pytest.mark.parametrize("url,site", [("youtube.com/watch?v=1", "youtube"), ("https://www.youtube.com/", "youtube"), ("google.com/maps/@30,31", "maps"),
                                      ("google.com/search?q=x", "google"), ("evil-youtube.com", None), ("youtube.com.evil.io/x", None)])
def test_site_from_url(url, site):
    assert tabs.site_of_url(url) == site


def one(text, here=None):
    r = quick.match_all(text, lambda n: False, lambda: here)
    return r and [(q.tool, q.args) for q in r]


def test_search_goes_to_open_site():
    assert one("ابحث عن قطط مضحكة", "youtube") == [("open_item", {"name": "youtube", "search": "قطط مضحكه"})]
    assert one("دور على اغنية انت عمري هنا", "youtube")[0][1]["search"] == "اغنيه انت عمري"
    assert one("search for lofi music", "youtube")[0][1] == {"name": "youtube", "search": "lofi music"}
    assert one("ابحث عن قطط في جوجل", "youtube")[0][1]["name"] == "جوجل"   # المكان الصريح أولى
    assert one("ابحث عن قطط") is None                                      # لا موقع مفتوح: النموذج يبحث ويجيب
    assert one("دور على ملف الميزانية", "youtube") is None
    assert one("ابحث عن قطط", "netflix") is None


def test_new_tab_only_when_asked():
    assert one("افتح يوتيوب في صفحة جديدة") == [("open_item", {"name": "يوتيوب", "site": True, "new_tab": True})]
    assert one("open youtube in a new tab")[0][1]["new_tab"] is True
    assert "new_tab" not in one("افتح يوتيوب")[0][1]


def test_tool_reuses_tab_or_opens(monkeypatch):
    opened, used = [], []
    monkeypatch.setattr(open_item.web, "open_url", lambda u, b=None: opened.append(u))
    monkeypatch.setattr(open_item.tabs, "reuse", lambda site, url, b, nav: used.append((site, b, nav)) or True)
    ctx = type("C", (), {"apps": None})()
    assert open_item.open_item(ctx, "youtube", search="قطط")["same_tab"] and not opened
    open_item.open_item(ctx, "youtube", site=True)
    assert used == [("youtube", None, True), ("youtube", None, False)]
    open_item.open_item(ctx, "youtube", search="قطط", new_tab=True)
    assert len(opened) == 1 and len(used) == 2
    monkeypatch.setattr(open_item.tabs, "reuse", lambda *a: 1 / 0)
    assert open_item.open_item(ctx, "youtube", search="قطط")["same_tab"] is False and len(opened) == 2
