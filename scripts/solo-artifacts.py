"""Read staged literal-only exports for offline replay without running generated code."""
import ast
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import shutil
import tempfile
from unittest.mock import patch
from pathlib import Path
import importlib


DESKTOP = Path(__file__).resolve().parents[1]/'desktop'
HEADS = {
    'advisor_solo_model': {'ACTIVE','VALUE','DIRECT','TIME'},
    'advisor_solo_pressure': {'PRESSURE','TYPICAL_ERROR','SHARED'},
    'advisor_solo_chain_model': {'CHAIN','ERROR'},
    'advisor_solo_position_model': {'POSITION'},
    'advisor_solo_field_model': {'FIELD','ERROR'},
    'advisor_solo_endurance_model': {'ENDURANCE','ERROR'},
    'advisor_solo_strength_model': {'STRENGTH'},
}


@contextmanager
def offline(sample,root,bundle=None):
    """Run from copies of public references, outside the user's client."""
    with tempfile.TemporaryDirectory(prefix='solo-advisor-') as temp:
        for name in ('data','engine-skill-catalogs'):
            source = root/'reference'/name
            if source.is_dir():
                shutil.copytree(source,Path(temp)/name)
        with patch.object(sample.Service,'remove_login_startup',lambda *_:None):
            app = sample.Service(Path(temp),no_proxy=True)
            try:
                if bundle:
                    app.simulation.root = bundle.resolve()
                _,rt = app.sandbox.installed()
                yield rt,sample.references(rt),app.game_race_data.read()
            finally:
                app.shutdown(False)


def literals(path):
    """Parse exported constants only. Never import a module by filename."""
    values = {}
    for node in ast.parse(path.read_text(encoding='utf8')).body:
        if isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):
            continue
        if (not isinstance(node,ast.Assign) or len(node.targets)!=1 or
                not isinstance(node.targets[0],ast.Name) or node.targets[0].id in values):
            raise ValueError(f'Unexpected expression in {path.name}.')
        values[node.targets[0].id] = ast.literal_eval(node.value)
    return values


def tables(path,fields):
    values = literals(path)
    if set(values)!=fields or any(not isinstance(x,dict) for x in values.values()):
        raise ValueError(f'Incomplete {path.name} export.')
    return values


def load(path,module):
    values = tables(path,HEADS[module.__name__])
    for k,v in values.items():
        setattr(module,k,v)


def stage(folder,*,position=True):
    import advisor_solo_model, advisor_solo_pressure, advisor_solo_chain_model
    for module in (advisor_solo_model,advisor_solo_pressure,advisor_solo_chain_model):
        load(folder/(module.__name__+'.py'),module)
    if position:
        import advisor_solo_position_model
        load(folder/'advisor_solo_position_model.py',advisor_solo_position_model)


def version(weights,folder=DESKTOP):
    """Invalidate previous in-app comparisons when any fitted head changes."""
    fingerprint = sha256()
    for name in HEADS:
        fingerprint.update((folder/(name+'.py')).read_bytes().replace(b'\r\n',b'\n'))
    fingerprint.update(weights)
    return 'custom-16-'+fingerprint.hexdigest()[:16]


@contextmanager
def candidate(folder):
    """Temporarily use all staged exports in an offline search, including the field correction.

    The training stages above deliberately load fewer tables. A candidate
    replay needs the complete set and must restore the incumbent afterward.
    """
    import advisor_solo_rank as rank
    import advisor_solo_search as search
    if folder is None:
        yield rank.VERSION
        return
    path = folder/'advisor_solo_rank.py'
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    constants = literals(path)
    key = constants.pop('VERSION',None)
    body,marker,tail = raw.rpartition(b'\nVERSION = ')
    if (set(constants)!={'BLOCKS','RELIABLE','UPSIDE','SHAPE','TACTICS'} or
            not all(isinstance(v,dict) for v in constants.values()) or
            not marker or key!=version(body,folder) or tail!=f'{key!r}\n'.encode()):
        raise ValueError('Staged rank weights and model fingerprint do not match.')
    with ExitStack() as stack:
        for name,fields in HEADS.items():
            data = tables(folder/(name+'.py'),fields)
            stack.enter_context(patch.multiple(importlib.import_module(name),**data))
        stack.enter_context(patch.multiple(rank,**constants,VERSION=key))
        stack.enter_context(patch.object(search,'VERSION',key))
        yield key
