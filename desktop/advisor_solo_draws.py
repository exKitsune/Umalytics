"""Common initial random numbers for legal Custom race comparisons."""


def matched(runners):
    """Give each skill a stable slot even when a purchase disappears.

    Removing a skill otherwise shifts the subsequent windows, Wit checks,
    start delay and section rolls. Use a common schedule for just this group
    of builds. Do not put placeholders in the equipped skills. In particular,
    a removed green, start modifier or recovery must have no effect. Changing
    a build can still change the course of the race and later random draws.
    """
    if len(runners)<2:
        return runners
    rolls = sorted({item['id'] for r in runners for item in r['uma']['skills']})
    if not rolls:
        return runners
    return [dict(r,_soloRolls=rolls) for r in runners]
