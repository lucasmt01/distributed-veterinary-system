#!/bin/sh
set -eu
php artisan migrate --force
php artisan notifications:work &
exec php artisan serve --host=0.0.0.0 --port=8000 --no-reload
