#!/usr/bin/env python3
"""Install the pinned Windows build interpreter instead of the runner's Python."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

from fetch_native_sources import download_bytes


URL = (
    'https://github.com/astral-sh/python-build-standalone/releases/download/20261026/'
    'cpython-3.11.18%2B20261026-x86_64-pc-windows-msvc-install_only_stripped.tar.gz'
)
SHA256 = '67215a7bf1643e33d01b17ee3f1e91a8b0b39163746855ee02594bf0608f68b4'


def _validated_members(source, destination):
    """Reject archive members that could write outside destination.

    Archives are SHA-256 pinned before extraction; this is defense in depth
    so a compromised or substituted archive cannot traverse paths or plant
    links/devices outside the build tree. Old runner Pythons lack
    tarfile's data filter, so validate members explicitly.
    """
    destination = destination.resolve()
    members = source.getmembers()
    for member in members:
        target = (destination / member.name).resolve()
        if target != destination and destination not in target.parents:
            raise ValueError(f'Archive member escapes destination: {member.name}')
        if member.issym() or member.islnk():
            link_target = (target.parent / member.linkname).resolve()
            if link_target != destination and destination not in link_target.parents:
                raise ValueError(f'Archive link escapes destination: {member.name}')
        elif not (member.isfile() or member.isdir()):
            raise ValueError(f'Unsupported archive member type: {member.name}')
    return members


def prepare(destination):
    if destination.exists():
        raise FileExistsError(destination)
    data = download_bytes(URL)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError('Windows Python archive SHA-256 mismatch')
    destination.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryFile() as archive:
        archive.write(data)
        archive.seek(0)
        # Only this digest-pinned upstream archive is accepted. Python on old
        # runners does not have tarfile's data extraction filter.
        with tarfile.open(fileobj=archive, mode='r:gz') as source:
            source.extractall(destination, members=_validated_members(source, destination))  # members validated by _validated_members; archive SHA-256 pinned # nosec B202
    python = destination / 'python' / 'python.exe'
    subprocess.run([str(python), '-c',
                    'import sys; assert sys.version_info[:3] == (3, 11, 18)'], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    prepare(parser.parse_args().destination.resolve())
