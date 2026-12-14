"""Regenerate only public Global reference additions relative to the pinned application data."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))
from game_race_data import GameRaceData


def compare_references(bundled, installed):
    """Compare public rows only. Keep definitions and player data out of the report."""
    report = {"bundled": bundled["installedGameRaceSource"]["sha256"],
              "installed": installed["installedGameRaceSource"]["sha256"], "tables": {}}
    for table in ("skills", "skillNames", "racePrograms", "raceInstances", "raceInstanceConditions",
                  "characters", "outfits", "career.evolutions", "career.skills", "career.programs",
                  "career.scenarios", "localCatalog.skillOwners", "localCatalog.aptitudes"):
        before, after = bundled, installed
        for key in table.split("."):
            before, after = before.get(key, {}), after.get(key, {})
        changed = sorted(k for k in before.keys() & after.keys() if before[k] != after[k])
        row = {"total": len(after)}
        for label, ids in (("added", sorted(after.keys() - before.keys())),
                           ("changed", changed), ("removed", sorted(before.keys() - after.keys()))):
            if ids:
                row[label] = ids
        report["tables"][table] = row
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Print reference differences without writing files.")
    args = parser.parse_args()
    discovery = GameRaceData()
    installed = discovery.read()
    if args.check:
        if not discovery.stamp or installed.get("installedGameRaceSource", {}).get("bundled"):
            raise SystemExit("No readable installed Global master. Offline data cannot verify itself.")
        report = compare_references(discovery.offline, installed)
        print(json.dumps(report, indent=2))
        sys.exit(1 if any(len(row) > 1 for row in report["tables"].values()) else 0)
    base = json.loads((ROOT / "public/data/metadata.json").read_bytes())
    career = json.loads((ROOT / "src/data/career-reference.json").read_bytes())
    if installed.get('installedGameRaceSource',{}).get('bundled') or len(installed.get("career", {}).get("evolutions", {})) < 236:
        raise SystemExit("A complete Global Grandmasters master is required.")
    def delta(data, old, keys):
        return {k: {i:r for i,r in data[k].items() if old.get(k, {}).get(i) != r} for k in keys}
    pack = delta(installed, base, ["racePrograms", "raceInstances", "raceInstanceConditions",
                                     "characters", "outfits", "skillNames"])
    pack["skills"] = delta(installed,base,["skills"])["skills"]
    from public_json import public_json
    from contextlib import closing
    import sqlite3
    with closing(sqlite3.connect(discovery.stamp[0].as_uri()+'?mode=ro&immutable=1', uri=True)) as db:
        pack['mobNames'] = dict(db.execute('SELECT m.mob_id,t.text FROM mob_data m JOIN text_data t ON t.[index]=m.mob_id AND t.category=59 ORDER BY m.mob_id'))
        offers = {}
        for card, sid, rank in db.execute('SELECT c.id,a.skill_id,a.need_rank FROM card_data c JOIN available_skill_set a ON c.available_skill_set_id=a.available_skill_set_id ORDER BY c.id,a.id'):
            offers.setdefault(card, []).append([sid,rank])
        descriptions = dict(db.execute('SELECT [index],text FROM text_data WHERE category=290 ORDER BY [index]'))
        passive = [i for i, in db.execute('SELECT id FROM skill_data WHERE skill_category=0 AND rarity IN (1,2) ORDER BY id')]
        # Sparse event NPC tables on Global. Use named, unmodified Career mob builds for practice.
        opponents = []
        for row in db.execute('SELECT n.mob_id,n.speed,n.stamina,n.pow,n.guts,n.wiz,n.proper_distance_short,n.proper_distance_mile,n.proper_distance_middle,n.proper_distance_long,n.proper_running_style_nige,n.proper_running_style_senko,n.proper_running_style_sashi,n.proper_running_style_oikomi,n.proper_ground_turf,n.proper_ground_dirt,s.* FROM single_mode_npc n JOIN skill_set s ON s.id=n.skill_set_id WHERE n.mob_id>0 AND n.speed>=400 ORDER BY n.speed DESC,n.id'):
            opponents.append(dict(mob=row[0],stats=row[1:6],grades=row[6:16],
                                  skills=[[i,l] for i,l in zip(row[17::2],row[18::2]) if i]))
        scores = list(db.execute('SELECT condition_type,condition_value_1,condition_value_2,score FROM team_stadium_raw_score WHERE condition_type IN (3,5,6,7,8,9) ORDER BY id'))
        order = dict(db.execute('SELECT id,disp_order FROM skill_data WHERE rarity IN (1,2) ORDER BY id'))
        trials = {}
        for name,course in db.execute("SELECT DISTINCT t.text,r.course_set FROM race r JOIN text_data t ON t.[index]=r.id AND t.category=32 WHERE r.[group]=9 ORDER BY r.course_set"):
            trials.setdefault(name.split(': ')[-1],[]).append(course)
        if set(trials)!={'Sprint','Mile','Medium','Long','Dirt'}:
            raise ValueError('Incomplete Team Trials course groups.')
        conditions = list(db.execute("SELECT season,weather,ground,rate FROM race_condition WHERE area=0 ORDER BY id"))
        advisor = dict(offers=offers,descriptions=descriptions,passive=passive,npcs=opponents,scores=scores,display=order,trials=trials,conditions=conditions)
        (ROOT/'src/data/advisor-reference.json').write_bytes((public_json(json.dumps(advisor,ensure_ascii=False,separators=(',',':')))+'\n').encode('utf-8'))
    pack["source"] = installed["installedGameRaceSource"]
    pack["career"] = delta(installed["career"], career, ["turns","programs","skills","supports",
                                                          "scenarios","evolutions","factors","g1Artwork","g1Races"])
    pack["localCatalog"] = {key:installed["localCatalog"][key] for key in ("skillOwners","aptitudes")}
    path = ROOT / "src/data/grandmasters.json"
    path.write_bytes((json.dumps(pack, ensure_ascii=False, separators=(",",":"))+"\n").encode("utf-8"))
