"""Choose the 100 researchers whose published work on forage adaptation is read first when the calculations are reviewed.

Nobody on the list was contacted, agreed to take part or approved anything. The names point to publications.
Source: Semantic Scholar papers that name one of the 16 forages, or tropical forages, together with a climate or soil limit.
Points of a paper: 1 + log2(1 + citations), shared by the square root of its number of authors. Half of the places are
divided among six topics, so that one large group does not take them all; the others go to the highest totals.
"""
import collections
import csv
import json
import math
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPERS = ROOT.parents[2] / "shared/forage_environment/inputs/forage_adaptation_papers_semantic_scholar.json"
PLANT = re.compile(r"brachiaria|urochloa|megathyrsus|panicum maximum|guinea ?grass|cenchrus|buffel|pennisetum|elephant ?grass|napier|kikuyu|chloris gayana|rhodes ?grass|andropogon gayanus|gamba|cynodon|star ?grass|paspalum|bahia ?grass|stylosanthes|centrosema|arachis pintoi|leucaena|tropical (forage|pasture|grass|legume)|forage (grass|legume)|forrageir|capim", re.I)
OTHER = re.compile(r"rumen|in vitro|cows?\b|steer|heifer|goat|sheep|lamb|milk|digest|silage|larva|spodoptera|mosquito|diabet|antioxid|cancer|biochar|ethanol|herbicid|maize|soybean|corn\b|eucalypt|phytoremed|cadmium|wastewater", re.I)
TOPICS = {"temperature and frost": r"temperature|frost|chilling|cold|warming|heat", "drought and rainfall": r"drought|water deficit|water stress|rainfall|dry season|irrigat",
          "waterlogging": r"waterlog|flood|hypoxi|poorly drained", "acid soil and aluminum": r"alumin|acid soil|low ph|liming|\blime\b", "soil fertility": r"phosph|nitrogen|fertilit|nutrient",
          "climate suitability and germplasm": r"suitab|adaptation|agroclimat|climate change|accession|germplasm|cultivar|genotype"}
SIZE, QUOTA = 100, 50
# Two people often share these surnames and an initial, so their papers are joined by author number, not by name.
COMMON = set("silva santos oliveira lima souza sousa pereira costa carvalho garcia hernandez rodriguez perez liu zhang chen wang li guo huang yang zhao xu wu sun zhou jones smith lopes barbosa ferreira almeida gomes ribeiro martins rodrigues araujo alves junior filho neto barreto dias nogueira fernandes lopez gonzalez martinez sanchez diaz ramirez torres silveira moreira mattos queiroz santiago machado cardoso fisher mayer kumar singh sharma khan ali".split())


def key(name, number):
    parts = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace("-", " ").replace(".", " ").split()
    if len(parts) < 2 or parts[-1] in COMMON and not number:
        return ""
    return number if parts[-1] in COMMON else parts[0][:1] + " " + parts[-1]


def main():
    points, topics, count, names, best = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter(), collections.defaultdict(collections.Counter), {}
    used = 0
    for w in json.loads(PAPERS.read_text()):
        title, text = w["title"] or "", (w["title"] or "") + " " + (w["abstract"] or "")
        hits = [t for t, rx in TOPICS.items() if re.search(rx, text, re.I)]
        if not PLANT.search(title) or OTHER.search(title) or not hits or not w["authors"]:
            continue
        used += 1
        value = (1 + math.log2(1 + (w["citationCount"] or 0))) / math.sqrt(len(w["authors"]))
        for k, name in {key(a["name"], a["authorId"]): a["name"] for a in w["authors"] if len(a["name"].split()) > 1}.items():
            if not k:
                continue
            points[k] += value; count[k] += 1; names[k][name] += 1
            for t in hits:
                topics[k][t] += value
            if value > best.get(k, (0,))[0]:
                best[k] = value, title, w["year"], (w["externalIds"] or {}).get("DOI", "")
    chosen = {}
    able = [k for k, _ in points.most_common() if count[k] >= 3]
    for t in TOPICS:
        for k in sorted(able, key=lambda k: -topics[k][t]):
            if sum(v == t for v in chosen.values()) >= QUOTA // len(TOPICS):
                break
            chosen.setdefault(k, t)
    for k in able:
        if len(chosen) == SIZE:
            break
        chosen.setdefault(k, "highest total")
    rows = sorted(chosen, key=lambda k: -points[k])
    with open(ROOT / "references/reading_panel.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["rank", "name", "papers", "points", "main_topic", "entered_by", "most_weighted_paper", "year", "doi"])
        for i, k in enumerate(rows, 1):
            _, title, year, doi = best[k]
            out.writerow([i, max(names[k], key=len), count[k], round(points[k], 1), topics[k].most_common(1)[0][0], chosen[k], title, year, doi])
    print("papers", used, "authors with 3 or more", len(able), "chosen", len(rows), collections.Counter(topics[k].most_common(1)[0][0] for k in rows))
    print("; ".join(f"{max(names[k], key=len)} {count[k]}" for k in rows))


if __name__ == "__main__":
    main()
