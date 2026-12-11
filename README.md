# Р7Лаб

[Русский](#русский) | [English](#english)

---

## Русский

### О проекте

**Р7Лаб** — платформа дистанционного обучения, предназначенная для создания, организации и прохождения интерактивных учебных курсов.

Платформа объединяет учебные материалы, тестирование и практические задания в единой образовательной среде. Студенты могут проходить курсы, отслеживать свой прогресс, выполнять задания и взаимодействовать с преподавателями через систему комментариев.

Для управления образовательным контентом предусмотрена отдельная административная панель.

Система построена на микросервисной архитектуре и разворачивается с использованием Docker Compose. Backend предоставляет REST API, а вспомогательные сервисы отвечают за обработку учебных материалов, генерацию тестов и проверку практических работ.

### Возможности

- **Образовательные курсы** — структурирование учебного материала по отдельным курсам и урокам.
- **Интерактивное обучение** — прохождение тестов и выполнение практических заданий.
- **Отслеживание прогресса** — сохранение результатов и прогресса обучения студентов.
- **Проверка заданий** — автоматизированная обработка и проверка пользовательских решений.
- **Комментарии** — взаимодействие студентов и преподавателей.
- **Администрирование** — управление курсами, уроками, тестами и практическими заданиями.
- **Обработка материалов** — преобразование DOCX-документов в Markdown.
- **Мониторинг** — сбор метрик и логов инфраструктуры.

### Технологический стек

| Компонент | Технологии |
| :--- | :--- |
| Backend | C#, ASP.NET Core 8, Entity Framework Core |
| Авторизация | JWT Bearer, Argon2 |
| База данных | PostgreSQL 15 |
| Frontend | HTML, CSS, JavaScript (ES Modules) |
| Сборка frontend | Node.js, Vite |
| Вспомогательные сервисы | Python 3, FastAPI, python-docx |
| Web-сервер | Nginx |
| Контейнеризация | Docker, Docker Compose |
| Мониторинг | Prometheus, Grafana, Loki, Promtail |
| Дополнительные инструменты мониторинга | Alertmanager, Node Exporter, cAdvisor |

### Архитектура

Система состоит из нескольких взаимодействующих компонентов, каждый из которых отвечает за отдельную функциональную область.

![Архитектура Р7Лаб](docs/architecture.drawio.png)

### Компоненты системы

| Компонент | Назначение |
| :--- | :--- |
| `frontend` | Пользовательский интерфейс платформы |
| `admin_panel` | Административная панель управления |
| `backend` | REST API, бизнес-логика и взаимодействие с БД |
| `converter` | Преобразование DOCX-документов в Markdown |
| `TestCreator` | Генерация тестов из текстовых файлов |
| `ExerciseCheck` | Проверка практических заданий: сравнение решений в форматах DOCX, XLSX и PPTX с эталоном; в ответе указывается, создан ли файл в Р7-Офис (мягкий признак; `REQUIRE_R7_OFFICE=1` делает его обязательным) |
| `nginx` | Внутренний reverse proxy |
| `EXTERNAL_nginx_configurations` | Конфигурации внешнего Nginx |
| `integration_test` | Интеграционные тесты платформы |
| `monitoring` | Инфраструктура мониторинга и сбора логов |

### Структура репозитория

```text
R7L-full/
├── admin_panel/                  # Административная панель
├── backend/                      # ASP.NET Core backend и SQL-скрипты
├── converter/                    # DOCX → Markdown
├── ExerciseCheck/                # Проверка практических заданий
├── TestCreator/                  # Генератор тестов
├── frontend/                     # Пользовательский интерфейс
├── nginx/                        # Внутренний Nginx
├── EXTERNAL_nginx_configurations/# Внешние конфигурации Nginx
├── monitoring/                   # Система мониторинга
├── integration_test/             # Интеграционные тесты
├── docs/                         # Документация и схема архитектуры
├── scripts/                      # Скрипты обслуживания
├── docker-compose.yml            # Конфигурация Docker Compose
├── README.md                     # Основная документация
├── INSTALL.md                    # Инструкция по установке
└── LICENSE                       # Лицензия проекта
```

### Роли пользователей

| Роль | Возможности |
| :--- | :--- |
| `admin` | Управление курсами, учебными материалами, тестами и заданиями; модерация комментариев |
| `student` | Прохождение курсов, выполнение тестов и отправка решений практических заданий |
| `guest` | Просмотр публичного образовательного контента |

**Типы учебных элементов:**

- `lesson` — учебный материал;
- `test` — тестирование знаний;
- `exercise` — практическое задание.

### Конфигурация

Основные переменные окружения:

| Переменная | Назначение |
| :--- | :--- |
| `POSTGRES_USER` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | Пароль пользователя PostgreSQL |
| `POSTGRES_DB` | Название базы данных |
| `JWT_SECRET` | Секретный ключ подписи JWT-токенов |

Файл `.env` создаётся с помощью `scripts/gen_env.sh` на основе `.env.example`. Пароль базы данных и JWT-секрет генерируются автоматически.

### Развертывание

Для установки и первоначальной настройки платформы подготовлена отдельная инструкция.

**[Руководство по установке и настройке →](./INSTALL.md)**

В нём описаны:
- подготовка сервера;
- настройка переменных окружения;
- сборка и запуск Docker-сервисов;
- настройка Nginx и SSL;
- запуск системы мониторинга;
- проверка работоспособности платформы.

### Резервное копирование

Для создания резервной копии используется скрипт:

```bash
bash scripts/backup.sh
```

Резервные копии сохраняются в `/opt/r7l_backups`:

- дамп базы данных PostgreSQL;
- архив пользовательских ресурсов.

Скрипт сохраняет семь последних резервных копий каждого типа.

Для восстановления базы данных:

```bash
docker exec -i r7l-postgres \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < /opt/r7l_backups/db_backup_YYYY-MM-DD_HH-MM-SS.sql
```

Для восстановления пользовательских ресурсов:

```bash
tar xzf /opt/r7l_backups/resources_YYYY-MM-DD_HH-MM-SS.tar.gz \
  -C /opt/R7L-full/resources
```

### Интеграционное тестирование

Интеграционные тесты проверяют доступность основных компонентов платформы:

- пользовательского интерфейса;
- административной панели;
- backend API.

Тестирование запускается автоматически через Docker Compose и GitHub Actions при каждом `push` и `pull request`.

Ручной запуск:

```bash
docker compose run --rm r7l-integration-test
```

### Документация API

Полное описание REST API, включая эндпоинты, форматы запросов и ответов, а также обработку ошибок:

**[Документация API →](./docs/API.md)**

### Обновление

Для обновления проекта до актуальной версии:

```bash
git pull
docker compose build
docker compose up -d
```

### Обслуживание

Для очистки и обслуживания окружения предусмотрен скрипт:

```bash
bash scripts/cleanup.sh
```

Перед выполнением операций, затрагивающих Docker volumes, рекомендуется создать резервную копию.

> **Внимание:** `docker compose down -v` удаляет тома Docker, в том числе том базы данных. Это может привести к безвозвратной потере данных.

### Лицензия

Проект распространяется под лицензией [Apache License 2.0](./LICENSE).

---

## English

### Overview

**R7Learn Platform** is an e-learning platform designed to create, organize and deliver interactive educational courses.

The platform combines learning materials, knowledge assessments and practical exercises in a unified learning environment. Students can follow courses, track their progress, complete assignments and communicate through the commenting system.

A dedicated administration panel provides tools for managing educational content.

The system follows a service-oriented architecture and is deployed using Docker Compose. The ASP.NET Core backend exposes a REST API, while auxiliary services handle educational material processing, test generation and practical assignment verification.

### Features

- **Educational courses** — organize learning materials into courses and individual units.
- **Interactive learning** — take tests and complete practical exercises.
- **Progress tracking** — record student progress and learning results.
- **Automated assignment processing** — process and verify submitted solutions.
- **Comments** — enable communication between students and instructors.
- **Administration** — manage courses, lessons, tests and practical exercises.
- **Content processing** — convert DOCX documents into Markdown.
- **Monitoring** — collect infrastructure metrics and logs.

### Tech Stack

| Component | Technologies |
| :--- | :--- |
| Backend | C#, ASP.NET Core 8, Entity Framework Core |
| Authentication | JWT Bearer, Argon2 |
| Database | PostgreSQL 15 |
| Frontend | HTML, CSS, JavaScript (ES Modules) |
| Frontend build | Node.js, Vite |
| Auxiliary services | Python 3, FastAPI, python-docx |
| Web server | Nginx |
| Containerization | Docker, Docker Compose |
| Monitoring | Prometheus, Grafana, Loki, Promtail |
| Additional monitoring tools | Alertmanager, Node Exporter, cAdvisor |

### Architecture

R7Learn consists of several interconnected services, each responsible for a specific part of the platform.

![R7Learn Platform Architecture](docs/architecture.drawio.png)

### System Components

| Component | Description |
| :--- | :--- |
| `frontend` | Main user interface |
| `admin_panel` | Administrative interface |
| `backend` | REST API, business logic and database access |
| `converter` | DOCX-to-Markdown conversion service |
| `TestCreator` | Test generation from text files |
| `ExerciseCheck` | Practical assignment verification through DOCX, XLSX and PPTX comparison |
| `nginx` | Internal reverse proxy |
| `EXTERNAL_nginx_configurations` | External Nginx configurations |
| `integration_test` | Platform integration tests |
| `monitoring` | Infrastructure monitoring and log collection |

### User Roles

| Role | Capabilities |
| :--- | :--- |
| `admin` | Manage courses, learning materials, tests and exercises; moderate comments |
| `student` | Follow courses, take tests and submit practical assignments |
| `guest` | Browse public educational content |

**Course unit types:**

- `lesson` — learning material;
- `test` — knowledge assessment;
- `exercise` — practical assignment.

### Configuration

Main environment variables:

| Variable | Description |
| :--- | :--- |
| `POSTGRES_USER` | PostgreSQL username |
| `POSTGRES_PASSWORD` | PostgreSQL user password |
| `POSTGRES_DB` | Database name |
| `JWT_SECRET` | Secret key used to sign JWT tokens |

The `.env` file is generated using `scripts/gen_env.sh` based on `.env.example`. The database password and JWT secret are generated automatically.

### Deployment

A separate installation guide covers the deployment and initial configuration of the platform.

**[Installation and Configuration Guide →](./INSTALL.md)**

### Backup and Restore

Create a backup:

```bash
bash scripts/backup.sh
```

Backups are stored in `/opt/r7l_backups` and include PostgreSQL database dumps and user resource archives. The script retains the seven most recent backups of each type.

### Integration Testing

Integration tests verify the availability of the frontend, administration panel and backend API.

They run automatically through Docker Compose and GitHub Actions on every `push` and `pull request`.

Run manually:

```bash
docker compose run --rm r7l-integration-test
```

### API Reference

See **[docs/API.md](./docs/API.md)** for the REST API reference, endpoint descriptions, request and response formats, and error handling.

### Updating

```bash
git pull
docker compose build
docker compose up -d
```

### Maintenance

Use the provided maintenance script:

```bash
bash scripts/cleanup.sh
```

Always create backups before performing operations that affect Docker volumes.

> **Warning:** `docker compose down -v` removes Docker volumes, including the database volume. This can result in permanent data loss.

### License

This project is licensed under the [Apache License 2.0](./LICENSE).

