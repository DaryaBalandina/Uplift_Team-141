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
| `app/model.py` | инференс TwoModels с проверкой SHA-256 |
| `app/db/` | модели SQLAlchemy, сессия БД, миграции Alembic |
| `app/auth/` | регистрация, выдача и проверка JWT |

## Запуск PostgreSQL и приложения в Docker

```bash
# При первом запуске
cp -n .env.example .env
chmod 600 .env
# Впишите в .env два разных результата команды openssl rand -hex 32
# в POSTGRES_PASSWORD и JWT_SECRET_KEY соответственно.
docker compose config --quiet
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
# В .env задайте DATABASE_URL с тем же паролем, что у PostgreSQL
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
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

Примеры тестов указаны в папке `tests`. Тестируется каждый эндпоинт с проверкой возвращаемых ошибок в различных кейсах передаваемых данных

Тесты используют временную SQLite-базу и не требуют запущенного PostgreSQL:

```bash
pytest -q
```


Тест миграций на настоящем PostgreSQL запускается, только если задан адрес сервера
(он создаёт и удаляет временную базу). Перед запуском задайте POSTGRES_PASSWORD в окружении оболочки.

```bash
TEST_DATABASE_URL="postgresql+psycopg://uplift:${POSTGRES_PASSWORD:?}@localhost:5432/postgres" pytest -q
```

## JWT-аутентификация и пользователи

Пользователи хранятся в PostgreSQL. Пароль не сохраняется в открытом виде:
в столбце `password` хранится соль и scrypt-хеш в едином бинарном формате.
Регистрация открыта для локального прототипа.

1. Создайте пользователя через `POST /auth/register`.
2. Получите токен через `POST /auth/token`, передав JSON с `username` и `password`.
3. Сделайте предсказание модели с помощью ручки /forward (данный функционал доступен без авторизации)
4. Передавайте токен, полученный на шаге 2, в заголовке `Authorization: Bearer <token>` для запросов
   к `DELETE /history/{experiment_id}` и `DELETE /history`. В Swagger UI нажмите **Authorize**, вставьте полученный
   JWT и подтвердите: Swagger добавит Bearer-заголовок к защищённым запросам.

Пример:

```bash
curl -X POST http://localhost:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"correct-horse-battery"}'

curl -X POST http://localhost:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"correct-horse-battery"}'

curl -X POST \
  'http://localhost:8000/forward' \
  -H 'accept: */*' \
  -H 'Content-Type: application/json' \
  -d '{
  "client_id": "000012768d",
  "age": 45,
  "gender": "U",
  "issue_days": 590,
  "redeem_days": 120,
  "no_redeem": 0,
  "recency_days": 4,
  "n_receipts": 4,
  "purchase_sum": 2803,
  "avg_receipt": 700.75,
  "regular_points_received": 25.7,
  "express_points_received": 0,
  "regular_points_spent": 0,
  "express_points_spent": 0,
  "activity_share_30d": 0.5
}'

curl -X DELETE \
  'http://localhost:8000/history/<id эксперимента>' \
  -H 'Authorization: Bearer <token>'

```

При каждом удалении возвращается имя пользователя, выполневшего это дейстивие. Все операции по удалению данных из БД требуют наличие JWT.
Удаление происходит по конкретному id эксперимента. В случае отсутствия такого id пользователь получает ошибку 404, а без авторизации 401

## Предсказания и история

`POST /forward` принимает признаки клиента, возвращает uplift и рекомендацию и
сохраняет результат в таблицу `predictions`. Версия модели равна SHA-256 файла `api/uplift_model.joblib`.
Путь задаёт `MODEL_PATH`. Используйте только доверенный файл с ожидаемой контрольной суммой.
Сервис кэширует модель после первой загрузки. `GET /health` проверяет загрузку модели.
При ошибке загрузки или прогноза API возвращает 503 без записи в историю.

Обязательны все 14 признаков. Поля `age` и `redeem_days` допускают null,
пропуски заполняет сохранённый медианный импутер. Он создан в scikit-learn 1.3.0.
На Python 3.12 используется 1.3.2 с предупреждением о версии. Контрольные
прогнозы проверяются в `tests/test_history.py`. Поле `no_redeem` принимает 0 или 1.
Необязательный `client_id` нужен только для истории. Рекомендация при uplift > 0
служит демонстрационным правилом.

 `GET /history` отдаёт историю с пагинацией (`offset`, `limit`) и
фильтром `client_id`; `DELETE /history` очищает её и требует JWT.

```bash
curl -X POST http://localhost:8000/forward \
  -H 'Content-Type: application/json' \
  -d '{"client_id":"000012768d","age":45,"gender":"U","issue_days":590,"redeem_days":120,"no_redeem":0,"recency_days":4,"n_receipts":4,"purchase_sum":2803,"avg_receipt":700.75,"regular_points_received":25.7,"express_points_received":0,"regular_points_spent":0,"express_points_spent":0,"activity_share_30d":0.5}'

curl "http://localhost:8000/history?limit=10&client_id=000012768d"

curl -X DELETE http://localhost:8000/history -H 'Authorization: Bearer <token>'
```
