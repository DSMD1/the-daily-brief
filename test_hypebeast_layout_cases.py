import datetime as dt
import tempfile
from pathlib import Path
import unittest
from urllib.error import HTTPError
import test_hypebeast_layout as h
NOW=dt.datetime(2026,12,30,10,tzinfo=dt.timezone.utc)
STAMP="2026-12-30T08:00:00Z"
def timebox(group,stamp=None,label="Dec 29, 2026"):
    return f'<div class="{group}"><span class="time"><time'+(f' class="timeago" datetime="{stamp}"' if stamp else '')+f'>{label}</time></span></div>'
def card(i=1,path=None,stamp=STAMP,second=None,sponsored=False,category="/fashion",extra="",label="Dec 29, 2026"):
    path=path or f'/2026/12/story-{i}';s=" post-box-presented-by" if sponsored else ""
    return f'<div id="post-{i}" class="post-box-container{s}"><a class="thumbnail" href="{path}"></a><div class="post-box-content-container"><div class="post-box-content-categories-title"><a class="category fashion-category" href="{category}">Fashion</a></div><div class="post-box-content-title"><a class="title" href="{path}"><h2>Example</h2></a></div><div class="post-box-content-meta">'+timebox("post-box-meta-author-time",stamp,label)+timebox("post-box-content-meta-time-info",stamp if second is None else second,label)+extra+'</div></div></div>'
def page(*cards):return ('<div id="latest-posts" class="tab-pane active"><div class="posts">'+"".join(cards)+'</div></div>').encode()
class Cases(unittest.TestCase):
    def test_observed_layout_old_held(self):
        r,c,d=h.compare(page(card()),NOW)
        self.assertEqual(len(r),1);self.assertEqual(d["previous_retained"],0);self.assertEqual(d["new_only"],1)
        self.assertEqual(r[0]["display_window"],"within_36h");self.assertEqual(r[0]["lane"],"unconfirmed");self.assertFalse(r[0]["source_ready"])
    def test_sponsor_excluded(self):
        r,c=h.layout(page(card(1,sponsored=True),card(2)),NOW)
        self.assertEqual(c["sponsored_excluded"],1);self.assertEqual(len(r),1)
    def test_sponsored_duplicate_not_promoted(self):
        r,c=h.layout(page(card(1,path="/2026/12/same",sponsored=True),card(2,path="/2026/12/same")),NOW)
        self.assertFalse(r);self.assertEqual(c["sponsored_duplicate_excluded"],1)
    def test_secondary_sponsor_marker(self):
        r,c=h.layout(page(card(extra='<div class="presented-by">Sponsor</div>')),NOW)
        self.assertEqual(c["sponsored_excluded"],1);self.assertEqual(len(r),0)
    def test_calendar(self):
        r,_=h.layout(page(card(stamp=None)),NOW);self.assertEqual(r[0]["lane"],"contextual_discovery")
    def test_old_calendar(self):
        r,_=h.layout(page(card(stamp=None,label="Dec 1, 2026")),NOW);self.assertEqual(r[0]["lane"],"held")
    def test_conflicting_timestamp(self):
        r,_=h.layout(page(card(second="2026-12-30T09:00:00Z")),NOW);self.assertEqual(r[0]["date_precision"],"unknown")
    def test_unzoned(self):
        r,_=h.layout(page(card(stamp="2026-12-30T08:00:00")),NOW);self.assertEqual(r[0]["date_precision"],"unknown")
    def test_relative_not_inferred(self):
        r,_=h.layout(page(card(stamp=None,label="1 hr ago")),NOW);self.assertEqual(r[0]["date_precision"],"unknown")
    def test_wrong_category(self):
        r,c=h.layout(page(card(category="/music")),NOW);self.assertEqual(c["invalid_link_or_title"],1);self.assertFalse(r)
    def test_scope_external(self):
        r,c=h.layout(page(card(path="https://elsewhere.test/2026/12/story")),NOW);self.assertFalse(r)
    def test_duplicate_id(self):
        r,c=h.layout(page(card(),card()),NOW)
        self.assertEqual(c["ambiguous_card"],2);self.assertFalse(r)
    def test_duplicate_url_conflict(self):
        r,c=h.layout(page(card(1,path="/2026/12/same"),card(2,path="/2026/12/same",stamp="2026-12-30T09:00:00Z")),NOW)
        self.assertEqual(c["conflicting_urls"],1);self.assertFalse(r)
    def test_scope_root(self):
        with self.assertRaises(h.base.Hold):h.layout(card().encode(),NOW)
    def test_header_directive(self):
        with self.assertRaises(h.base.Hold):h.layout(b'<meta name="robots" content="noarchive">'+page(card()),NOW)
    def test_cap(self):
        r,c=h.layout(page(*(card(i) for i in range(35))),NOW);self.assertEqual(len(r),30);self.assertEqual(c["cap_excluded"],5)
    def test_request_scope_and_archive(self):
        calls=[]
        def get(u):
            calls.append(u)
            return b"User-agent: *\nAllow: /" if u==h.ROBOTS else page(card())
        s,r=h.observe(get,lambda:NOW,"1","head")
        self.assertEqual(calls,[h.ROBOTS,h.ENDPOINT]);self.assertEqual(s["requests"],2)
        self.assertEqual(s["lane_counts"]["fresh_news"],0)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out";h.write(p,s,r);self.assertEqual(h.verify(p),s)
            (p/"private-leads.json").write_text("[]")
            with self.assertRaises(h.base.Hold):h.verify(p)
    def test_robots_disallow_no_listing(self):
        calls=[]
        def get(u):
            calls.append(u);return b"User-agent: *\nDisallow: /"
        s,r=h.observe(get,lambda:NOW,"1","head");self.assertEqual(calls,[h.ROBOTS]);self.assertFalse(r)
if __name__=="__main__":unittest.main()
