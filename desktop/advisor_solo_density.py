"""Condition opportunities on encounters and the number of eligible rivals."""
from advisor_solo_context import clamp


def encounter(rate,kind,size,allies):
    """Reference adjustment for the chance of at least one encounter.

    Adjacent runners aren't independent. Fitting one exponent below and
    another above nine allows contact opportunities to saturate.
    """
    if kind in ('move','blocked','proximity'):
        ratio = (size-1)/8
        power = .64 if size<9 else .40
    elif kind=='opponent_state':
        ratio,power = (size-1-allies)/6,.85
    elif kind=='gap' and size<6:
        ratio,power = (size-1)/8,.25
    else:
        return rate
    return 1-(1-rate)**(ratio**power)


def evidence(features,kind,rate,size,allies):
    row = dict(features)
    row.update(size=size,rivals=size-1-allies,forecast=rate,ally_count=allies,
               encounter=encounter(rate,kind,size,allies),crowding=(size-1)*features['same'],
               span=max(0,features['upper']-features['lower']+1)/size)
    for label in ('proximity','blocked','move','opponent_state','gap','position','continuous','lead'):
        row['kind_'+label] = int(kind==label)
    return row


def adjust(features,kind,rate,size,allies):
    """Preserve the reference profile for the nine-runner fit."""
    if size==9:
        return encounter(rate,kind,size,allies) if kind=='opponent_state' else rate
    from advisor_personalize import predict
    from advisor_solo_field_model import FIELD
    row = evidence(features,kind,rate,size,allies)
    return clamp(row['encounter']+predict(FIELD,row))
