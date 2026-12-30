"""Offline regression cases for V60.7; synthetic timestamps are not live evidence."""
import copy
import datetime as dt
import unittest
import test_discovery_precision_lanes as p

NOW=p.ts(p.AS_OF)

def obs(i=1, stamp=None, date=None, basis=None, endpoint="https://example.org/feed", link="https://example.org/article", observed=p.AS_OF, historical=None):
    return dict(observation_id=str(i),link=link,endpoint=endpoint,route_key=p.route_key(endpoint),
        observed_at_utc=observed,declared_date_utc=stamp,declared_calendar_date=date,
        date_basis=basis,historical_date_state=historical)

def timestamp(age,i=1,**kwargs):
    return obs(i,stamp=(NOW-age).isoformat(),basis="rss_pubDate",**kwargs)

def label(date,i=1,**kwargs):
    return obs(i,date=date,basis="observed_listing_card_label",**kwargs)

class LaneCases(unittest.TestCase):
    def check(self,rows,lane,reason=None):
        r=p.project(rows,NOW)[0]
        self.assertEqual(r["lane"],lane)
        if reason:self.assertEqual(r["reason"],reason)
        self.assertTrue(all(r[k] is False for k in p.FLAGS))
        self.assertIsNone(r["reviewed_category_tags"])
        self.assertEqual(r["observations"],rows)
        return r
    def test_exact_36h(self):self.check([timestamp(dt.timedelta(hours=36))],"fresh_news")
    def test_over_36h(self):self.check([timestamp(dt.timedelta(hours=36,microseconds=1))],"contextual_discovery")
    def test_exact_7d(self):self.check([timestamp(dt.timedelta(days=7))],"contextual_discovery")
    def test_over_7d(self):self.check([timestamp(dt.timedelta(days=7,microseconds=1))],"held","older_timestamp")
    def test_future_tolerance(self):self.check([timestamp(dt.timedelta(hours=-1))],"fresh_news")
    def test_future_excess(self):self.check([timestamp(dt.timedelta(hours=-1,microseconds=-1))],"held","future_timestamp")
    def test_calendar_today(self):self.check([label("2026-12-30")],"contextual_discovery")
    def test_calendar_six_days(self):self.check([label("2026-12-24")],"contextual_discovery")
    def test_calendar_seven_days(self):self.check([label("2026-12-23")],"held")
    def test_future_calendar(self):self.check([label("2026-12-31")],"held")
    def test_missing(self):self.check([obs()],"unconfirmed","no_usable_date_declaration")
    def test_nonpublication_basis(self):self.check([obs(stamp=p.AS_OF,basis="updated")],"unconfirmed")
    def test_unzoned(self):self.check([obs(stamp="2026-12-30T09:00:00",basis="rss_pubDate")],"unconfirmed")
    def test_negative_zero_zone(self):self.check([obs(stamp="2026-12-30T09:00:00-00:00",basis="rss_pubDate")],"unconfirmed")
    def test_invalid_calendar(self):self.check([label("2026-02-30")],"unconfirmed")
    def test_conflicting_calendar(self):self.check([label("2026-12-29"),label("2026-12-30",2)],"unconfirmed","conflicting_declarations")
    def test_conflicting_timestamp(self):self.check([timestamp(dt.timedelta(hours=1)),timestamp(dt.timedelta(hours=2),2)],"unconfirmed")
    def test_normalized_same_instant(self):
        self.check([obs(stamp="2026-12-30T09:00:00Z",basis="atom_published"),obs(2,stamp="2026-12-30T17:00:00+08:00",basis="rss_pubDate")],"fresh_news")
    def test_mixed_compatible(self):self.check([timestamp(dt.timedelta(hours=1)),label("2026-12-30",2)],"fresh_news")
    def test_mixed_needs_review(self):self.check([timestamp(dt.timedelta(hours=1)),label("2026-12-29",2)],"unconfirmed","mixed_precision_reconciliation_required")
    def test_unknown_not_overwritten(self):
        rows=[obs(),label("2026-12-30",2,endpoint="https://example.org/list")]
        snapshot=copy.deepcopy(rows)
        r=self.check(rows,"contextual_discovery")
        self.assertEqual(rows,snapshot);self.assertEqual(r["unknown_observations"],1)
        self.assertEqual(len(r["route_keys"]),2)
    def test_invalid_not_overwritten(self):self.check([obs(historical="conflicting"),label("2026-12-30",2)],"unconfirmed")
    def test_duplicate_observation(self):
        with self.assertRaises(ValueError):p.project([obs(),obs()],NOW)
    def test_wrong_route_key(self):
        x=obs();x["route_key"]="wrong"
        with self.assertRaises(ValueError):p.project([x],NOW)
    def test_future_observation(self):
        with self.assertRaises(ValueError):p.project([obs(observed=(NOW+dt.timedelta(seconds=1)).isoformat())],NOW)
    def test_exact_only(self):
        rows=[obs(),obs(2,link="https://example.org/article?x=1")]
        self.assertEqual(len(p.project(rows,NOW)),2)
    def test_hkt_calendar_boundary(self):
        rows=[label("2026-12-31",observed="2026-12-30T16:00:00Z")]
        r=p.project(rows,p.ts("2026-12-30T16:00:00Z"))[0]
        self.assertEqual(r["lane"],"contextual_discovery")

if __name__=="__main__":unittest.main()
