import unittest
import test_source_editorial_utility as q
def data(*rows):
    return {"collected_at":"same","articles":[dict(title=t,url=u,source=s,category="test") for u,t,s in rows]}
class Utility(unittest.TestCase):
    def test_case_normalization(self): self.assertEqual(q.norm("Ａ B: TEST"),"a b test")
    def test_exact(self):self.assertTrue(q.signal("Example - new","example new")[2])
    def test_cross_language_not_identity(self):self.assertEqual(q.signal("李家超赴京述職","Chief executive visits Beijing"),(0,0,False))
    def test_no_signal_not_novel(self):self.assertEqual(q.signal("alpha beta gamma","delta epsilon zeta"),(0,0,False))
    def test_identical_baseline_fence(self):
        b=data(("https://a.test/a","Alpha beta gamma","a"))
        e=data(("https://a.test/a","Changed","a"),("https://b.test/a","New headline","b"))
        with self.assertRaises(ValueError):q.compare(b,e)
    def test_cutoff(self):
        b=data();e=data();e["collected_at"]="other"
        with self.assertRaises(ValueError):q.compare(b,e)
    def test_duplicate_fence(self):
        b=data(("https://a.test/a","Test text","a"),("https://a.test/a","Other text","a"))
        with self.assertRaises(ValueError):q.compare(b,b)
    def test_direct_url_same_title(self):
        b=data(("https://news.google.com/rss/articles/a","Alpha beta gamma","a"))
        e=data(("https://news.google.com/rss/articles/a","Alpha beta gamma","a"),("https://a.test/a","Alpha beta gamma","a"))
        r=q.compare(b,e);self.assertEqual(len(r),1);self.assertEqual(r[0]["lexical_lane"],"exact_normalized_title")
    def test_low_recognition_not_novel(self):
        b=data(("https://a.test/a","李家超赴京述職","a"))
        e=data(("https://a.test/a","李家超赴京述職","a"),("https://b.test/a","Chief executive visits Beijing","b"))
        self.assertEqual(q.compare(b,e)[0]["lexical_lane"],"weak_or_no_lexical_signal")
    def test_sample_stable_and_no_forced_fill(self):
        rows=[dict(publisher="x",case_id=str(i),lexical_lane="weak_or_no_lexical_signal") for i in range(6)]
        self.assertEqual(q.sample(rows),q.sample(rows[::-1]));self.assertEqual(len(q.sample(rows)),2)
    def test_same_title_different_publisher_not_independent_proof(self):
        self.assertEqual(q.signal("Alpha beta gamma","Alpha beta gamma"),(1.,3,True))
if __name__=="__main__":unittest.main()
