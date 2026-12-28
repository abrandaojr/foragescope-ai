"""Compare the scoring in the browser (rules.js) with an independent Python version, and check hand-computed scores."""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = json.loads((ROOT / "config/forages.json").read_text())["profiles"]


def node(code):
    rules = (ROOT / "codes/atlas/rules.js").read_text()
    return json.loads(subprocess.run(["node", "-"], input=rules + code, capture_output=True, text=True, check=True).stdout)


def factor(v, limits):
    low, first, last, high = limits
    if (low is not None and v < low) or (high is not None and v > high):
        return 0
    rise = 100 if v >= first or low is None or first == low else 100 * (v - low) / (first - low)
    fall = 100 if v <= last or high is None or high == last else 100 * (high - v) / (high - last)
    return min(rise, fall)


def score(p, e):
    frost = 100 if p["cold"] is None or e["cold"] >= p["cold"] else 0
    dry = 100 if p["dry"] is None or e["dry"] <= p["dry"] else 0
    return min(factor(e["rain"], p["rain"]), factor(e["temp"], p["temp"]), frost, dry, factor(e["ph"], p["ph"]), e["soil"][p["id"]])


class Rules(unittest.TestCase):
    def test_same_scores_as_python(self):
        places = [{"rain": r, "temp": t, "cold": t - 10, "dry": d, "ph": h, "soil": {p["id"]: g for p in PROFILES}} for g in (0, 60, 100) for r in (0, 90, 300, 725, 1000, 1500, 2600, 4000, 6000) for t in (4, 15, 21.4, 26, 33, 44) for d in (0, 4, 6, 9, 12) for h in (3.2, 4.5, 5.5, 6.8, 8.1, 10)]
        found = node(f"console.log(JSON.stringify({json.dumps(PROFILES)}.map(p=>{json.dumps(places)}.map(e=>scoreOf(p,e)))))")
        for p, row in zip(PROFILES, found):
            for e, got in zip(places, row):
                self.assertAlmostEqual(got, score(p, e), 6, (p["id"], e))

    def test_hand_computed(self):
        buffel = next(p for p in PROFILES if p["id"] == "ciliaris")  # rainfall 100, 300, 750, 1000; pH 5.5, 7, 8, 8.5
        env = dict(rain=875, temp=25, cold=15, dry=8, ph=7.5, soil={"ciliaris": 90})
        self.assertAlmostEqual(node(f"console.log(scoreOf({json.dumps(buffel)},{json.dumps(env)}))"), 50)

    def test_exact_threshold_is_a_fit(self):
        gamba = next(p for p in PROFILES if p["id"] == "gayanus")  # pH falls from 100 at 6.5 to 0 at 7.5, so 6.9 scores 60
        self.assertEqual(node(f"console.log(rangeScore(69/10,{json.dumps(gamba['ph'])}))"), 60)

    def test_dry_year_uses_local_rain(self):
        self.assertEqual(node("console.log(applyChange({rain:1000,share:.7,temp:20,cold:9,dry:3,ph:6},{rain:-10,temp:1,ph:0,dryYear:true}).rain)"), 630)

    def test_ranges_are_ordered(self):
        for p in PROFILES:
            for key in ("rain", "temp", "ph"):
                known = [v for v in p[key] if v is not None]
                self.assertEqual(known, sorted(known), (p["id"], key))

    def test_table_sums(self):
        code = """const n=3,b=new Uint8Array(45);b.set([145,2,145,150,150,150,20,20,20,4,4,4,72,72,72,0,0,1,0,0,1]);
        const f=new Float32Array([100,40,5,10,0,0]);b.set(new Uint8Array(f.buffer),21);const t=readTable(b,1.0254,1),p=%s;
        const soils={forages:['ciliaris'],scores:Array.from({length:258},(_,i)=>[i===257?20:100])};
        const r=summarize(t,[p],{rain:0,temp:0,ph:0},'both',60,soils);console.log(JSON.stringify([r.total,r.forages.ciliaris.fit,r.none,r.forages.ciliaris.limits[0],r.forages.ciliaris.limits[5]]))""" % json.dumps(next(p for p in PROFILES if p["id"] == "ciliaris"))
        # Rainfall classes 145 and 2 are 760 and 21 mm: the first fits, the second is below 100 mm. The third has soil class 257, with 20 of 100.
        self.assertEqual(node(code), [155, 110, 45, 40, 5])


if __name__ == "__main__":
    unittest.main()
