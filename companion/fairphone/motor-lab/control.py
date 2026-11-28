#!/usr/bin/env python3
"""Device-local inspection/test commands for the motor lab (no model transport)."""
import argparse
import json
import os
from pathlib import Path
import socket

parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('message');args=parser.parse_args()
runtime=Path('/run/user')/str(os.getuid());client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
local=runtime/('motor-lab-inspect-'+str(os.getpid())+'.sock');client.bind(str(local));client.settimeout(3)
try:
    client.sendto(args.message.encode(),str(runtime/'pip-motor-lab.sock'));print(client.recv(65536).decode())
finally:client.close();local.unlink(missing_ok=True)
