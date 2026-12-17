"""Data-only skill imports for audited engines. Unknown mechanics fail closed.

The vocabulary comes from the pinned master table, not from website claims of
support. New combinations/numeric thresholds are allowed; unknown operators,
targeting, scaling and effects are retained as explicit rejection reasons.
"""
from copy import deepcopy
import math
import re

from catalog_transform import overlay, skill_record

CONTRACT = 'v74-skill-import-1'
SOURCE_COMMIT = '231f346a46b569dd4d0f91a0046326275667d1c7'
# b8cd884 changes only decision-trace/JSON serialization. Skill evaluation,
# condition vocabulary, effects and the import protocol are unchanged.
AUDITED_SOURCE_COMMITS = frozenset((SOURCE_COMMIT, 'b8cd8842259cc90f90be6d8640e057b98f17ec42'))
# v77 keeps the same imported vocabulary, target/value encodings and level
# scaling. Its runtime fixes are exercised by the upstream and importer panels.
# A pending local build is identified by its exact source, never by claiming
# the unmodified upstream commit already contains our instrumentation.
GRANDMASTERS_SOURCE = '32599b949a582ab58b87caeff2dad91d6074dc8ae8573ce59750eb3b82abd807'
GRANDMASTERS_HP_SOURCES = (GRANDMASTERS_SOURCE, 'd5d4018b20dafeaff01dd8862a939eb80587b211229a2bb9bc921caf317bf939')
# Keep the prior hash in the capability set when advancing the current worker.
GRANDMASTERS_RUSH_SOURCES = (*GRANDMASTERS_HP_SOURCES, '37d984ad745c8ea6715db6366254b5557f5f84f1b62118ff6fd3f94ff3094081')
GRANDMASTERS_TIER_SOURCES = (*GRANDMASTERS_RUSH_SOURCES, '071d3f4f018c6577ae972d411f6d403ad9e038d88f928487a41feca1356248c6')
GRANDMASTERS_SOLO_SOURCES = (*GRANDMASTERS_TIER_SOURCES, '214d0d3b1441a7bfd7f091f0a61cdaf56a311ebdf386b409a89610da1ed74330')
GRANDMASTERS_MARGIN_SOURCES = (*GRANDMASTERS_SOLO_SOURCES, '97c93f125eaf20da53b180af4eb2bb2ff88c471b2c124bd6be87cd8b69d751b1', '77f3cee5e3d1deeb6ec20bcd1084dc935bae9ca09175334fd4cd36daf2b173d5')
GRANDMASTERS_DRAW_SOURCE = '88eb9e6d293ebfdcc664089718a1ccc31ff582104c346cf24c8414d801b7a893'
GRANDMASTERS_OBSERVATIONS_SOURCE = '032d5ed401309e0f0126dba5f93bb38d7beb8bb30307dca575db11ea6db6d646'
GRANDMASTERS_OBSERVER_SOURCE = '52413a6b64539656c395b6b54bfc6e68b1a589c31e1e2d88cd3fcd0995d751ab'
GRANDMASTERS_PREVIOUS_SOURCE = 'bd37420aeaae12177b02260aef120f1fca066d865e900d6dd99b795ef88cc88f'
GRANDMASTERS_ACCELERATED_SOURCES = (
    *GRANDMASTERS_MARGIN_SOURCES, GRANDMASTERS_DRAW_SOURCE, GRANDMASTERS_OBSERVATIONS_SOURCE, GRANDMASTERS_OBSERVER_SOURCE, GRANDMASTERS_PREVIOUS_SOURCE,
    'ec853bc440036c878dbb38410334a604fdbb343efc43f3d336e3a1864644575a',
    '455ee547f48ced1888ff27b458d7beeb22227fc24c120a5d28a6fa430df4f598',
)
GRANDMASTERS_ROSTER_SOURCE = 'ec0ed85f2ba59d44559225bfc7144d733605f3300f7e385d3a3e6ba7bdae9bf4'
GRANDMASTERS_SOURCES = (*GRANDMASTERS_ACCELERATED_SOURCES, GRANDMASTERS_ROSTER_SOURCE,
                        'e0f0a3c4cf440b59c9e6bfd0cedf55ff14df00b02a165f2717dc2409eea0dea4')
AUDITED_SOURCE_SNAPSHOTS = {
    **dict.fromkeys(GRANDMASTERS_SOURCES, '95f1416fb8c130dd2ef4b53c3b8277c6ba4c8055'),
    '52f17d5c8cc36ca6345ea1e5e30a43469654d8cb431fd92c2c2fdc445acf44e9':
        '95f1416fb8c130dd2ef4b53c3b8277c6ba4c8055',
    '47be262fba7fc41e29ec7fd42ea533684001f292bf0f61371de3676dd53939f5':
        '95f1416fb8c130dd2ef4b53c3b8277c6ba4c8055',
}


def audited_build(build):
    return (build.get('sourceCommit') in AUDITED_SOURCE_COMMITS
            or AUDITED_SOURCE_SNAPSHOTS.get(build.get('instrumentation', {}).get('sourceSha256'))
            == build.get('upstreamCommit') and build.get('upstreamCommit') is not None)


ATOM = re.compile(r'([a-z][a-z0-9_]*)(==|!=|>=|<=|>|<)(-?\d+)')
BLOCKED = {'is_exist_skill_id'}  # Deliberate upstream no-op, not implemented.
# Metadata-only fields currently supplied by GameTora. A future mechanic at
# the top level must not disappear during normalization.
ROW_FIELDS = set('activation char condition_groups cost desc_en desc_ko desc_tw endesc endesc_needs_retranslation enname evo evo_cond gene_version iconid id inherited jpdesc jpname loc name_en name_ko name_tw parent_skills pre_evo rarity sce_e sup_e sup_hint tid type unreleased versions char_e dataRegion unreleasedGlobal'.split())
CURVES = {
    'stat': [1, 1.01, 1.02, 1.03, 1.04, 1.05, 1.06, 1.07, 1.08, 1.1],
    'target': [1, 1.01, 1.04, 1.07, 1.1, 1.13, 1.16, 1.19, 1.22, 1.25],
    'accel': [1, 1.02, 1.04, 1.06, 1.08, 1.1, 1.125, 1.15, 1.175, 1.2],
    'other': [1, 1.02, 1.04, 1.06, 1.08, 1.1, 1.12, 1.14, 1.16, 1.18],
}


def catalog_rows(originals):
    """Resolve Global patches before inherited definitions, otherwise retain JP."""
    result = {}
    for original in originals:
        region = 'Global' if original.get('loc', {}).get('en') is not None else 'JP'
        row = overlay(original, original.get('loc', {}).get('en', {}))
        for value in (row, row.get('gene_version')):
            if not value:
                continue
            sid = str(value['id'])
            if not re.fullmatch(r'[1-9]\d{0,9}', sid):
                raise ValueError('Duplicate or invalid engine catalog skill ID')
            candidate = {k: deepcopy(value[k]) for k in ('id', 'rarity', 'activation', 'iconid',
                'condition_groups', 'name_en', 'desc_en', 'enname', 'endesc', 'jpname', 'jpdesc') if k in value}
            candidate.update(dataRegion=region, unreleasedGlobal=region == 'JP' or 'en' in original.get('unreleased', []))
            unknown = set(value) - ROW_FIELDS
            if unknown: candidate['unsupportedFields'] = sorted(unknown)
            if sid in result and result[sid] != candidate:
                raise ValueError('Conflicting engine catalog skill ID: ' + sid)
            result[sid] = candidate
    return result


def _carnival_bonus(row):
    # This Global entry has exactly the same event-only definition as v77's
    # 1000012. Never drop a race effect from a changed or mixed definition.
    if (row.get('id') != 1000013 or row.get('dataRegion') != 'Global'
            or row.get('rarity') != 1 or row.get('activation') != 0
            or row.get('unsupportedFields')):
        return False
    effects = [dict(type=kind, value=10000, value_scale=1, target=1, target_details=0,
                    additional_activation=0) for kind in (502, 503)]
    return row.get('condition_groups') == [dict(condition='', precondition='', base_time=-1,
        time_scale=1, cd=0, effects=effects)]


class Compiler:
    @classmethod
    def for_source(cls, installed, mechanics):
        # Historical snapshots must validate with their original targeting rules.
        result = cls(installed, mechanics in GRANDMASTERS_SOURCES)
        if mechanics in GRANDMASTERS_SOLO_SOURCES:
            # Negative CurrentSpeed to ranks 1–4 or nearest runners ahead/behind.
            result.debuff_only = {(21, target, limit, 0, 1) for target, limit in
                                  ((7, 5), (9, 3), (10, 3), (9, 1))} - result.effects
            result.effects.update(result.debuff_only)
        if mechanics in GRANDMASTERS_RUSH_SOURCES:
            inactive = installed.get('1000012', {})
            if inactive.get('raceInactive') is True and inactive.get('alternatives') == []:
                result.carnival = inactive
        return result

    def __init__(self, installed, grandmasters=False):
        self.grandmasters = grandmasters
        self.debuff_only, self.carnival = set(), None
        self.ops, self.effects, self.durations = set(), set(), set()
        for skill in installed.values():
            for alt in skill['alternatives']:
                for expression in (alt['condition'], alt.get('precondition', '')):
                    for name, op, _ in ATOM.findall(expression):
                        if name not in BLOCKED: self.ops.add((name, op))
                self.durations.add(alt.get('durationUsage', 1))
                for e in alt['effects']:
                    self.effects.add((e['type'], e['target'], e.get('targetValue', 0),
                        e.get('additionalActivate', 0), e.get('valueUsage', 1)))
        # Implemented comparison variants absent from the frozen master rows.
        self.ops.add(('distance_type', '!='))
        if grandmasters:
            self.ops.add(('is_activate_other_skill_detail', '=='))
            self.effects.update((kind, 1, 0, 0, usage) for kind, usage in
                                ((32, 1), (31, 2), (27, 2), (27, 19)))

    def expression(self, value, optional=False):
        if value == '' and optional: return value
        if not isinstance(value, str) or not 1 <= len(value) <= 4096:
            raise ValueError('Invalid condition expression')
        for part in re.split(r'[&@]', value):
            atom = ATOM.fullmatch(part)
            if not atom or atom.group(1, 2) not in self.ops:
                raise ValueError('Unsupported condition: ' + part[:100])
            name, _, number = atom.groups()
            number = int(number)
            if abs(number) > 100000000:
                raise ValueError('Condition threshold out of range')
            if (name.startswith('phase') and number not in range(4)) or (name == 'always' and number != 1):
                raise ValueError('Unsupported condition value: ' + part)
        return value

    def compile(self, row):
        if self.carnival and _carnival_bonus(row):
            return deepcopy(self.carnival)
        if row.get('unsupportedFields'):
            raise ValueError('Unknown skill fields: ' + ', '.join(row['unsupportedFields']))
        rarity, activation = row.get('rarity'), row.get('activation')
        if type(rarity) is not int or rarity not in (1, 2, 3, 4, 5, 6) or type(activation) is not int or activation not in (0, 1):
            raise ValueError('Unsupported rarity or activation check')
        groups = row.get('condition_groups')
        if not isinstance(groups, list) or not 1 <= len(groups) <= 16:
            raise ValueError('Missing activation branches')
        alternatives = []
        for group in groups:
            if set(group) - {'condition', 'precondition', 'base_time', 'time_scale', 'cd', 'effects'}:
                raise ValueError('Unknown branch fields')
            duration, cooldown, usage = group.get('base_time'), group.get('cd', 5000000), group.get('time_scale', 1)
            if type(duration) is not int or not -1 <= duration <= 10000000 or type(cooldown) is not int or not 0 <= cooldown <= 10000000 or type(usage) is not int or usage not in self.durations:
                raise ValueError('Unsupported duration or cooldown')
            if (self.grandmasters and row.get('id') == 100101111 and len(alternatives) == 1
                    and group == dict(condition='0', precondition='', base_time=0,
                                      time_scale=1, cd=0, effects=[])):
                continue  # Empty second detail in Global Gluttonous Ruler.
            effects = []
            if not isinstance(group.get('effects'), list) or not 1 <= len(group['effects']) <= 8:
                raise ValueError('Missing skill effects')
            if self.grandmasters and 'is_activate_other_skill_detail' in group.get('condition', ''):
                if group['condition'] != 'phase==3&is_activate_other_skill_detail==1' or not alternatives:
                    raise ValueError('Unsupported follow-up')
            for raw in group['effects']:
                if set(raw) - {'type', 'value', 'target', 'target_details', 'additional_activation', 'value_scale'}:
                    raise ValueError('Unknown effect fields')
                signature = (raw.get('type'), raw.get('target', 1), raw.get('target_details', 0), raw.get('additional_activation', 0), raw.get('value_scale', 1))
                if any(type(v) is not int for v in signature) or signature not in self.effects:
                    raise ValueError('Unsupported effect/target/scaling: ' + str(signature))
                value = raw.get('value')
                if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 100000000:
                    raise ValueError('Invalid effect value')
                if signature in self.debuff_only and value >= 0:
                    raise ValueError('Unsupported effect/target/scaling: expected a speed debuff')
                kind = signature[0]
                curve = [1]*10 if kind == 37 else CURVES['stat' if kind in range(1, 6) else 'target' if kind == 27 else 'accel' if kind == 31 else 'other']
                effects.append(dict(type=kind, target=signature[1], targetValue=signature[2], additionalActivate=signature[3], valueUsage=signature[4], modifier=value, levelModifiers=curve))
            alternatives.append(dict(condition=self.expression(group.get('condition')), precondition=self.expression(group.get('precondition', ''), True),
                baseDuration=duration, durationUsage=usage, cooldown=cooldown, effects=effects))
        # v74's green-category bit affects skill interactions. Icons alone are
        # insufficient: negatives and event-only buffs reuse green icons, while
        # Runaway/Racing Spirit use other icons. This matches every pinned row:
        # permanent positive stat/Runaway effects in the learned-skill ID range.
        green = 200000 <= row['id'] < 300000 and all(a['baseDuration'] == -1 for a in alternatives) and any(
            (1 <= e['type'] <= 5 and e['modifier'] > 0) or e['type'] == 6 for a in alternatives for e in a['effects'])
        return dict(rarity=rarity, wisdomCheck=activation, priority=0, tags=[601] if green else [],
                    isGeneralSkill=rarity not in (3, 4, 5), alternatives=alternatives)

    def additions(self, rows, installed):
        accepted, rejected, presentation = {}, {}, {}
        for sid, row in rows.items():
            if sid in installed: continue
            try:
                if type(row.get('id')) is not int or str(row['id']) != sid:
                    raise ValueError('Skill ID does not match its catalog key')
                value = self.compile(row)
                for branch in value['alternatives']:
                    for effect in branch['effects']:
                        if effect['valueUsage']==2 and sid not in {'210261','210262','210271','210272','210281','210282'}:
                            raise ValueError('Unreviewed inventory scaling')
                        if effect['valueUsage']==19 and sid not in {'100571','900571'}:
                            raise ValueError('Unreviewed leader gap scaling')
                accepted[sid] = value
                presentation[sid] = {**skill_record(row, row['dataRegion']), 'unreleasedGlobal': row['unreleasedGlobal']}
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                accepted.pop(sid, None)
                rejected[sid] = str(error)
        return accepted, presentation, rejected
