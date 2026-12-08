FROM php:8.4-cli

# Dependências do sistema
RUN apt-get update && apt-get install -y \
    git \
    unzip \
    libzip-dev \
    libpng-dev \
    libonig-dev \
    && docker-php-ext-install \
    pdo \
    pdo_mysql \
    zip \
    sockets \
    bcmath

# Composer
COPY --from=composer:2 /usr/bin/composer /usr/bin/composer

WORKDIR /var/www

COPY . .

RUN touch .env && composer install --no-interaction --prefer-dist

# API; o worker do outbox roda em outro container: php artisan outbox:work
CMD ["sh", "-c", "set -eu; php artisan migrate --force; exec php artisan serve --host=0.0.0.0 --port=8000 --no-reload"]

EXPOSE 8000
