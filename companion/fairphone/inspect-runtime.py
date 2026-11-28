#!/usr/bin/env python3
"""Inspect or control a running Pip service via its user-owned local socket."""
import argparse
import json
import os
from pathlib import Path
import socket

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--state',type=Path,required=True);parser.add_argument('--peer',choices=['face','mind','voice'],required=True)
parser.add_argument('message');args=parser.parse_args()
runtime=Path(json.loads((args.state/'runtime.json').read_text())['runtime'])
client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('inspect-'+str(os.getpid())+'.sock')
client.bind(str(local));client.settimeout(2)
try:
    client.sendto(args.message.encode(),str(runtime/(args.peer+'.sock')));print(client.recv(65536).decode())
finally:client.close();local.unlink(missing_ok=True)
