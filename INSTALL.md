# Р7Лёрн — руководство по установке (Installation Guide)

[Русский](#русский) | [English](#english)

---

## Русский

### 1. О руководстве

Данное руководство описывает развёртывание Р7Лёрн на сервере Linux с использованием Docker Compose, Nginx и Let's Encrypt.

В проекте предусмотрены два способа установки:

- **Автоматический** — с использованием `scripts/make.sh`.
- **Ручной** — пошаговая настройка компонентов системы.

> **Важно:** автоматический сценарий рассчитан на размещение проекта в `/opt/R7L-full`.

### 2. Подготовка сервера

Для развёртывания используются:

- Linux;
- Git;
- Docker;
- Docker Compose;
- Nginx;
- Certbot (для выпуска SSL-сертификатов).

Для настройки внешнего доступа также потребуются настроенные DNS-записи используемых доменов.

### 3. Получение проекта

```bash
cd /opt/

git clone https://github.com/VLADos-IT/R7L-full.git

cd R7L-full
```

### 4. Генерация конфигурации окружения

Подготовьте `.env`:

```bash
cd /opt/R7L-full/

cp .env.example ./scripts

cd ./scripts

bash gen_env.sh

mv .env ../

cd ..
```

Скрипт генерирует необходимые секреты для базы данных и JWT-авторизации.

Перед запуском проверьте содержимое `.env` и конфигурацию проекта.

### 5. Автоматическая установка (рекомендуется)

Откройте скрипт установки:

```bash
nano /opt/R7L-full/scripts/make.sh
```

Укажите адрес электронной почты, используемый Let's Encrypt.

Запустите установку:

```bash
cd /opt/R7L-full/scripts/

bash make.sh
```

Скрипт предназначен для сборки и запуска сервисов, настройки Nginx, SSL, мониторинга и автоматического резервного копирования.

> **Внимание:** перед запуском проверьте настройки доменов, электронной почты и расположения проекта в `make.sh`.

### 6. Ручная установка

Если автоматический сценарий не используется, выполните следующие действия.

#### 6.1. Создание Docker-сетей

```bash
docker network create r7l-network

docker network create monitoring-net
```

Если сеть уже существует, повторно создавать её не требуется.

#### 6.2. Сборка и запуск сервисов

```bash
cd /opt/R7L-full/

docker compose build

docker compose up -d
```

Проверить состояние контейнеров:

```bash
docker compose ps
```

#### 6.3. Настройка внешнего Nginx

Скопируйте конфигурации виртуальных хостов:

```bash
cp /opt/R7L-full/EXTERNAL_nginx_configurations/r7learn.xorg.su.conf \
   /etc/nginx/sites-available/

cp /opt/R7L-full/EXTERNAL_nginx_configurations/admin.r7learn.xorg.su.conf \
   /etc/nginx/sites-available/

cp /opt/R7L-full/EXTERNAL_nginx_configurations/monitor.r7learn.xorg.su.conf \
   /etc/nginx/sites-available/
```

Создайте символические ссылки:

```bash
ln -s /etc/nginx/sites-available/r7learn.xorg.su.conf \
      /etc/nginx/sites-enabled/

ln -s /etc/nginx/sites-available/admin.r7learn.xorg.su.conf \
      /etc/nginx/sites-enabled/

ln -s /etc/nginx/sites-available/monitor.r7learn.xorg.su.conf \
      /etc/nginx/sites-enabled/
```

Скопируйте файл авторизации Nginx:

```bash
cp /opt/R7L-full/nginx/.htpasswd /etc/nginx/
```

Проверьте конфигурацию и запустите Nginx:

```bash
nginx -t

systemctl start nginx
```

#### 6.4. Выпуск SSL-сертификатов

Для каждого домена выпустите сертификат Let's Encrypt:

```bash
certbot --nginx -d r7learn.xorg.su

certbot --nginx -d admin.r7learn.xorg.su

certbot --nginx -d monitor.r7learn.xorg.su
```

Перезапустите Nginx:

```bash
systemctl restart nginx
```

#### 6.5. Права доступа

Для каталогов пользовательских ресурсов и Data Protection Keys:

```bash
chown -R 101:101 /opt/R7L-full/resources

chown -R 101:101 /opt/R7L-full/backend/DataProtection-Keys
```

Для каталога данных Grafana используйте UID/GID `472:472`:

```bash
chown -R 472:472 /opt/R7L-monitor/grafana/data
```

Команды выполняются после создания соответствующих каталогов.

#### 6.6. Запуск мониторинга

Подготовьте отдельную директорию:

```bash
mkdir -p /opt/R7L-monitor

cp -r /opt/R7L-full/monitoring/. /opt/R7L-monitor/
```

Запустите мониторинг:

```bash
cd /opt/R7L-monitor/

docker compose -f docker-compose.monitoring.yml up -d
```

Проверьте состояние контейнеров:

```bash
docker compose -f docker-compose.monitoring.yml ps
```

### 7. Проверка работоспособности

После завершения настройки проверьте доступность сервисов:

| Сервис | Адрес |
| :--- | :--- |
| Пользовательская платформа | https://r7learn.xorg.su |
| Панель администратора | https://admin.r7learn.xorg.su |
| Мониторинг | https://monitor.r7learn.xorg.su |

Дополнительно проверьте состояние Docker-контейнеров:

```bash
cd /opt/R7L-full/

docker compose ps
```

### 8. Резервное копирование

Создание резервной копии:

```bash
cd /opt/R7L-full/

bash scripts/backup.sh
```

Резервные копии сохраняются в:

```text
/opt/r7l_backups/
```

Скрипт сохраняет дамп PostgreSQL и архив пользовательских ресурсов. Хранятся семь последних копий каждого типа.

### 9. Восстановление

#### 9.1. Восстановление базы данных

```bash
cd /opt/R7L-full/

source .env

docker exec -i r7l-postgres \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < /opt/r7l_backups/db_backup_YYYY-MM-DD_HH-MM-SS.sql
```

#### 9.2. Восстановление ресурсов

```bash
tar xzf /opt/r7l_backups/resources_YYYY-MM-DD_HH-MM-SS.tar.gz \
  -C /opt/R7L-full/resources
```

### 10. Интеграционные тесты

Запуск интеграционных тестов:

```bash
cd /opt/R7L-full/

docker compose run --rm r7l-integration-test
```

Тесты проверяют доступность frontend, административной панели и backend API.

### 11. Обновление платформы

Получите актуальные изменения:

```bash
cd /opt/R7L-full/

git pull

docker compose build

docker compose up -d
```

### 12. Удаление

Для штатной очистки используйте:

```bash
cd /opt/R7L-full/

bash scripts/cleanup.sh
```

> **Внимание:** команды с параметром `-v` могут удалить Docker volumes, включая данные PostgreSQL. Перед удалением обязательно создайте резервную копию.

Полное удаление контейнеров и ресурсов Docker:

```bash
docker compose down

docker system prune -a --volumes --force

docker builder prune --all --force

docker compose down -v --remove-orphans
```

Удаление конфигураций внешнего Nginx:

```bash
rm -f /etc/nginx/sites-enabled/r7learn.xorg.su.conf

rm -f /etc/nginx/sites-enabled/admin.r7learn.xorg.su.conf

rm -f /etc/nginx/sites-enabled/monitor.r7learn.xorg.su.conf

systemctl reload nginx
```

Остановка отдельного стека мониторинга:

```bash
cd /opt/R7L-monitor/

docker compose -f docker-compose.monitoring.yml down -v --remove-orphans
```

Удаление SSL-сертификатов:

```bash
certbot delete --cert-name r7learn.xorg.su

certbot delete --cert-name admin.r7learn.xorg.su

certbot delete --cert-name monitor.r7learn.xorg.su
```

---

## English

### 1. Overview

This guide describes how to deploy R7Learn Platform on a Linux server using Docker Compose, Nginx and Let's Encrypt.

Two installation methods are available:

- **Automatic installation** using `scripts/make.sh`.
- **Manual installation** with step-by-step service configuration.

> **Note:** The automatic installation script expects the project to be located at `/opt/R7L-full`.

### 2. Prerequisites

The deployment uses:

- Linux;
- Git;
- Docker;
- Docker Compose;
- Nginx;
- Certbot (for SSL certificates).

DNS records for the configured domains must also be available for external access.

### 3. Clone the repository

```bash
cd /opt/

git clone https://github.com/VLADos-IT/R7L-full.git

cd R7L-full
```

### 4. Generate environment configuration

```bash
cd /opt/R7L-full/

cp .env.example ./scripts

cd ./scripts

bash gen_env.sh

mv .env ../

cd ..
```

The script generates the database password and JWT secret.

Review the generated `.env` file and project configuration before deployment.

### 5. Automatic installation (recommended)

Configure the Let's Encrypt email address:

```bash
nano /opt/R7L-full/scripts/make.sh
```

Run the installation:

```bash
cd /opt/R7L-full/scripts/

bash make.sh
```

The script is designed to build and start the services, configure Nginx and SSL, deploy monitoring and schedule automated backups.

Review the configured domains, email address and installation paths before running it.

### 6. Manual installation

#### 6.1. Create Docker networks

```bash
docker network create r7l-network

docker network create monitoring-net
```

#### 6.2. Build and start services

```bash
cd /opt/R7L-full/

docker compose build

docker compose up -d

docker compose ps
```

#### 6.3. Configure external Nginx

Copy the virtual host configurations:

```bash
cp /opt/R7L-full/EXTERNAL_nginx_configurations/r7learn.xorg.su.conf \
   /etc/nginx/sites-available/

cp /opt/R7L-full/EXTERNAL_nginx_configurations/admin.r7learn.xorg.su.conf \
   /etc/nginx/sites-available/

cp /opt/R7L-full/EXTERNAL_nginx_configurations/monitor.r7learn.xorg.su.conf \
   /etc/nginx/sites-available/
```

Enable the configurations:

```bash
ln -s /etc/nginx/sites-available/r7learn.xorg.su.conf \
      /etc/nginx/sites-enabled/

ln -s /etc/nginx/sites-available/admin.r7learn.xorg.su.conf \
      /etc/nginx/sites-enabled/

ln -s /etc/nginx/sites-available/monitor.r7learn.xorg.su.conf \
      /etc/nginx/sites-enabled/
```

Copy the authentication file:

```bash
cp /opt/R7L-full/nginx/.htpasswd /etc/nginx/
```

Validate and start Nginx:

```bash
nginx -t

systemctl start nginx
```

#### 6.4. Configure SSL

Issue certificates:

```bash
certbot --nginx -d r7learn.xorg.su

certbot --nginx -d admin.r7learn.xorg.su

certbot --nginx -d monitor.r7learn.xorg.su
```

Restart Nginx:

```bash
systemctl restart nginx
```

#### 6.5. Configure permissions

```bash
chown -R 101:101 /opt/R7L-full/resources

chown -R 101:101 /opt/R7L-full/backend/DataProtection-Keys

chown -R 472:472 /opt/R7L-monitor/grafana/data
```

Run these commands after the corresponding directories have been created.

#### 6.6. Deploy monitoring

```bash
mkdir -p /opt/R7L-monitor

cp -r /opt/R7L-full/monitoring/. /opt/R7L-monitor/

cd /opt/R7L-monitor/

docker compose -f docker-compose.monitoring.yml up -d
```

#### 6.7. Verify deployment

| Service | URL |
| :--- | :--- |
| Main platform | https://r7learn.xorg.su |
| Administration panel | https://admin.r7learn.xorg.su |
| Monitoring | https://monitor.r7learn.xorg.su |

### 7. Backup and Restore

Create a backup:

```bash
cd /opt/R7L-full/

bash scripts/backup.sh
```

Backups are stored in `/opt/r7l_backups`. The script retains seven recent copies of each backup type.

Restore the database:

```bash
source /opt/R7L-full/.env

docker exec -i r7l-postgres \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < /opt/r7l_backups/db_backup_YYYY-MM-DD_HH-MM-SS.sql
```

Restore user resources:

```bash
tar xzf /opt/r7l_backups/resources_YYYY-MM-DD_HH-MM-SS.tar.gz \
  -C /opt/R7L-full/resources
```

### 8. Integration Tests

```bash
cd /opt/R7L-full/

docker compose run --rm r7l-integration-test
```

### 9. Update

```bash
cd /opt/R7L-full/

git pull

docker compose build

docker compose up -d
```

### 10. Uninstall

Use the provided cleanup script for routine maintenance:

```bash
cd /opt/R7L-full/

bash scripts/cleanup.sh
```

> **Warning:** Removing Docker volumes can permanently delete the database and other persistent data. Always create backups before proceeding.

For full removal, remove the Docker resources, external Nginx configurations, monitoring stack and SSL certificates as appropriate.

---

For additional information, see the main [README](./README.md), the [API documentation](./docs/API.md) and the [project architecture](./docs/architecture.drawio.png).
