# Karya workflow diagrams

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
    API->>DB: Recheck membership and related work
    UI->>API: PATCH task with version and operation key
    API->>DB: Check authority, update, log and commit
    API-->>UI: Confirmed revision
    UI->>API: Refetch list and dashboard on return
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
    Tick->>DB: Insert unique pending job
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
            Admin->>API: Request retry
            API->>DB: Check admin access and requeue eligible job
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
    PR[GitHub Actions] --> Tests[Acceptance and security]
    Tests --> Demo[Compose web and worker image]
    Demo --> Postgres[Temporary PostgreSQL]
    Demo --> Mailpit
    Tests --> Approval[Approved main release]
    Approval --> Registry[Artifact Registry digest]
    Registry --> Migration[Neon migration and runtime grants]
    Migration --> API[Cloud Run FastAPI]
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
