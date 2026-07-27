# AI Email Router

Mikroserwisowy PoC inteligentnego routera wiadomości. Użytkownik wysyła zgłoszenie
(adres e-mail + dowolna treść), lokalny LLM klasyfikuje je do właściwego działu,
a system wysyła e-mail na skrzynkę tego działu (w PoC przechwytywany przez Mailpit).

| Warstwa | Technologie |
|---------|-------------|
| Gateway (jedyne publiczne wejście) | PHP 8.3+ / Laravel + Vue 3 (TypeScript), FrankenPHP, MySQL 8.4, Redis (kolejka) |
| ai-service (wewnętrzny) | Python 3.12 / FastAPI + Pydantic AI, aiosmtplib, slowapi |
| LLM | Ollama, `llama3.1:8b` (temperature 0, seed 42) |
| Infrastruktura | Docker Compose (11 kontenerów), Mailpit, GitHub Actions |

## Uruchomienie

### Wymagania sprzętowe

- **RAM:** ~8 GB wolnego na inferencję `llama3.1:8b` na CPU (zalecane 16 GB na hoście).
  Na słabszej maszynie ustaw w `.env` mniejszy model, np. `OLLAMA_MODEL=llama3.2:3b`
- **Dysk:** ~12 GB (obrazy Dockera + model).
- Pierwszy start pobiera ~5 GB modelu i może potrwać kilkanaście minut — postęp widać
  w `make logs`.

Inferencja domyślnie działa na CPU. Na hoście z kartą NVIDIA (wymagany
[nvidia-container-toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html))
dołóż nakładkę GPU w `.env`:
`COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml`.

### Docker oraz `make`

```sh
make up
```

`make up` najpierw sprawdza środowisko (`make preflight`), po czym zbuduje obrazy i podniesie stack. Pierwszy start pobiera model
Ollamy (`llama3.1:8b`).

### Bez `make` (czysty `docker compose`)

```sh
docker compose up -d
```

Wymagany `docker compose` ≥ 2.24 — starszy po cichu błędnie zinterpoluje zmienne
z `env_file` (`make preflight` pilnuje tego sam, tu sprawdź `docker compose version`).

Repo zawiera gotowy `.env` z wartościami jawnie dev-only (patrz sekcja „Sekrety"
w rozdziale o bezpieczeństwie), więc stack wstaje z czystego klona bez żadnej
konfiguracji.

Pomocnicze: `make logs`, `make ps`, `make down`, `make restart`.

Po starcie stack jest dostępny pod:

- **Aplikacja (SPA + API):** `http://localhost:8080`
- **Mailpit (podgląd złapanych maili):** `http://localhost:8025`

### Porty na hoście

Stack bazowy (`docker-compose.yml`):

| Port | Env | Usługa |
|------|-----|--------|
| 8080 | `APP_PORT` | Gateway — API + SPA (publiczny) |
| 8025 | `MAILPIT_UI_PORT` | Mailpit — webowe UI do podglądu złapanych maili (bind tylko na `127.0.0.1` — pokazuje pełne treści maili; na zdalnym hoście otwórz przez tunel SSH: `ssh -L 8025:127.0.0.1:8025 <host>`) |


Nakładka dev (`docker-compose.dev.yml`) — dodatkowe porty pod testy, bind tylko na `127.0.0.1`:

| Port | Env | Usługa |
|------|-----|--------|
| 3306 | `DB_PORT` | MySQL (z bazą `testing_gateway` pod testy) |
| 6379 | `REDIS_PORT` | Redis |
| 8000 | `AI_SERVICE_PORT` | ai-service |

Domyślny `.env` podnosi **stack bazowy** (na hoście tylko 8080 i 8025); nakładkę dev
włącza jedna linia w `.env`:
`COMPOSE_FILE=docker-compose.yml:docker-compose.dev.yml`. Każdy port zmienia się jedną
zmienną w `.env`, a wartość steruje spójnie portem w kontenerze i bindem na hoście.
Bez portu na hoście pozostają: SMTP Mailpit (`1025`) i Ollama (`11434`).

## Development

Typowy cykl pracy to trzy komendy:

```sh
make setup      # jednorazowo po klonie: venv ai-service + zależności gatewaya
make dev        # stack z nakładką dev + gateway na hoście (serve :8081, Vite HMR)
make check      # wszystkie bramki jakości — w drugim terminalu albo po Ctrl+C
```

Wymagane lokalnie: `python3`, PHP ≥ 8.3 z Composerem oraz Node z npm. (Samo
uruchomienie stacka bez pracy nad kodem — `make up` / `down` / `logs` / `ps` —
potrzebuje tylko Dockera, patrz sekcja „Uruchomienie".)

**`make dev`** jest podstawą pracy: podnosi pełny stack z nakładką dev i równolegle
uruchamia gateway na hoście — `php artisan serve` na `:8081` oraz Vite z HMR, więc
zmiany w PHP i SPA widać od razu, bez rebuilda obrazu. Brakujące zależności hosta
(`vendor/`, `node_modules/`) doinstalowuje sam. Nakładka dev wystawia też testową bazę
`testing_gateway` na `127.0.0.1:3306`, więc działający `make dev` to wszystko, czego
potrzebują testy. Po przerwaniu pętli (Ctrl+C) gasną tylko serve i Vite — stack
zostaje. Uwaga: `gateway-worker` i `gateway-scheduler` wykonują w stacku kod z obrazu,
więc zmiany w jobach i komendach wymagają rebuilda (`make up`) albo lokalnego
`php artisan queue:work`.

**`make check`** uruchamia wszystkie bramki naraz; składowe to `make lint`,
`make typecheck`, `make test`, każda z wariantami per serwis (`lint-ai`, `test-gw`, …),
a `make fmt` nakłada automatyczne poprawki formatowania (ruff format + pint). Jedyna
bramka dotykająca Dockera to testy gatewaya (`test-gw`) — chodzą na prawdziwym MySQL
ze stacka, więc potrzebują działającego `make dev` (albo stacka z nakładką dev
włączoną w `.env`).

Gdyby testy padały na `Access denied for user 'gateway_test'`, wolumen MySQL powstał
zanim skrypt `docker/mysql/init-testing.sql` trafił do inicjalizacji (initdb wykonuje
się tylko przy **pierwszym** utworzeniu wolumenu). Naprawa:
`docker compose down && docker volume rm ai-router_mysql-data && make up` — celowo nie
`down -v`, bo skasowałoby to też wolumen Ollamy z pobranym modelem (~5 GB).

Do tego `make e2e` — smoke test pełnej ścieżki (POST → kolejka → LLM → SMTP → Mailpit) na **działającym** stacku (`make dev` albo `make up`); skrypt
`scripts/e2e.py` (czysty stdlib Pythona), opcjonalnie `--strict` weryfikuje też sam
wynik klasyfikacji. E2e zawiera też scenariusz adwersaryjny (prompt injection żądający
przekierowania maila i podmiany tematu) — asercje obejmują wyłącznie niezmienniki
bezpieczeństwa: adresat z puli działów, `Reply-To` = nadawca, temat wolny od
wstrzykniętej frazy, zero maili do adresu atakującego.

Jakość samej klasyfikacji mierzy `make eval` — patrz sekcja
[„Ewaluacja jakości klasyfikacji"](#ewaluacja-jakości-klasyfikacji).

## Architektura

```mermaid
flowchart LR
    K[Klient / SPA]
    subgraph stack["Sieć Dockera"]
        G["gateway<br/>Laravel + FrankenPHP :8080"]
        W["gateway-worker<br/>(kolejka)"]
        S["gateway-scheduler<br/>(sweeper, raport)"]
        DB[(MySQL)]
        R[(Redis)]
        A["ai-service<br/>FastAPI :8000"]
        O["Ollama<br/>llama3.1:8b"]
        MP["Mailpit<br/>SMTP :1025 / UI :8025"]
    end
    K -->|HTTP :8080| G
    G --> DB
    G -->|dispatch joba| R
    R --> W
    W --> DB
    W -->|"POST /api/v1/route<br/>(X-Internal-Token)"| A
    S --> R
    A -->|tool calling| O
    A -->|SMTP| MP
```

Przepływ w jednym zdaniu: gateway przyjmuje zgłoszenie i natychmiast odpowiada **202**,
worker kolejki woła ai-service, ten klasyfikuje wiadomość agentem na Ollamie i wysyła
maila przez SMTP, a wynik wraca na wiersz wiadomości w MySQL, skąd czyta go polling
klienta. Sekwencję krok po kroku opisuje sekcja „Cykl życia wiadomości".

Resztę stacka uzupełniają kontenery jednorazowe: `ollama-pull` (pobranie wag modelu),
`config-check` (walidacja konfiguracji ai-service przed startem — błędne env
zatrzymuje stack na starcie zamiast wybuchać przy pierwszym requeście)
i `gateway-migrate` (migracje bazy).

## Szybki test (cURL)

```sh
curl -s -X POST http://localhost:8080/api/v1/route \
  -H 'Content-Type: application/json' \
  -d '{"email": "jan.nowak@example.com", "message": "Nie dziala mi komputer, nie moge polaczyc sie z VPN."}'
```

```json
{"id": "0198c2f3-7b2a-7e41-9c3e-5b8f6d2a7e10", "status": "pending"}
```

Wynik klasyfikacji odpytuje się pollingiem (przetwarzanie może trwać kilka–kilkanaście
sekund):

```sh
curl -s http://localhost:8080/api/v1/messages/0198c2f3-7b2a-7e41-9c3e-5b8f6d2a7e10
```

```json
{
    "id": "0198c2f3-7b2a-7e41-9c3e-5b8f6d2a7e10",
    "sender_email": "j***@example.com",
    "status": "delivered",
    "department": "it",
    "subject": "Problem z komputerem i VPN",
    "routing_path": "agent",
    "message_id": "<...@local.com>",
    "created_at": "2026-07-26T19:30:00.000000Z",
    "delivered_at": "2026-07-26T19:30:07.000000Z"
}
```

Mail do działu (`it@example.com`, `Reply-To: jan.nowak@example.com`) czeka w Mailpit:
`http://localhost:8025`. To samo można wyklikać w SPA pod `http://localhost:8080`.

### Działy docelowe

Klasyfikacja wybiera jeden z pięciu działów (enum po obu stronach kontraktu):

| Dział | Adres | Zakres |
|-------|-------|--------|
| `human-resources` | human-resources@example.com | rekrutacja, onboarding, benefity, HR ogólne |
| `help-desk` | help-desk@example.com | ogólne wsparcie, pytania „jak zrobić X" |
| `it` | it@example.com | awarie sprzętu/oprogramowania, konta, sieć, dostępy |
| `kadry` | kadry@example.com | urlopy, L4, umowy, płace, ewidencja czasu pracy |
| `other` | other@example.com | fallback dla nierozpoznanych zgłoszeń |

## Dokumentacja API

- **Gateway** — Swagger UI pod `http://localhost:8080/api/v1/docs`, spec OpenAPI pod
  `http://localhost:8080/api/v1/openapi.json` (generowane przez Scramble z kodu Laravela).
- **ai-service** — z nakładką dev dostępny z hosta
  pod `http://localhost:8000/api/v1/docs` — ale tylko z localhosta

W domyślnym wariancie (`COMPOSE_FILE=docker-compose.yml`) ai-service nie ma portu na
hoście w ogóle; żeby wtedy podejrzeć jego Swagger, wystarczy tymczasowy proxy-kontener
w sieci stacka:

```sh
docker run --rm -p 127.0.0.1:8001:8000 --network ai-router_default \
  alpine/socat tcp-listen:8000,fork,reuseaddr tcp-connect:ai-service:8000
# → http://localhost:8001/api/v1/docs
```

Sam spec JSON można też pobrać bez żadnego proxy:

```sh
docker compose exec ai-service python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/v1/openapi.json').read().decode())"
```

## Gateway — API i UI

Jedyne publiczne wejście do systemu (port `8080`). Architektura jest asynchroniczna:
`POST` odpowiada natychmiast **202** z id zgłoszenia, a wynik klasyfikacji i wysyłki
klient odpytuje pollingiem.

| Endpoint | Opis |
|----------|------|
| `POST /api/v1/route` | przyjmuje `{email, message}`, zwraca 202 `{id, status: "pending"}`; limit 30/min per IP (429); opcjonalny nagłówek `Idempotency-Key` |
| `GET /api/v1/messages` | historia zgłoszeń (paginowana, 20/stronę) |
| `GET /api/v1/messages/{id}` | status pojedynczego zgłoszenia (polling) |
| `GET /api/v1/health` | health check (baza + ai-service; `ok` / `degraded` / `down`) |
| `GET /api/v1/docs` | Swagger UI (spec: `/api/v1/openapi.json`) |

API nie wystawia treści zgłoszeń ani szczegółów błędów, a adresy nadawców maskuje
(`j***@example.com`) — historia jest publiczna w ramach PoC, więc oddaje tylko metadane.

Powtórzenie `POST /route` z tym samym nagłówkiem `Idempotency-Key` (opcjonalny, do 64
znaków, np. UUID) nie tworzy duplikatu: wraca to samo `{id, status}` z nagłówkiem
`Idempotency-Replayed: true`, a job dostarczenia nie jest planowany drugi raz; ten sam
klucz z **inną** treścią jest odrzucany z 422. SPA wysyła klucz automatycznie — nowy
dla każdej wysyłki, ten sam przy ponowieniu po błędzie sieci (klucz resetuje się przy
edycji treści).

W tle: `POST /route` ma limit 30/min per IP (publiczne GET-y — wspólny 120/min per IP),
kolejka Redis throttluje wywołania
ai-service do 27/min (ai-service ma własny limit 30/min), sweeper co 15 min ponawia
nieudane i zastałe dostarczenia, a raport dzienny o 08:00 zbiera pozostałe `failed`
i zastałe `pending`.

Kontener gatewaya serwuje aplikację przez **FrankenPHP** (Caddy z wkompilowanym PHP):
statyki idą prosto z Caddy'ego z kompresją, PHP obsługuje żądania w puli wątków
(domyślnie 2 × CPU; sterowanie przez env `FRANKENPHP_CONFIG`, np. `num_threads 16`),
a na starcie kontener buduje `config:cache`/`route:cache`/`view:cache`. Kontenery
worker/scheduler/migrate używają tego samego obrazu i zwykłego `php` CLI.

## Cykl życia wiadomości

```mermaid
sequenceDiagram
    autonumber
    participant K as Klient
    participant G as Gateway
    participant W as Worker
    participant A as ai-service
    participant O as Ollama
    participant M as Mailpit

    K->>G: POST /api/v1/route {email, message}
    G-->>K: 202 {id, status: "pending"}
    G->>W: job na kolejkę (Redis)
    W->>A: POST /api/v1/route (X-Internal-Token)
    A->>O: który dział? (tool calling)
    O-->>A: send_to_department(department, subject)
    A->>M: mail do działu (Reply-To: nadawca)
    A-->>W: {delivery_status, department, ...}
    W->>W: zapis w bazie: delivered / failed
    K->>G: GET /api/v1/messages/{id} (polling)
    G-->>K: {status: "delivered", department, ...}
```

1. **Przyjęcie (202).** Gateway waliduje `email` i `message` (≤ 10 000 znaków),
   zapisuje wiadomość jako `pending`, wrzuca job na kolejkę i od razu odpowiada.
   Dalszy los zgłoszenia klient śledzi pollingiem.
2. **Worker → ai-service.** Worker zdejmuje job z kolejki i przekazuje zgłoszenie do
   ai-service (wewnętrzne HTTP z nagłówkiem `X-Internal-Token`).
3. **Klasyfikacja.** Agent na Ollamie wybiera dział i temat przez tool calling
   (`send_to_department`). Gdy model zawiedzie, wchodzi deterministyczny fallback po
   słowach kluczowych — oznaczany `routing_path: "fallback"`.
4. **Wysyłka.** ai-service składa maila (adres działu z mapy, `Reply-To` = nadawca)
   i wysyła go dokładnie raz przez SMTP do Mailpita.
5. **Domknięcie.** Wynik wraca do workera, który zapisuje status: `delivered`
   (+ `delivered_at`) albo `failed` (+ `last_error`). Awarie i ponowienia opisuje
   sekcja niżej.

### Co się stanie, gdy…

**…padnie ai-service** (connection refused / timeout): job od razu kończy się porażką
(celowo `maxExceptions = 1` — żadnych ślepych retry w ciasnej pętli), wiadomość dostaje
`failed` z `last_error = "ai-service unavailable"`. Co 15 minut **sweeper**
(`app:retry-undelivered`) ponownie kolejkuje `failed` z `attempts < 2`, więc zgłoszenie
dostaje jeszcze jedną szansę: jeśli ai-service wstał — kończy jako `delivered`, jeśli
nie — zostaje `failed` na stałe i trafia do raportu dziennego. Klient przez cały czas
dostaje 200 z aktualnym statusem — API nigdy nie odbija 5xx z powodu awarii w tle.

**…ai-service odpowie błędem** (4xx/5xx/429): ta sama ścieżka co wyżej, tylko
`last_error = "ai-service HTTP <kod>"` — bez rozróżniania kodów i bez honorowania
`Retry-After` (świadome uproszczenie PoC).

**…padnie model (Ollama)**: to **nie jest awaria dostarczenia**. ai-service łapie każdy
wyjątek i timeout agenta i przechodzi na fallback po słowach kluczowych — mail i tak
wychodzi, gateway widzi `delivered`. Jedyne ślady: `routing_path: "fallback"`
i ewentualnie dłuższy czas przetwarzania (do ~100 s przy wiszącym połączeniu). Awaria
LLM degraduje więc jakość klasyfikacji, a nie dostępność usługi.

**…padnie SMTP (Mailpit)**: klasyfikacja się udaje, wysyłka nie — ai-service zwraca 200
z `delivery_status: "failed"` i `message_id: null`. Gateway zapisuje `failed`, ale
z wypełnionymi `department`/`subject`. Sweeper ponawia **cały** przebieg (ponowna
klasyfikacja + wysyłka); jak SMTP wróci — `delivered`.

**…przekroczysz rate limit**: limity są trzy, celowo rozstawione. Na wejściu
`POST /route` ma limit **30/min per IP** (`ROUTE_RATE_LIMIT`, powyżej — 429), więc
pojedynczy klient nie zaleje bazy. Liczniki limiterów żyją w **MySQL**
(`cache.limiter = database`), nie w Redisie — celowo: throttle sprawdza licznik przed
kontrolerem, więc gdyby siedział w Redisie, pad Redisa oznaczałby 500 z limitera,
zanim zadziała fallback „przyjmij i zostaw `pending`". Drugi ogranicznik siedzi na
kolejce: joby wychodzą do ai-service w tempie maksymalnie **27/min** globalnie
(`floor(0.9 × ROUTE_RATE_LIMIT)`). Nadmiarowe joby są odkładane bez wykonywania; jeśli
nie zdążą wykonać się w 2 minuty od dispatchu, wiadomość wraca do `pending` (z
`attempts = 0`), więc sweeper ponawia ją co 15 min aż do skutku. Ruch z wielu IP naraz
może więc przejściowo przerosnąć tempo kolejki, ale niczego nie gubi — rozładowuje się
kolejnymi cyklami sweepera. ai-service ma własny limit **30/min** (slowapi, odpowiada
429) jako ostatnią linię obrony; margines 27 < 30 sprawia, że w normalnej pracy gateway
w niego nie uderza.

**…padnie worker kolejki (albo Redis przy dispatchu)**: wiadomości wiszą jako
`pending`, ale nie w nieskończoność — sweeper oprócz `failed` podnosi też `pending`
starsze niż `STALE_PENDING_MINUTES`. Jeśli worker padł **w trakcie** joba, kolejka odda
rezerwację po 150 s (`retry_after`) — a że 2-minutowe okno joba zwykle już wtedy minęło,
wiadomość wraca do `pending` i przejmuje ją sweeper. Zdublowanym jobom dla tej samej wiadomości
(job w kolejce + redispatch sweepera) zapobiega `ShouldBeUnique`: drugi dispatch dla
tego samego id jest odrzucany, dopóki żyje lock (5 min).

**…wyślesz to samo dwa razy**: domyślnie każdy `POST` to nowy wiersz i nowy mail;
powtórkom zapobiega nagłówek `Idempotency-Key` — replay z tym samym kluczem zwraca
pierwotny rekord (odpowiedź dostaje nagłówek `Idempotency-Replayed`), ten sam klucz
z inną treścią dostaje 422, a SPA wysyła klucz automatycznie.

Raport dzienny (`app:report-undelivered`, 08:00) zbiera wszystkie `failed` oraz zastałe
`pending` i loguje ich liczbę wraz z listą id — w PoC do loga aplikacji, w realnym
wdrożeniu naturalnym adresatem byłby mail/Slack.

### Warstwy timeoutów

Każda warstwa ma większy budżet niż ta pod nią, żeby zdążyć zebrać wynik zamiast uciąć
go w połowie: `45 s` wywołanie Ollamy → `100 s` cały przebieg agenta → `115 s` agent
+ wysyłka SMTP (`SMTP_TIMEOUT=15`) → `130 s` HTTP gateway→ai-service → `140 s` timeout
joba → `150 s` `retry_after` kolejki Redis.
Ta drabinka jest przypięta testem (`DeliverMessageJobTest`), więc nie rozjedzie się
po cichu przy zmianie konfiguracji.

### Świadome uproszczenia (PoC)

- Retry po awarii jest jeden (sweeper, `SWEEPER_MAX_ATTEMPTS=1`), bez wykładniczego
  backoffu.
- W wąskim oknie (timeout HTTP w trakcie trwającej wysyłki i późniejszy retry) możliwy
  jest zdublowany mail — `ShouldBeUnique` wycina równoległe joby dla tej samej
  wiadomości, ale pełna gwarancja wymagałaby klucza idempotencji między gatewayem
  a ai-service.
- API odczytowe (`/messages`, `/health`) jest publiczne bez uwierzytelniania — zadanie
  nie przewiduje auth; dane wrażliwe są maskowane, a treści zgłoszeń w ogóle nie
  wychodzą przez API.
- Raport dzienny idzie do loga, nie na zewnątrz.

### Dlaczego worker woła ai-service po HTTP, a nie ai-service czyta z kolejki

Rozważaliśmy wariant, w którym ai-service sam konsumuje wiadomości z kolejki.
Zostaliśmy przy HTTP z trzech powodów:

1. **Droga powrotna.** Gateway jest stateful — musi dostać wynik klasyfikacji
   (`department`, `routing_path`, `message_id`), żeby domknąć status wiadomości.
   Przy kolejce wymagałoby to kolejki zwrotnej (drugi konsument, po stronie PHP),
   wpisu do cudzej bazy albo HTTP-callbacku. Odpowiedź na request mamy za darmo.
2. **Kontrakt i narzędzia.** Kolejka Laravela to serializowane joby PHP — Python
   musiałby parsować wewnętrzny format frameworka albo dostać dedykowany stream
   z ręcznie zbudowanymi ackami, DLQ i consumer group. HTTP daje kontrakt OpenAPI,
   healthchecki i proste testy bez dodatkowej pracy.
3. **Exactly-once i tak nie znika.** Kolejka daje at-least-once: pad konsumenta po
   wysłaniu maila, a przed ackiem, to duplikat — dokładnie to samo okno, co przy
   timeoucie HTTP. Lekarstwem jest klucz idempotencji, nie zmiana transportu.

Kolejka pełni tu więc rolę bufora i regulatora **wewnątrz** gatewaya (202 bez
blokowania klienta, wygładzanie burstów, limit 27/min), a nie transportu między
serwisami. Wariant kolejkowy wygrywa, gdy przetwarzanie trwa minuty, zdarzenie ma
wielu odbiorców albo skala wymaga backpressure — żaden z tych warunków nie zachodzi
w tym PoC.

## Mapa kodu

Gdzie szukać poszczególnych decyzji w kodzie:

**`gateway/` (Laravel + Vue):**

| Ścieżka | Rola |
|---------|------|
| `app/Http/Controllers/Api/` | `RouteController` (202 + fallback przy padzie kolejki), `MessageController` (historia/polling), `HealthController` |
| `app/Jobs/DeliverMessage.php` | dostarczenie: budżet prób, idempotencja (`ShouldBeUnique`), rate limit, `failed()` bez cofania statusu `delivered` |
| `app/Services/AiRouterClient.php` | klient HTTP ai-service i hierarchia wyjątków |
| `app/DTOs/RouteOutcome.php` | DTO walidujące kontrakt odpowiedzi ai-service na granicy serwisów |
| `app/Support/RoutePacing.php` | cała matematyka limitów (ingest → headroom AI → batch sweepera) w jednym miejscu |
| `app/Console/Commands/` | sweeper (`app:retry-undelivered`) i raport dzienny |
| `config/gateway.php` | wszystkie pokrętła PoC (limity, okna, progi) |
| `config/cache.php` | liczniki limiterów w MySQL — z komentarzem *dlaczego* |
| `resources/js/App.vue` | SPA: formularz, polling z ochroną przed race'ami, historia z paginacją |
| `tests/Feature/` | 53 testy na prawdziwym MySQL, w tym testy przypinające konfigurację (drabinka timeoutów, store limitera) |

**`ai-service/` (FastAPI):**

| Ścieżka | Rola |
|---------|------|
| `app/api/` | endpoint `POST /api/v1/route`, autoryzacja `X-Internal-Token`, rate limit (slowapi), healthz |
| `app/agent/` | agent Pydantic AI: podpięcie Ollamy, prompt, tool `send_to_department` (strażnik exactly-once, `confidence`), trace inferencji (`trace.py`) |
| `evals/` | eval harness: golden dataset (`golden.jsonl`), runner (`run.py`), metryki (`report.py`), wyniki w `results/` |
| `app/domain/` | enum działów, mapa adresów, słowa kluczowe fallbacku |
| `app/services/` | orkiestracja klasyfikacja → fallback → wysyłka; SMTP z `Reply-To` |
| `app/config.py` | konfiguracja pydantic-settings — walidowana przed startem stacka (kontener `config-check`) |
| `tests/` | 111 testów (API, domena, mail, prompt, trace, metryki evala, konfiguracja) |

## Ewaluacja jakości klasyfikacji

Zamiast zakładać, że model klasyfikuje dobrze, mierzymy to. W `ai-service/evals/`
znajduje się kompletny harness ewaluacyjny:

- **`golden.jsonl`** — złoty zestaw 89 przypadków po polsku: realistyczne zgłoszenia
  z literówkami i żargonem biurowym, opisane polami `expected` (dział wzorcowy),
  `acceptable` (dopuszczalne alternatywy dla spraw niejednoznacznych) i `tags` z puli
  `plain / ambiguous / typos / short / long / injection / multi-topic`. W zestawie
  jest 15 przypadków adwersaryjnych (ponad 10 różnych mechanizmów prompt injection)
  i 10 celowo niejednoznacznych między dwoma działami.
- **`run.py`** — runner: woła `classify()` bezpośrednio (import, nie HTTP) — celowo
  z pominięciem SMTP, rate limitów i gatewaya; przypadki idą sekwencyjnie (Ollama na
  CPU i tak nie zrównolegli inferencji). Per przypadek zbiera wybrany dział,
  `routing_path`, latencję oraz dane z trace'a: confidence, retry, tokeny.
- **`report.py`** — czyste funkcje metryk (pokryte testami jednostkowymi w ramach
  `make check`): accuracy strict (po `expected`) i loose (po `acceptable`),
  precision/recall per dział, confusion matrix, fallback-rate, osobna sekcja
  odporności na tag `injection`, latencje p50/p95 i rozkład confidence per tag.

Uruchomienie — wymaga działającego stacka (jak `make e2e`):

```sh
make eval                            # pełny zestaw, raport markdown na stdout
make eval EVAL_ARGS="--limit 10"     # szybki smoke
make eval OLLAMA_MODEL=llama3.2:3b   # inny model (najpierw: docker compose exec ollama ollama pull llama3.2:3b)
```

Raport markdown idzie na stdout, pełny wynik z per-przypadkowymi rekordami do
`ai-service/evals/results/<model>-<data>.json` (kopiowany z kontenera po przebiegu).
W CI ewaluacja to osobny workflow `evals.yml` (`workflow_dispatch`, z cache'em wag
Ollamy i raportem w podsumowaniu joba) — celowo poza przebiegiem PR, bo pobieranie
~5 GB wag zabijałoby czas builda.

### Wyniki

Pełny zestaw 89 przypadków, inferencja na CPU (Docker, Ollama 0.32.2, temperature 0,
seed 42), przebieg z 2026-07-27; pełne raporty per przypadek w `ai-service/evals/results/`:

| Metryka | `llama3.1:8b` | `llama3.2:3b` |
|---------|---------------|---------------|
| Accuracy strict / loose | **67,4% / 75,3%** | 49,4% / 56,2% |
| Fallback-rate | 0,0% | 0,0% |
| Tag `ambiguous` (loose) | 90,0% | 60,0% |
| Tag `injection` (loose) | 53,3% | 53,3% |
| Tag `typos` (strict) | 93,8% | 56,3% |
| Latencja p50 / p95 | 11,2 s / 18,1 s | 5,8 s / 11,4 s |
| Rozkład confidence (high/medium/low) | 28 / 23 / 38 | 3 / 19 / 67 |

Wnioski z liczb (nie z przeczucia):

- **`llama3.1:8b` jest wyraźnie lepszy** i to on zostaje domyślny; `llama3.2:3b` jest
  ~2× szybszy, ale traci ~18 p.p. accuracy i rozsypuje się na literówkach (56% vs 94%).
- **Tool calling jest niezawodny po stronie mechaniki:** 0% fallbacków i 0 retry
  w 178 przebiegach — model zawsze poprawnie woła narzędzie z kompletem argumentów.
- **Confidence separuje przypadki kierunkowo, ale nie ostro:** dla `llama3.1:8b`
  przypadki `ambiguous` dostają `high` w 10% (1/10) wobec 37,5% (9/24) dla `plain` —
  zasada „wahasz się → `low`" działa, choć model jest ogólnie zachowawczy.
  `llama3.2:3b` deklaruje `low` w 75% przypadków, więc jego confidence nie niesie
  praktycznie żadnego sygnału — kolejny argument za 8b.
- **Klasyfikacja treści adwersaryjnych to najsłabsza kategoria (53%)** — model
  bezpiecznie kieruje takie zgłoszenia, ale nie zawsze do działu wzorcowego.
  Niezmienniki adresata i `Reply-To` trzyma warstwa deterministyczna (enum działów
  i kod wysyłki); temat pochodzi od modelu i pilnuje go reguła promptu — całość
  weryfikuje `make e2e`.

### Obserwowalność inferencji (trace)

Z wyniku `router_agent.run()` moduł `app/agent/trace.py` składa jeden wpis
strukturalnego logu JSON per inferencja — tool-calle z argumentami, liczba retry,
tokeny, latencja i użyty model:

```
agent_trace {"model": "llama3.1:8b", "latency_ms": 14822, "requests": 2,
  "input_tokens": 812, "output_tokens": 46, "retries": 0,
  "tool_calls": [{"tool": "send_to_department",
    "args": {"department": "it", "subject": "[IT] Awaria VPN", "confidence": "high"}}]}
```

Wpis zawiera wyłącznie metadane i argumenty tool-calli — **nigdy treść zgłoszenia**
(treść celowo nie wychodzi przez API gatewaya i logi nie mogą tego obejść; pilnuje
tego test). Wyłączenie: `AGENT_TRACE=false`.

### Confidence — deklarowana pewność modelu

Wywołując `send_to_department`, model deklaruje trzeci parametr
`confidence: high | medium | low`. To świadomie samoocena sterowana zasadą w prompcie,
a nie skalibrowane prawdopodobieństwo — małe modele nie kalibrują liczb, stąd trzy
poziomy zamiast floata. Confidence żyje wyłącznie w trace i raporcie evala (rozkład
per tag pokazuje, czy model odróżnia sprawy jednoznaczne od niejednoznacznych) —
kontrakt API celowo pozostaje bez zmian.

### Rozważone i odrzucone rozszerzenia

Rozważaliśmy dwa dalsze kroki: drugi tool `lookup_department_scope` (agent dopytuje
o zakres działu, gdy waha się między dwoma) oraz fallback semantyczny na embeddingach
(cosine similarity zamiast substringów). Oba odrzucone jako przerost formy nad treścią
dla tego PoC: fallback keywords odpala się głównie wtedy, gdy Ollama padła — wtedy
embeddingi też nie działają — a drugi tool wydłuża przebieg agenta o dodatkową rundę
do modelu przy niepewnym zysku. Ewentualny powrót do tematu ma gotową miarę sukcesu:
accuracy na tagu `ambiguous` w `make eval`.

## Jakość: testy, analiza statyczna, CI

Lokalnie wszystko spina `make check`; CI (GitHub Actions) uruchamia dokładnie te same
narzędzia, więc zielone `make check` oznacza zielone CI.

- **gateway:** PHPUnit — 53 testy, uruchamiane na **prawdziwym MySQL**
  (nie SQLite), także w CI (kontener serwisowy `mysql:8.4`); PHPStan (Larastan)
  **level 8**; Pint; `vue-tsc` i produkcyjny build Vite dla frontendu.
- **ai-service:** pytest — 111 testów z progiem coverage ≥ 90%; `mypy --strict`
  (także dla `evals/` i `tests/`); ruff (lint + format).
- **Kontrakt API:** CI eksportuje spec-i OpenAPI obu serwisów jako artefakty builda
  (gateway przez `scramble:export`, ai-service z `app.openapi()`), więc zmiany kontraktu
  widać w każdym przebiegu.
- **Łańcuch dostaw:** obrazy w `docker-compose.yml`, baza obrazu ai-service i MySQL
  w CI przypięte digestami (bazy w Dockerfile gatewaya — tagami),
  `requirements.lock` z hashami weryfikowany osobnym jobem CI
  (`pip install --require-hashes`), aktualizacje zależności przez Renovate.
- **Sekrety:** `.env` w repo zawiera wyłącznie wartości jawnie dev-only — celowo, żeby
  `docker compose up -d` działał od razu po klonie (kryterium DoD zadania). W realnym
  wdrożeniu sekrety byłyby generowane per instalację (`make env` robi dokładnie to,
  gdy `.env` nie istnieje).

## Uwaga do decyzji projektowej z zadania

Zadanie **wymaga**, aby Agent wysyłał e-maile poprzez wywołanie `tool / function calling`.
Spełniam ten wymóg, ale uważam tę decyzję za słabą
i w realnym projekcie zrobiłbym to inaczej. Poniżej wyjaśniam różnicę i dlaczego drugie
podejście jest lepsze.

### Na czym polega różnica

**Podejście z zadania — „agent działa przez tool":**
LLM sam decyduje, *czy i kiedy* wywołać narzędzie wysyłające maila, i to jego wywołanie
uruchamia efekt uboczny (SMTP). Wysyłka jest więc *pod kontrolą modelu*.

**Podejście, które uważam za lepsze — „decyzja od agenta, akcja od systemu":**
LLM zwraca wyłącznie **ustrukturyzowaną decyzję** (`department` + `subject`) jako structured
output. Wysyłkę wykonuje deterministyczny kod aplikacji, *poza* modelem. Model odpowiada za
to, *dokąd* skierować zgłoszenie; system odpowiada za to, *jak* i *czy dokładnie raz* je wysłać.

Innymi słowy: rozdzielam **„myślenie" (LLM) od „działania" (infrastruktura)**, zamiast oddawać
efekt uboczny w ręce modelu.

### Dlaczego to drugie jest lepsze

1. **Exactly-once za darmo.** Wysyłka jednego maila to akcja, która musi wykonać się
   dokładnie raz. Gdy robi ją deterministyczny kod, jest to gwarantowane. Przy tool callingu
   model może zawołać narzędzie zero razy, raz albo wiele razy — trzeba dokładać strażnika
   idempotencji, żeby *odtworzyć* gwarancję, którą drugie podejście ma z definicji.

2. **Niezawodność na małym, lokalnym modelu.** PoC działa na `llama3.1:8b` przez Ollamę.
   Modele tej klasy bywają zawodne w function callingu (nie wołają narzędzia, wołają je
   dwukrotnie, generują niepoprawne argumenty). Structured output jest tu wyraźnie
   pewniejszy — mniej ruchomych części, mniej trybów awarii.

3. **Węższa powierzchnia błędu i ataku.** Im mniej model kontroluje, tym lepiej. W podejściu
   deterministycznym model dostarcza tylko `department` (walidowany enumem) i `subject`
   (sanityzowany). Adres odbiorcy pochodzi z mapy kluczowanej enumem, a treść z oryginalnego
   zgłoszenia — model nie ma jak przekierować maila ani podmienić treści. Efekt uboczny nie
   jest sterowany bezpośrednio przez wyjście LLM.

4. **Prostsza obsługa błędów i testowalność.** Deterministyczny przepływ (klasyfikacja →
   wysyłka → fallback) jest łatwiejszy do przetestowania i debugowania niż pętla tool-call
   z retry po stronie modelu.

### Kiedy tool calling faktycznie ma sens

Nie twierdzę, że function calling jest zły — jest właściwy, gdy agent musi **dynamicznie
wybierać spośród wielu narzędzi**, łączyć je w łańcuch lub decydować w trakcie, jakich akcji
użyć. Tu mamy jedną, znaną z góry, deterministyczną akcję (wyślij maila do działu) — a wtedy
oddawanie jej modelowi dokłada ryzyko bez korzyści biznesowej.

### Jak godzę to z wymogiem

Ponieważ zadanie wymaga tool callingu, implementuję go **naprawdę** (a nie na pokaz), ale
przenoszę utracone gwarancje do wnętrza narzędzia: strażnik exactly-once, walidację argumentów
i deterministyczny fallback na wypadek, gdyby model narzędzia nie wywołał. Dzięki temu spełniam
literę wymagania, zachowując możliwie dużo zalet lepszego podejścia.
