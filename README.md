# Notification Service

Serviço de notificações multicanal (webhook e email) em **Python + FastAPI**, organizado com **Domain-Driven Design**. A API recebe o pedido, grava no PostgreSQL e coloca na fila. Workers independentes consomem a fila e entregam, com **retry e backoff exponencial** e **dead letter queue** quando as tentativas acabam.

Projeto de estudo e portfólio. Pontos que um deploy real precisaria tratar estão em [Considerações para produção](#considerações-para-produção).

## Como funciona

```mermaid
flowchart LR
    C[Cliente] -->|POST /api/v1/notifications| API
    API -->|1. salva QUEUED + commit| PG[(PostgreSQL)]
    API -->|2. publica o id| EX{{RabbitMQ<br/>exchange notifications}}
    EX --> Q1[notifications.webhook]
    EX --> Q2[notifications.email]
    Q1 --> W1[worker webhook]
    Q2 --> W2[worker email]
    W1 -->|POST JSON| WH[URL do destinatário]
    W2 -->|SMTP| SMTP[Mailpit / provedor SMTP]
    W1 & W2 -->|atualiza status| PG
    W1 & W2 -.->|falhou: espera N segundos| R[notifications.canal.retry.Ns]
    R -.->|TTL expira| EX
    W1 & W2 -.->|tentativas esgotadas| DLQ[notifications.dlq]
```

1. A API valida o pedido, salva a notificação e **só depois do commit** publica o id na fila. Publicar antes deixaria na fila uma notificação que pode nem existir no banco.
2. O worker do canal lê a mensagem, relê a notificação do banco e passa para `PROCESSING`. Notificações canceladas ou já enviadas são ignoradas, o que torna o consumo idempotente.
3. Se o envio funciona, a notificação vira `SENT`. Se falha, vira `FAILED` e, havendo tentativas, vai para uma fila de espera com TTL (1 s, 2 s, 4 s... conforme o backoff). Ao expirar, a mensagem volta para a fila do canal.
4. Esgotadas as tentativas (`MAX_RETRY_ATTEMPTS`), a mensagem vai para a `notifications.dlq` com o motivo da falha nos headers.

### Ciclo de vida da notificação

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> QUEUED
    PENDING --> CANCELLED
    QUEUED --> PROCESSING
    QUEUED --> CANCELLED
    PROCESSING --> SENT
    PROCESSING --> FAILED
    FAILED --> QUEUED: retry (automático ou manual)
```

As transições válidas vivem no próprio domínio (`domain/value_objects/status.py`). Uma transição inválida, como cancelar uma notificação já enviada, vira **409** na API.

## Arquitetura

```
API (FastAPI) ──► Application (use cases, ports) ──► Domain (entidades, value objects, eventos)
                                                          ▲
Infrastructure (SQLAlchemy, RabbitMQ, Jinja2, providers) ─┘  implementa as ports
```

| Camada | Conteúdo |
|---|---|
| `domain/` | `Notification` (aggregate root com máquina de estados), `Recipient`, `Template`, value objects validados (`EmailAddress`, `Channel`, `Priority`, `Status`), eventos de domínio e interfaces de repositório. Sem dependências externas. |
| `application/` | Use cases (enviar, consultar, cancelar, reenviar, processar, CRUD de templates), DTOs e **ports**: `UnitOfWork`, `NotificationQueue`, `RetryQueue`, `NotificationProvider`, `TemplateRenderer`. |
| `infrastructure/` | Adaptadores: repositórios SQL, `SqlUnitOfWork`, `RabbitMQMessaging`, `JinjaTemplateRenderer`, `WebhookProvider`, `EmailProvider`, configuração e logs. |
| `api/` | Routers, schemas pydantic e injeção de dependência. |
| `workers/` | Ponto de entrada dos consumers, um processo por canal. |

### Decisões de projeto

- **Unit of Work.** Os repositórios não fazem commit. O `UnitOfWork` abre uma sessão por `async with`, entrega os dois repositórios sobre a mesma transação e faz rollback automático se algo lançar exceção.
- **Mensagem só com o id.** O worker sempre relê o estado atual do banco. Cancelar uma notificação que espera na fila funciona, porque o worker vê `CANCELLED` e descarta.
- **Uma fila de retry por (canal, atraso).** O TTL por mensagem do RabbitMQ só expira a mensagem na cabeça da fila, então atrasos diferentes na mesma fila se bloqueariam. Com um TTL fixo por fila isso não acontece. Detalhes em `infrastructure/messaging/rabbitmq.py`.
- **Schemas da API separados dos DTOs.** O pydantic é detalhe da API. Os use cases recebem *commands* simples e a validação do domínio acontece ao construir os value objects.
- **Templates em sandbox.** Os templates são escritos por usuários da API, então o Jinja2 roda em `SandboxedEnvironment` com `StrictUndefined`: variável ausente é erro, e o template não alcança atributos internos do Python.
- **Testes sem infraestrutura onde possível.** Os fakes (`FakeUnitOfWork` com commit/rollback de verdade, filas e providers em memória) permitem testar os use cases e a API em milissegundos. Os testes de integração usam Postgres e RabbitMQ reais.

## Como rodar

Requisitos: Python 3.14 (ou 3.12+), Docker.

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

docker compose up -d                  # Postgres, RabbitMQ e Mailpit
python -m alembic upgrade head        # cria as tabelas

uvicorn main:app --reload             # API em http://localhost:8000  (docs em /docs)
python -m workers.worker webhook      # em outro terminal
python -m workers.worker email        # em outro terminal
```

Ou tudo em containers (API, dois workers e a infraestrutura):

```bash
docker compose --profile app up -d --build
```

Interfaces úteis: documentação da API em <http://localhost:8000/docs>, RabbitMQ em <http://localhost:15672> (`guest`/`guest`) e a caixa de entrada dos emails em <http://localhost:8025>.

## Usando a API

Enviar um email com template:

```bash
# 1. cria o template
curl -X POST localhost:8000/api/v1/templates -H "Content-Type: application/json" -d '{
  "name": "boas-vindas",
  "channel": "email",
  "subject_template": "Bem-vindo, {{ nome }}",
  "body_template": "Olá {{ nome }}, seu plano é {{ plano }}."
}'

# 2. envia usando o template (template_id vem da resposta anterior)
curl -X POST localhost:8000/api/v1/notifications -H "Content-Type: application/json" -d '{
  "recipient_name": "Maria",
  "channel": "email",
  "email": "maria@exemplo.com",
  "template_id": "<id-do-template>",
  "template_variables": {"nome": "Maria", "plano": "Pro"},
  "priority": "high"
}'
# 202 {"id": "...", "status": "queued", "channel": "email", "created_at": "..."}

# 3. acompanha
curl localhost:8000/api/v1/notifications/<id>
```

Enviar um webhook:

```bash
curl -X POST localhost:8000/api/v1/notifications -H "Content-Type: application/json" -d '{
  "recipient_name": "Sistema de pedidos",
  "channel": "webhook",
  "webhook_url": "https://exemplo.com/hooks/notificacoes",
  "content": "Pedido 123 enviado",
  "metadata": {"pedido": 123}
}'
```

O webhook recebe um `POST` com `{"notification_id", "subject", "content", "priority", "metadata"}`. Qualquer resposta que não seja 2xx conta como falha e entra no fluxo de retry.

### Endpoints

| Método e rota | O que faz | Respostas |
|---|---|---|
| `POST /api/v1/notifications` | Cria e enfileira | 202, 404 template inexistente, 422 dados inválidos |
| `GET /api/v1/notifications/{id}` | Estado completo | 200, 404 |
| `POST /api/v1/notifications/{id}/cancel` | Cancela uma notificação `queued` | 200, 404, 409 |
| `POST /api/v1/notifications/{id}/retry` | Reenvia uma notificação `failed` com tentativas sobrando | 202, 404, 409 |
| `POST /api/v1/templates` | Cria template (valida a sintaxe Jinja2) | 201, 409 nome repetido, 422 |
| `GET /api/v1/templates`, `GET /api/v1/templates/{id}` | Lista, consulta | 200, 404 |
| `PUT /api/v1/templates/{id}` | Atualiza (o canal não muda) | 200, 404, 409, 422 |
| `DELETE /api/v1/templates/{id}` | Remove | 204, 404 |
| `GET /health` | Verifica Postgres e RabbitMQ | 200, ou 503 com o que caiu |

A consulta de status não devolve o email do destinatário, de propósito.

## Configuração

Todas as variáveis estão em `.env.example`. As principais:

| Variável | Para quê |
|---|---|
| `QUEUE_BACKEND` | `rabbitmq` (padrão) ou `memory`, que roda a API sem broker mas sem nenhum worker entregando |
| `MAX_RETRY_ATTEMPTS` | Tentativas por notificação, contando a primeira (padrão 3) |
| `RETRY_INITIAL_DELAY`, `RETRY_BACKOFF_BASE` | Espera = `INITIAL_DELAY * BASE ** (tentativa - 1)`: 1 s, 2 s, 4 s... |
| `SMTP_*` | Servidor de email. `SMTP_START_TLS=true` para provedores reais na porta 587 |
| `WEBHOOK_TIMEOUT_SECONDS` | Tempo limite de cada chamada de webhook |
| `SQL_ECHO` | Mostra o SQL no log |

## Testes

```bash
docker compose up -d
python -m alembic upgrade head
python -m pytest -q
```

A suíte tem 155 testes e cobre a regra de negócio, a API, o Unit of Work contra o Postgres, a topologia do RabbitMQ (incluindo a espera do retry e a DLQ), o `EmailProvider` falando SMTP com um servidor local e o ciclo completo API, fila, worker, retry e DLQ.

Sem Docker, rodam só os testes que não precisam de infraestrutura: `python -m pytest tests/application tests/api tests/infrastructure -q`. Os testes de RabbitMQ são pulados se o broker não responde, e os de banco falham sem o Postgres.
