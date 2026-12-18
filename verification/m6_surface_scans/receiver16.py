"""Read only the owner's latched canonical packet and the reserved key ID.

Not a security protocol. The caller owns the transport and dispatches one
measurement at most. The reader is pure and grants no write capability.
"""
from hashlib import sha256
import json
import sys


def matches(x,n):
    return type(x)is str and len(x)==n and set(x)<=set('0123456789abcdef')


def decode(packet):
    if type(packet)is not bytes or len(packet)>1024:
        raise ValueError('length')
    body=json.loads(packet)
    if packet!=encode(body):
        raise ValueError('canonical form')
    return body


def encode(packet):
    return json.dumps(packet,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()+b'\n'


def accept(binding,wire):
    if type(binding)is not dict or set(binding)!={'request','position','key','plan','digest'}:
        raise ValueError('context')
    if not matches(binding['plan'],64)or not matches(binding['request'],32):
        raise ValueError('identity')
    if not matches(binding['digest'],64)or sha256(wire).hexdigest()!=binding['digest']:
        raise ValueError('signal changed')
    i,h=binding['position'],binding['key']
    if type(i)is not int or i not in (834,849,850)or not(h is None if i==850 else matches(h,64)):
        raise ValueError('unreserved')
    msg=decode(wire)
    if type(msg)is not dict or set(msg)!={'request','compatible'}or msg['request']!=binding['request']:
        raise ValueError('receipt')
    valid=msg['compatible']
    if valid is not None and (type(valid)is not bool or valid and h is None):
        raise ValueError('outside domain')
    return dict(status='unknown'if valid is None else 'verified_option'if valid else 'no_joint_candidate',
                choice=h if valid else None,permission=False,edits=0)


if __name__=='__main__':
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        raise ValueError('use -IB')
    head=sys.stdin.buffer.readline(1025)
    evidence=sys.stdin.buffer.read(1025)
    sys.stdout.buffer.write(encode(accept(decode(head),evidence)))
