# Uplift Service

FastAPI-сервис uplift-моделирования. Общая информация о проекте — в [README.md](README.md).
Команды выполняются из корня репозитория.

## Структура

Код сервиса лежит в `app/`:

| Файл | Что внутри |
|---|---|
| `app/main.py` | создание приложения FastAPI |
| `app/config.py` | настройки из переменных окружения (`.env`) |
| `app/routes.py` | маршруты API |
| `app/schemas.py` | Pydantic-схемы запросов и ответов |
| `app/model.py` | инференс модели (`predict`); пока заглушка |
| `app/db/` | модели SQLAlchemy, сессия БД, миграции Alembic |
| `app/auth/` | регистрация, выдача и проверка JWT |
| `app/experiments.py` | маршруты экспериментов (под JWT) |

## Запуск PostgreSQL и приложения в Docker

```bash
cp .env.example .env
docker compose up --build
```

PostgreSQL будет доступен с хоста по `localhost:5432`, API — по
`http://localhost:8000`. При запуске контейнера приложения Alembic автоматически
применит миграции. Данные PostgreSQL сохраняются в Docker volume `pgdata`.

Swagger UI: http://localhost:8000/docs

```bash
curl http://localhost:8000/info
```

Чтобы запустить только базу данных в Docker и приложение локально, выполните
`docker compose up -d db`, затем установите зависимости и запустите миграции:

```bash
source .venv/bin/activate
alembic upgrade head
uvicorn app.main:app --reload
```

## База данных

| Таблица | Колонки | Ограничения |
|---|---|---|
| `users` | `id`, `username`, `password` (соль + scrypt-хеш), `created_at` | PK `id`, уникальный индекс `username` |
| `predictions` | `id`, `created_at`, `client_id`, `uplift`, `recommend_treatment`, `model_version` | PK `id`, индекс `client_id` |

Модели — в `app/db/models.py`, миграции — в `app/db/migrations/versions/`. Чтобы изменить
схему, поправьте модель в `app/db/models.py` (Alembic видит только модели из этого файла)
и создайте миграцию:

```bash
alembic revision --autogenerate -m "что изменилось"   # прочитайте сгенерированный файл
alembic upgrade head                                   # откат на шаг: alembic downgrade -1
```

Применённые миграции не правим — создаём новую ревизию.

## Тесты

Тесты используют временную SQLite-базу и не требуют запущенного PostgreSQL:

```bash
pytest -q
```

Тест миграций на настоящем PostgreSQL запускается, только если задан адрес сервера
(он создаёт и удаляет временную базу):

```bash
TEST_DATABASE_URL=postgresql+psycopg://uplift:change-me@localhost:5432/postgres pytest -q
```

## JWT-аутентификация и пользователи

Пользователи хранятся в PostgreSQL. Пароль не сохраняется в открытом виде:
в столбце `password` хранится соль и scrypt-хеш в едином бинарном формате.
Регистрация открыта для локального прототипа.

1. Создайте пользователя через `POST /auth/register`.
2. Получите токен через `POST /auth/token`, передав JSON с `username` и `password`.
3. Передавайте токен в заголовке `Authorization: Bearer <token>` для запросов
   к `/experiments` и `DELETE /history`. В Swagger UI нажмите **Authorize**, вставьте полученный
   JWT и подтвердите: Swagger добавит Bearer-заголовок к защищённым запросам.

Пример:

```bash
curl -X POST http://localhost:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"correct-horse-battery"}'

curl -X POST http://localhost:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"correct-horse-battery"}'

curl -X POST http://localhost:8000/experiments/create_experiment \
  -H 'Authorization: Bearer <token>' \
  -H 'Content-Type: application/json' \
  -d '{"name":"baseline","model_name":"T-learner","dataset_version":"v1"}'

curl -X GET http://localhost:8000/experiments/list_experiments \
  -H 'Authorization: Bearer <token>'
```

Создание эксперимента пока лишь сохраняет его описание в памяти со статусом
`created`; обучение модели ещё не запускается. Операции со списком экспериментов
и их удалением требуют JWT.

## Предсказания и история

`POST /forward` принимает признаки клиента, возвращает uplift и рекомендацию и
сохраняет результат в таблицу `predictions`. Модель пока заглушка (`app/model.py`,
версия `stub`). `GET /history` отдаёт историю с пагинацией (`skip`, `limit`) и
фильтром `client_id`; `DELETE /history` очищает её и требует JWT.

```bash
curl -X POST http://localhost:8000/forward \
  -H 'Content-Type: application/json' \
  -d '{"client_id":"000012768d","age":45,"gender":"U","issue_days":590,"recency_days":4,"n_receipts":4,"purchase_sum":2803,"avg_receipt":700.75,"regular_points_received":25.7,"express_points_received":0,"regular_points_spent":0,"express_points_spent":0,"activity_share_30d":0.5}'

curl "http://localhost:8000/history?limit=10&client_id=000012768d"

curl -X DELETE http://localhost:8000/history -H 'Authorization: Bearer <token>'
```
