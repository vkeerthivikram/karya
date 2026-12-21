# Karya workflow diagrams

Use the first diagram to follow a dashboard click through to a task update. The second traces a reminder from scheduling to delivery.

## Drill-down and update

```mermaid
sequenceDiagram
    actor User
    participant UI as React
    participant API as FastAPI
    participant DB as PostgreSQL
    User->>UI: Select My work or Work I manage
    UI->>API: GET /api/insights with scope
    API->>DB: Count authorized work and weekly completions
    DB-->>API: Authorized aggregates
    API-->>UI: Cards and ranges
    User->>UI: Select metric or bar
    UI->>API: GET /api/insights with metric, range and page
    API->>DB: Same predicate, ordered rows and total
    API-->>UI: Records or empty view
    User->>UI: Open task
    UI->>API: GET /api/tasks/{id}/focus
    API->>DB: Check membership and task visibility
    alt Independent task outside the viewer's assignments and creations
        API-->>UI: 404 Task unavailable
    else Visible task
        API-->>UI: Task and visible related work
        UI->>API: PATCH task with version and operation key
        API->>DB: Validate change and record completion on transition to Done
        API-->>UI: Confirmed revision
        UI->>API: Refetch list and dashboard on return
    end
```

## Overdue delivery

```mermaid
sequenceDiagram
    participant Tick as delivery.tick
    participant DB as PostgreSQL
    participant Worker as delivery.dispatch
    participant Mail as SMTP or Resend
    participant API as FastAPI
    participant Admin
    Tick->>DB: Lock due tasks, skip locked
    alt Independent and strictly past deadline
        Tick->>DB: Deduplicate by task, recipient and deadline revision
    else Team review
        Tick->>DB: Schedule due warning, repeat or escalation when eligible
    end
    Worker->>DB: Lock job and recheck eligibility
    alt Completed, archived, rescheduled or reassigned
        DB-->>Worker: Cancelled with reason
    else Eligible
        Worker->>DB: Commit Sending with 90 second lease
        Worker->>Mail: Submit using stable token
        alt Accepted
            Worker->>DB: Sent and event
        else Retryable failure
            Worker->>DB: Retry scheduled with backoff
        else Eighth failure
            Worker->>DB: Failed
            Admin->>API: POST /api/retry-mail
            API->>DB: Check recent admin login and lock Failed job
            API->>DB: Reset failure count and record Pending
            Worker->>DB: Recheck eligibility before sending
        end
    end
```

## Responsibilities

```mermaid
classDiagram
    class Task {
      int owner
      int creator
      int deadline_revision
      int due
      string status
    }
    class collaboration {
      active_member()
      check_status()
      lifecycle()
      bulk()
    }
    class insights {
      windows()
      report()
    }
    class delivery {
      tick()
      process()
      claim()
      dispatch()
    }
    class main {
      identity()
      change()
      retry_mail()
    }
    main --> collaboration
    main --> insights
    main --> delivery
    collaboration --> Task
    insights --> Task
    delivery --> Task
    delivery --> MailJob
    delivery --> MailAttempt
    insights --> Completion
```

## Data relationships

```mermaid
erDiagram
    USERS ||--o{ MEMBERS : joins
    PROJECTS ||--o{ MEMBERS : includes
    PROJECTS ||--o{ TASKS : contains
    USERS ||--o{ TASKS : creates
    USERS ||--o{ TASKS : owns
    TASKS o|--o{ TASKS : parent
    TASKS o|--o{ EVENTS : activity
    USERS o|--o{ EVENTS : actor
    TASKS ||--o{ COMPLETIONS : finishes
    USERS ||--o{ COMPLETIONS : assignee
    USERS o|--o{ COMPLETIONS : actor
    COMPLETIONS {
      int id PK
      int task FK
      int owner FK
      int actor FK
      int at
    }
    TASKS ||--o{ MAIL_JOBS : schedules
    USERS ||--o{ MAIL_JOBS : recipient
    MAIL_JOBS ||--o{ MAIL_ATTEMPTS : records
    TASKS {
      int id PK
      int parent FK
      int deadline_revision
    }
    MAIL_JOBS {
      string token PK "Independent overdue key includes task, recipient and revision"
      int task FK
      int recipient FK
      int revision
      string stage
      int available
    }
    MAIL_ATTEMPTS {
      int id PK
      string token FK
      int at
      string stage
    }
```

## Deployment

```mermaid
flowchart LR
    PR[Pull request] --> Checks[Acceptance and security]
    Manual[Manual main workflow] --> Checks
    Checks --> Demo[Compose web and worker image]
    Demo --> Postgres[Temporary PostgreSQL]
    Demo --> Mailpit
    Checks -->|Pull request or verify| Stop[Report results]
    Checks -->|Manual prepare or deploy| Approval[Production approval]
    Approval --> Registry[Artifact Registry digest]
    Registry --> Migration[Neon migration and runtime grants]
    Migration --> Prepared[Prepare stops here]
    Migration -->|Deploy| API[Cloud Run FastAPI]
    API -. Release complete .-> Publish[Publish Hosting assets]
    Browser --> Hosting[Firebase Hosting]
    Hosting --> API
    API --> Neon[Neon PostgreSQL]
    API --> Queue[Cloud Tasks]
    Queue --> Worker[Cloud Run tick handler]
    Scheduler --> Worker
    Worker --> Neon
    Worker --> Resend
```
