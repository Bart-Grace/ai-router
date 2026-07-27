FROM composer:2 AS vendor
WORKDIR /app
COPY composer.json composer.lock ./
COPY database/ database/
RUN composer install --no-dev --no-scripts --prefer-dist --no-interaction --no-progress

FROM node:24-alpine AS frontend
WORKDIR /app
COPY package.json package-lock.json .npmrc vite.config.ts tsconfig.json ./
RUN npm ci
COPY resources/ resources/
RUN npm run build

FROM dunglas/frankenphp:php8.5-bookworm AS runtime
RUN install-php-extensions mbstring bcmath pcntl intl zip curl dom xml opcache pdo_mysql redis
RUN mv "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"
RUN useradd -u 1000 -m appuser && chown -R appuser:appuser /data/caddy /config/caddy
ENV SERVER_NAME=:8080
WORKDIR /app
COPY --chown=appuser:appuser . .
COPY --chown=appuser:appuser --from=vendor /app/vendor ./vendor
COPY --chown=appuser:appuser --from=frontend /app/public/build ./public/build
USER appuser
EXPOSE 8080
CMD ["sh", "-c", "php artisan config:cache && php artisan route:cache && php artisan view:cache && frankenphp run --config /etc/caddy/Caddyfile"]
