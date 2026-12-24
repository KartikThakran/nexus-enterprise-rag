#!/bin/sh
set -eu
if [ ! -e .env ]; then

    (umask 077; set -C
     printf 'POSTGRES_PASSWORD=%s\nADMIN_KEY=%s\nREADER_KEY=%s\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" > .env)
fi
sh fetch-model.sh
