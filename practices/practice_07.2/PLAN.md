# План реализации практики 7.2 в n8n

## Цель

Собрать три связанных n8n workflow для обработки GitHub Issues, классификации с помощью AI и еженедельной статистики:

1. `Workflow 1 — GitHub Issue Classifier` — основной сценарий обработки открытых Issues.
2. `Sub-workflow — Issue Classifier` — AI-классификатор с Structured Output Parser.
3. `Weekly GitHub Statistics` — сбор статистики за неделю, сравнение с прошлой неделей и отправка HTML-отчёта через Gmail.

---

## Архитектура workflow

```text
Workflow 1 — GitHub Issue Classifier

Webhook (GitHub Issues)
        ↓
IF: action == opened
        ↓
Code: Normalize Issue Data
        ↓
Execute Workflow: Issue Classifier
        ↓
Code: Merge Issue + Classification
        ↓
IF: known type and confidence >= 0.8
        ├── true → Switch by type
        │             ├── bug     → GitHub API: add bug label
        │             ├── task    → GitHub API: add task label
        │             └── feature → GitHub API: add feature label
        │
        └── false → GitHub API: add needs-triage label
                     (без комментария)
```

```text
Sub-workflow — Issue Classifier

Execute Workflow Trigger
        ↓
Basic LLM Chain
        ↓
Structured Output Parser
        ↓
Return type, confidence and reason
```

```text
Weekly GitHub Statistics

Cron: 0 9 * * MON
        ↓
Code: Calculate Week Range
        ↓
4 GitHub API requests
        ↓
Code: Group by type and author
        ↓
Data Table: read previous week
        ↓
Code: Calculate delta
        ↓
Basic LLM Chain: AI annotation
        ↓
Code: Build HTML
        ↓
Gmail
        ↓
Data Table: save current week
```

---

# 1. Sub-workflow — Issue Classifier

## Назначение

Получает `title` и `body` Issue, определяет тип и возвращает структурированный результат:

```json
{
  "type": "bug",
  "confidence": 0.94,
  "reason": "The issue describes an application crash after login."
}
```

## Узел Execute Workflow Trigger

Ожидаемый вход:

```json
{
  "title": "Application crashes after login",
  "body": "The application exits with an exception..."
}
```

Дополнительно при необходимости можно передать и вернуть поля контекста:

```json
{
  "title": "...",
  "body": "...",
  "issue_number": 42,
  "owner": "student",
  "repo": "test-repository"
}
```

## Узел Basic LLM Chain

Инструкция для модели:

```text
You classify GitHub Issues.

Choose exactly one type:
- bug — an existing behavior is broken, crashes, or produces an incorrect result
- task — a concrete implementation or maintenance task
- feature — a request for new functionality

If the Issue is ambiguous, vague, or does not contain enough information,
use type "unknown" and a low confidence.

Return confidence from 0 to 1.
Do not invent details.

Issue title:
{{ $json.title }}

Issue body:
{{ $json.body }}
```

## Structured Output Parser

JSON Schema:

```json
{
  "type": "object",
  "properties": {
    "type": {
      "type": "string",
      "enum": ["bug", "task", "feature", "unknown"]
    },
    "confidence": {
      "type": "number",
      "minimum": 0,
      "maximum": 1
    },
    "reason": {
      "type": "string"
    }
  },
  "required": ["type", "confidence", "reason"],
  "additionalProperties": false
}
```

Разрешение `unknown` необходимо для расплывчатых Issues, которые должны попасть в `needs-triage`.

---

# 2. Workflow 1 — GitHub Issue Classifier

## Webhook

Настройки:

- HTTP Method: `POST`
- Path: `github-issues`
- GitHub event: `Issues`
- Обрабатываемое действие: только `opened`
- Для production желательно настроить webhook secret.

Первый IF проверяет:

```javascript
{{ $json.action === "opened" }}
```

Для остальных действий workflow завершается.

## Code — Normalize Issue Data

Узел приводит GitHub payload к единой структуре:

```javascript
const payload = $json.body ?? $json;
const issue = payload.issue;
const repository = payload.repository;

return [
  {
    json: {
      owner: repository.owner.login,
      repo: repository.name,
      issue_number: issue.number,
      issue_id: issue.id,
      title: issue.title ?? "",
      body: issue.body ?? "",
      html_url: issue.html_url,
      author: issue.user?.login ?? "unknown",
      author_association: issue.author_association ?? "NONE",
      action: payload.action
    }
  }
];
```

## Execute Workflow

Вызывает `Sub-workflow — Issue Classifier` и передаёт `title` и `body`.

## Code — Merge Issue + Classification

Итоговая структура должна содержать исходные данные Issue и результат классификации:

```json
{
  "owner": "student",
  "repo": "test-repository",
  "issue_number": 42,
  "title": "Application crashes after login",
  "body": "...",
  "author": "user1",
  "classification": {
    "type": "bug",
    "confidence": 0.94,
    "reason": "..."
  }
}
```

## IF — reliable classification

Условие успешной классификации:

```javascript
{{
  ["bug", "task", "feature"].includes($json.classification.type)
  && Number($json.classification.confidence) >= 0.8
}}
```

Если условие ложно, Issue получает только label `needs-triage`. Комментарий не публикуется.

## Switch по типу

Switch проверяет:

```javascript
{{ $json.classification.type }}
```

Варианты:

| Значение | Label |
|---|---|
| `bug` | `bug` |
| `task` | `task` |
| `feature` | `feature` |

## Добавление label через GitHub API

Если GitHub node не предоставляет нужную операцию, использовать HTTP Request:

```text
POST https://api.github.com/repos/{{$json.owner}}/{{$json.repo}}/issues/{{$json.issue_number}}/labels
```

Headers:

```text
Accept: application/vnd.github+json
X-GitHub-Api-Version: 2022-11-28
Authorization: Bearer <GitHub credential>
```

Body для каждой ветки:

```json
{
  "labels": ["bug"]
}
```

Для остальных веток заменить значение на `task`, `feature` или `needs-triage`.

Labels должны быть заранее созданы в тестовом репозитории либо создаваться отдельным подготовительным сценарием.

---

# 3. Weekly GitHub Statistics

## Cron

Расписание:

```text
0 9 * * MON
```

Для проверки допускается ручной запуск, но Cron должен быть настроен.

## Диапазон недели

Code node формирует `week_start` и `week_end`, например:

```json
{
  "week_start": "2026-12-14T00:00:00Z",
  "week_end": "2026-12-21T00:00:00Z"
}
```

## Четыре запроса GitHub API

1. Все Issues за неделю:

```text
GET /search/issues?q=repo:OWNER/REPO+is:issue+created:START..END
```

2. Issues с label `bug`:

```text
GET /search/issues?q=repo:OWNER/REPO+is:issue+label:bug+created:START..END
```

3. Issues с label `task`:

```text
GET /search/issues?q=repo:OWNER/REPO+is:issue+label:task+created:START..END
```

4. Issues с label `feature`:

```text
GET /search/issues?q=repo:OWNER/REPO+is:issue+label:feature+created:START..END
```

## Code — группировка статистики

Результат:

```json
{
  "week_start": "2026-12-14",
  "week_end": "2026-12-21",
  "total": 8,
  "by_type": {
    "bug": 3,
    "task": 2,
    "feature": 2,
    "unknown": 1
  },
  "by_author": {
    "alice": 3,
    "bob": 2,
    "charlie": 3
  }
}
```

Тип можно определять по labels `bug`, `task`, `feature`; если label типа отсутствует, использовать `unknown`.

---

# 4. Data Table, diff и AI-аннотация

## Формат записи Data Table

Одна запись на неделю:

| Поле | Тип |
|---|---|
| `week_start` | String |
| `week_end` | String |
| `total` | Number |
| `bug` | Number |
| `task` | Number |
| `feature` | Number |
| `unknown` | Number |
| `by_author_json` | String |
| `created_at` | String |

Пример:

```json
{
  "week_start": "2026-12-14",
  "week_end": "2026-12-21",
  "total": 8,
  "bug": 3,
  "task": 2,
  "feature": 2,
  "unknown": 1
}
```

## Расчёт Δ

Сначала получить предыдущую запись из Data Table, затем рассчитать разницу и только после отправки письма сохранить текущую неделю.

```json
{
  "total_delta": 2,
  "bug_delta": 1,
  "task_delta": -1,
  "feature_delta": 2,
  "unknown_delta": 0
}
```

## AI-комментарий

Basic LLM Chain получает текущую неделю, предыдущую неделю и delta:

```text
Analyze the weekly GitHub Issue statistics.

Current week:
{{ JSON.stringify($json.current_week) }}

Previous week:
{{ JSON.stringify($json.previous_week) }}

Changes:
{{ JSON.stringify($json.delta) }}

Write a short neutral summary in Russian.
Mention the main increase or decrease by issue type.
Do not invent reasons that are not present in the data.
Return only the summary text.
```

В HTML-письме результат выводится блоком:

```html
<h2>AI-комментарий недели</h2>
<p>{{ $json.ai_comment }}</p>
```

---

# 5. Порядок реализации и проверки

1. Создать labels `bug`, `task`, `feature`, `needs-triage` в тестовом репозитории.
2. Собрать Sub-workflow классификатора.
3. Проверить Sub-workflow на `bug`, `task`, `feature` и расплывчатом Issue.
4. Собрать Workflow 1 с Webhook.
5. Проверить установку labels для всех трёх типов.
6. Проверить `needs-triage` при confidence ниже `0.8` или типе `unknown`.
7. Проверить, что в ветке `needs-triage` не публикуется комментарий.
8. Подключить Execute Workflow node к Sub-workflow.
9. Собрать Cron workflow статистики.
10. Добавить четыре GitHub API-запроса.
11. Реализовать группировку по типу и автору.
12. Подключить Gmail и проверить HTML-письмо.
13. Добавить Data Table и расчёт delta.
14. Добавить AI-аннотацию недели.
15. Для каждого этапа сохранить скриншоты успешных Executions.
16. Экспортировать в JSON все три workflow.

## Материалы для сдачи

- JSON Workflow 1.
- JSON Sub-workflow классификатора.
- JSON сценария статистики.
- Ссылка на тестовый репозиторий.
- Issues всех типов и расплывчатый Issue с `needs-triage`.
- Скриншоты Executions.
- Скриншот Gmail-письма.
- Для задания со звёздочкой — Data Table минимум за две недели.
