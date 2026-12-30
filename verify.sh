set -eu
export LOCAL=1
ruff check --select E4,E7,E9,F,I core config
mypy --check-untyped-defs --ignore-missing-imports core --exclude migrations
python -m compileall -q core config
python manage.py makemigrations --check --dry-run
python manage.py collectstatic --noinput
python manage.py test
