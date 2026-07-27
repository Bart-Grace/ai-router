<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';

type MessageStatus = 'pending' | 'delivered' | 'failed';

interface MessageRow {
    id: string;
    sender_email: string;
    status: MessageStatus;
    department: string | null;
    subject: string | null;
    routing_path: string | null;
    message_id: string | null;
    created_at: string;
    delivered_at: string | null;
}

interface ValidationErrors {
    email?: string[];
    message?: string[];
}

interface PaginationMeta {
    current_page: number;
    last_page: number;
    total: number;
}

interface Paginated<T> {
    data: T[];
    meta: PaginationMeta;
}

const MAILPIT_URL = window.APP_CONFIG?.mailpitUrl ?? 'http://localhost:8025';
const POLL_INTERVAL_MS = 1000;
const POLL_TIMEOUT_MS = 180_000;

const email = ref('');
const message = ref('');
const fieldErrors = ref<ValidationErrors>({});
const generalError = ref('');
const submitting = ref(false);
const idempotencyKey = ref<string | null>(null);

watch([email, message], () => {
    idempotencyKey.value = null;
});

const current = ref<MessageRow | null>(null);
const pollTimedOut = ref(false);

const history = ref<MessageRow[]>([]);
const historyLoading = ref(false);
const historyError = ref(false);
const historyPage = ref(1);
const historyLastPage = ref(1);

let pollTimer: ReturnType<typeof setTimeout> | null = null;
let pollEpoch = 0;

const isPolling = computed(() => current.value?.status === 'pending' && !pollTimedOut.value);

function statusLabel(status: MessageStatus): string {
    return { pending: 'oczekuje', delivered: 'dostarczono', failed: 'błąd' }[status];
}

function createIdempotencyKey(): string {
    if (typeof crypto.randomUUID === 'function') {
        return crypto.randomUUID();
    }
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function formatDate(value: string): string {
    return new Date(value).toLocaleString('pl-PL');
}

function stopPolling(): void {
    pollEpoch += 1;
    if (pollTimer !== null) {
        clearTimeout(pollTimer);
        pollTimer = null;
    }
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<{ status: number; body: T | null }> {
    const response = await fetch(url, {
        ...init,
        headers: {
            'Content-Type': 'application/json',
            Accept: 'application/json',
            ...init?.headers,
        },
    });
    const body = (await response.json().catch(() => null)) as T | null;
    return { status: response.status, body };
}

async function loadHistory(page = historyPage.value): Promise<void> {
    historyLoading.value = true;
    try {
        const { status, body } = await fetchJson<Paginated<MessageRow>>(`/api/v1/messages?page=${page}`);
        if (status === 200 && body !== null && Array.isArray(body.data)) {
            history.value = body.data;
            historyPage.value = body.meta.current_page;
            historyLastPage.value = body.meta.last_page;
            historyError.value = false;
        } else {
            historyError.value = true;
        }
    } catch {
        historyError.value = true;
    } finally {
        historyLoading.value = false;
    }
}

async function pollStatus(id: string, startedAt: number, epoch: number): Promise<void> {
    let row: MessageRow | null = null;
    try {
        const { status, body } = await fetchJson<MessageRow>(`/api/v1/messages/${id}`);
        if (status === 200 && body !== null) {
            row = body;
        }
    } catch (e) {
        console.debug('status poll failed', e);
    }

    if (epoch !== pollEpoch) {
        return;
    }

    if (row !== null) {
        current.value = row;
        if (row.status !== 'pending') {
            stopPolling();
            void loadHistory();
            return;
        }
    }

    if (Date.now() - startedAt >= POLL_TIMEOUT_MS) {
        pollTimedOut.value = true;
        stopPolling();
        void loadHistory();
        return;
    }

    pollTimer = setTimeout(() => void pollStatus(id, startedAt, epoch), POLL_INTERVAL_MS);
}

async function submit(): Promise<void> {
    if (submitting.value) {
        return;
    }

    fieldErrors.value = {};
    generalError.value = '';
    pollTimedOut.value = false;
    stopPolling();
    current.value = null;
    submitting.value = true;

    try {
        const key = (idempotencyKey.value ??= createIdempotencyKey());
        const { status, body } = await fetchJson<{ id: string; status: MessageStatus; errors?: ValidationErrors }>(
            '/api/v1/route',
            {
                method: 'POST',
                body: JSON.stringify({ email: email.value, message: message.value }),
                headers: { 'Idempotency-Key': key },
            },
        );

        if (status === 202 && body !== null) {
            current.value = {
                id: body.id,
                sender_email: email.value,
                status: 'pending',
                department: null,
                subject: null,
                routing_path: null,
                message_id: null,
                created_at: new Date().toISOString(),
                delivered_at: null,
            };
            message.value = '';
            void loadHistory(1);
            const epoch = pollEpoch;
            pollTimer = setTimeout(() => void pollStatus(body.id, Date.now(), epoch), POLL_INTERVAL_MS);
        } else if (status === 422 && body !== null) {
            const errors = body.errors ?? {};
            fieldErrors.value = errors;
            if (!errors.email && !errors.message) {
                generalError.value = 'Nie udało się przetworzyć żądania — spróbuj ponownie.';
            }
        } else if (status === 429) {
            generalError.value = 'Zbyt wiele żądań — odczekaj chwilę i spróbuj ponownie.';
        } else {
            generalError.value = 'Wystąpił problem po stronie serwera — spróbuj ponownie później.';
        }
    } catch {
        generalError.value = 'Nie udało się połączyć z serwerem — spróbuj ponownie później.';
    } finally {
        submitting.value = false;
    }
}

onMounted(() => void loadHistory());
onUnmounted(stopPolling);
</script>

<template>
    <main class="page">
        <header class="header">
            <h1>AI Email Router</h1>
            <p>Napisz wiadomość — AI sklasyfikuje ją i przekaże do właściwego działu.</p>
        </header>

        <section class="card">
            <form novalidate @submit.prevent="submit">
                <div class="field">
                    <label for="email">Adres e-mail</label>
                    <input
                        id="email"
                        v-model="email"
                        type="email"
                        placeholder="jan.nowak@example.com"
                        :disabled="submitting"
                    />
                    <p v-if="fieldErrors.email" class="error" role="alert">{{ fieldErrors.email[0] }}</p>
                </div>

                <div class="field">
                    <label for="message">Wiadomość</label>
                    <textarea
                        id="message"
                        v-model="message"
                        rows="5"
                        maxlength="10000"
                        placeholder="Opisz swoją sprawę…"
                        :disabled="submitting"
                    ></textarea>
                    <p v-if="fieldErrors.message" class="error" role="alert">{{ fieldErrors.message[0] }}</p>
                </div>

                <button type="submit" :disabled="submitting">
                    {{ submitting ? 'Wysyłanie…' : 'Wyślij' }}
                </button>

                <p v-if="generalError" class="error" role="alert">{{ generalError }}</p>
            </form>
        </section>

        <section v-if="current" class="card" aria-live="polite">
            <h2>Zgłoszenie #{{ current.id }}</h2>
            <p class="status-line">
                <span :class="['badge', `badge--${current.status}`]">{{ statusLabel(current.status) }}</span>
                <span v-if="isPolling" class="muted">przetwarzanie…</span>
                <span v-else-if="pollTimedOut" class="muted">wciąż w kolejce — sprawdź historię później</span>
            </p>

            <dl v-if="current.status === 'delivered'" class="details">
                <div><dt>Dział</dt><dd>{{ current.department ?? '—' }}</dd></div>
                <div><dt>Temat</dt><dd>{{ current.subject ?? '—' }}</dd></div>
                <div><dt>Ścieżka</dt><dd>{{ current.routing_path ?? '—' }}</dd></div>
                <div><dt>Message-ID</dt><dd>{{ current.message_id ?? '—' }}</dd></div>
            </dl>

            <p v-if="current.status === 'delivered'">
                Mail trafił do skrzynki działu —
                <a :href="MAILPIT_URL" target="_blank" rel="noopener">otwórz Mailpit</a>.
            </p>
            <p v-else-if="current.status === 'failed'" class="error">
                Dostarczenie nie powiodło się — wyczerpano limit automatycznych prób.
            </p>
        </section>

        <section class="card">
            <div class="history-header">
                <h2>Historia</h2>
                <button type="button" class="link" :disabled="historyLoading" @click="loadHistory()">
                    Odśwież
                </button>
            </div>

            <p v-if="historyError" class="error" role="alert">Nie udało się załadować historii — spróbuj odświeżyć.</p>

            <p v-else-if="history.length === 0" class="muted">Brak wiadomości.</p>

            <nav v-if="historyLastPage > 1" class="pagination" aria-label="Stronicowanie historii">
                <button
                    type="button"
                    class="link"
                    :disabled="historyLoading || historyPage <= 1"
                    @click="loadHistory(historyPage - 1)"
                >
                    ← Poprzednia
                </button>
                <span class="muted">Strona {{ historyPage }} z {{ historyLastPage }}</span>
                <button
                    type="button"
                    class="link"
                    :disabled="historyLoading || historyPage >= historyLastPage"
                    @click="loadHistory(historyPage + 1)"
                >
                    Następna →
                </button>
            </nav>

            <div v-if="history.length > 0" class="table-wrap">
                <table>
                    <thead>
                        <tr>
                            <th>#</th>
                            <th>Status</th>
                            <th>Dział</th>
                            <th>Nadawca</th>
                            <th>Temat</th>
                            <th>Utworzono</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="row in history" :key="row.id">
                            <td>{{ row.id }}</td>
                            <td><span :class="['badge', `badge--${row.status}`]">{{ statusLabel(row.status) }}</span></td>
                            <td>{{ row.department ?? '—' }}</td>
                            <td>{{ row.sender_email }}</td>
                            <td>{{ row.subject ?? '—' }}</td>
                            <td>{{ formatDate(row.created_at) }}</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </section>
    </main>
</template>

<style>
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    font-family: ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
    background: #f4f5f7;
    color: #1f2933;
    line-height: 1.5;
}

.page {
    max-width: 760px;
    margin: 0 auto;
    padding: 2rem 1rem 4rem;
}

.header h1 {
    margin: 0 0 0.25rem;
    font-size: 1.75rem;
}

.header p {
    margin: 0 0 1.5rem;
    color: #52606d;
}

.card {
    background: #fff;
    border: 1px solid #e4e7eb;
    border-radius: 10px;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1.25rem;
}

.card h2 {
    margin: 0 0 0.75rem;
    font-size: 1.15rem;
}

.field {
    margin-bottom: 1rem;
}

.field label {
    display: block;
    margin-bottom: 0.3rem;
    font-weight: 600;
    font-size: 0.9rem;
}

.field input,
.field textarea {
    width: 100%;
    padding: 0.55rem 0.7rem;
    border: 1px solid #cbd2d9;
    border-radius: 6px;
    font: inherit;
    background: #fff;
    color: inherit;
}

.field input:focus,
.field textarea:focus {
    outline: 2px solid #2563eb;
    outline-offset: 1px;
    border-color: #2563eb;
}

.field textarea {
    resize: vertical;
}

button[type='submit'] {
    padding: 0.55rem 1.4rem;
    border: 0;
    border-radius: 6px;
    background: #2563eb;
    color: #fff;
    font: inherit;
    font-weight: 600;
    cursor: pointer;
}

button[type='submit']:hover:not(:disabled) {
    background: #1d4ed8;
}

button:disabled {
    opacity: 0.6;
    cursor: not-allowed;
}

.link {
    border: 0;
    background: none;
    color: #2563eb;
    font: inherit;
    cursor: pointer;
    padding: 0;
}

.link:hover:not(:disabled) {
    text-decoration: underline;
}

.error {
    color: #b91c1c;
    font-size: 0.9rem;
    margin: 0.4rem 0 0;
}

.muted {
    color: #6b7280;
    font-size: 0.9rem;
}

.status-line {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    margin: 0 0 0.75rem;
}

.badge {
    display: inline-block;
    padding: 0.15rem 0.6rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
}

.badge--pending {
    background: #fef3c7;
    color: #92400e;
}

.badge--delivered {
    background: #d1fae5;
    color: #065f46;
}

.badge--failed {
    background: #fee2e2;
    color: #991b1b;
}

.details {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 0.75rem;
    margin: 0 0 0.75rem;
}

.details dt {
    font-size: 0.8rem;
    color: #6b7280;
}

.details dd {
    margin: 0;
    font-weight: 600;
    overflow-wrap: anywhere;
}

.history-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 0.5rem;
}

.pagination {
    display: flex;
    justify-content: center;
    align-items: baseline;
    gap: 1rem;
    margin-bottom: 0.5rem;
}

.table-wrap {
    overflow-x: auto;
}

table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.9rem;
}

th,
td {
    text-align: left;
    padding: 0.5rem 0.6rem;
    border-bottom: 1px solid #e4e7eb;
    white-space: nowrap;
}

td:nth-child(5) {
    white-space: normal;
}

a {
    color: #2563eb;
}
</style>
