"""Read the numeric forests exported by the offline fitter.

No native ML dependencies. A tree uses preorder layout with the left child
at the next index and a relative jump to its right sibling. The separate
feature and jump arrays avoid allocating a Python list per split.
"""
from array import array
from base64 import b64decode
from functools import lru_cache
from math import isfinite
import sys
import zlib


LEAF = 65535


@lru_cache(maxsize=8)
def unpack(payload, columns, trees):
    raw = zlib.decompress(b64decode(payload,validate=True))
    count,rem = divmod(len(raw),12)
    if not count or rem:
        raise ValueError('Invalid forest size.')
    edges,values = array('H'),array('d')
    edges.frombytes(raw[:4*count])
    values.frombytes(raw[4*count:])
    if sys.byteorder!='little':
        edges.byteswap()
        values.byteswap()
    feature,jump = edges[::2],edges[1::2]
    roots = []
    pending = []
    for index,k in enumerate(feature):
        if pending:
            if pending.pop()!=index:
                raise ValueError('Invalid branch in forest.')
        else:
            roots.append(index)
        if not isfinite(values[index]):
            raise ValueError('Expected finite tree values.')
        if k!=LEAF:
            if k>=columns or jump[index]<2:
                raise ValueError('Invalid feature or jump.')
            pending.extend((index+jump[index],index+1))
        elif jump[index]:
            raise ValueError('Invalid leaf.')
    if pending or len(roots)!=trees:
        raise ValueError('Incomplete forest.')
    return feature,jump,values,roots


def predict_packed(model,values):
    feature,jump,number,roots = unpack(model['packed'],len(values),model['count'])
    total = 0.
    for node in roots:
        while (key:=feature[node])!=65535:
            node += 1 if values[key]<=number[node] else jump[node]
        total += number[node]
    return total
