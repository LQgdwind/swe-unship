#!/bin/bash
set -euo pipefail
stage="$1"
case "$stage" in stage-[0-9][0-9][0-9]) ;; *) exit 2 ;; esac
cd /testbed
git -c safe.directory=/testbed add -A
git -c safe.directory=/testbed -c user.name='Harbor Agent' -c user.email=harbor@localhost commit --allow-empty -qm "Harbor $stage submission"
mkdir -p "/tmp/sweflip-$stage"
git -c safe.directory=/testbed archive --format=tar HEAD > "/tmp/sweflip-$stage/workspace.tar"
cd "/tmp/sweflip-$stage"
sha256sum workspace.tar > workspace.tar.sha256
