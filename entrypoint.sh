#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --clear --noinput

exec "$@"
