"""Compact literal export and exact deployment check for larger LightGBM fits."""
from array import array
from base64 import b64encode
import math
import sys
import zlib

from advisor_forest import LEAF
from advisor_personalize import predict


def train(x,y,kind,weights=None):
    """Wide forests only for heads with lower errors on held-out events."""
    import lightgbm as lgb
    traffic = kind=='PRESSURE'
    config = dict(objective='regression',learning_rate=.046,num_leaves=128 if traffic else 48,
                  max_depth=14 if traffic else 10,min_data_in_leaf=25 if traffic else 42,lambda_l2=2.5,
                  feature_fraction=.84,bagging_fraction=.87,seed=26281,bagging_freq=2,deterministic=True,
                  num_threads=4,max_bin=129,verbosity=-1,force_col_wise=True)
    rounds = 900 if traffic else 360 if kind=='DIRECT' else 540
    return lgb.train(config,lgb.Dataset(x,label=y,weight=weights),num_boost_round=rounds)


def pack(features,trees):
    edges,values = array('H'),array('d')
    def emit(node):
        if isinstance(node,list):
            i = len(values)
            edges.extend((node[0],0))
            values.append(node[1])
            emit(node[2])
            edges[2*i+1] = len(values)-i
            emit(node[3])
        else:
            edges.extend((LEAF,0))
            values.append(node)
    for t in trees:
        emit(t)
    if sys.byteorder!='little':
        edges.byteswap()
        values.byteswap()
    payload = b64encode(zlib.compress(edges.tobytes()+values.tobytes(),7))
    return dict(features=features,count=len(trees),packed=payload)


def verify(booster,features,trees,names,x):
    import numpy as np
    model = pack(features,trees)
    rows = x[:,[names.index(k) for k in features]]
    actual = np.fromiter((predict(model,dict(zip(features,row.tolist()))) for row in rows),
                         dtype=float,count=len(x))
    # Full-precision thresholds include small nonzero boundaries around zero.
    # Only the eight-decimal leaf rounding can contribute to the tolerance.
    expected = booster.predict(x,num_threads=4)
    error = float(np.max(np.abs(actual-expected)))
    if not math.isfinite(error) or error>len(trees)*5.01e-9:
        raise ValueError(f'Forest deployment changed the fit by {error}.')
    print('Deployment check',len(rows),'max difference',error,'bytes',len(model['packed']),flush=True)
    return model


def export(label,model):
    chunks = model['packed']
    lines = [f'\n{label} = {{\n']
    for key,value in model.items():
        if key!='packed':
            lines.append(f'    "{key}": {value!r},\n')
    lines.append('    "packed": (\n')
    lines.extend(f'        {chunks[j:j+112]!r}\n' for j in range(0,len(chunks),112))
    lines.append('    ),\n}\n')
    return ''.join(lines)
