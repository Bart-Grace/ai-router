<?php

declare(strict_types=1);

namespace Tests\Feature;

use App\Jobs\DeliverMessage;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use RuntimeException;
use Tests\TestCase;

class RouteIngestTest extends TestCase
{
    use RefreshDatabase;

    public function test_invalid_email_returns_422(): void
    {
        $response = $this->postJson('/api/v1/route', [
            'email' => 'not-an-email',
            'message' => 'Hello',
        ]);

        $response->assertStatus(422)->assertJsonValidationErrors(['email']);
    }

    public function test_missing_message_returns_422(): void
    {
        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
        ]);

        $response->assertStatus(422)->assertJsonValidationErrors(['message']);
    }

    public function test_too_long_message_returns_422(): void
    {
        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => str_repeat('a', 10001),
        ]);

        $response->assertStatus(422)->assertJsonValidationErrors(['message']);
    }

    public function test_valid_request_persists_message_and_dispatches_job(): void
    {
        Queue::fake();

        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ]);

        $response->assertStatus(202)->assertJson(['status' => 'pending']);

        $id = $response->json('id');

        $this->assertDatabaseHas('messages', [
            'id' => $id,
            'sender_email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
            'status' => 'pending',
            'attempts' => 0,
        ]);

        Queue::assertPushed(DeliverMessage::class, fn (DeliverMessage $job) => $job->messageId === $id);
    }

    public function test_repeated_idempotency_key_replays_message_and_dispatches_once(): void
    {
        Queue::fake();

        $payload = [
            'email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ];
        $headers = ['Idempotency-Key' => '4d6f1c9a-5b1e-4f7a-9c8d-2e3f4a5b6c7d'];

        $first = $this->postJson('/api/v1/route', $payload, $headers);
        $second = $this->postJson('/api/v1/route', $payload, $headers);

        $first->assertStatus(202)->assertHeaderMissing('Idempotency-Replayed');
        $second->assertStatus(202)
            ->assertHeader('Idempotency-Replayed', 'true')
            ->assertJson(['id' => $first->json('id'), 'status' => 'pending']);

        $this->assertDatabaseCount('messages', 1);
        Queue::assertPushed(DeliverMessage::class, 1);
    }

    public function test_same_idempotency_key_with_different_payload_returns_422(): void
    {
        Queue::fake();

        $headers = ['Idempotency-Key' => '4d6f1c9a-5b1e-4f7a-9c8d-2e3f4a5b6c7d'];

        $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ], $headers)->assertStatus(202);

        $second = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Zupelnie inna tresc zgloszenia.',
        ], $headers);

        $second->assertStatus(422)->assertJsonValidationErrors(['idempotency_key']);

        $this->assertDatabaseCount('messages', 1);
        Queue::assertPushed(DeliverMessage::class, 1);
    }

    public function test_distinct_idempotency_keys_create_separate_messages(): void
    {
        Queue::fake();

        $payload = [
            'email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ];

        $this->postJson('/api/v1/route', $payload, ['Idempotency-Key' => 'key-one'])->assertStatus(202);
        $this->postJson('/api/v1/route', $payload, ['Idempotency-Key' => 'key-two'])->assertStatus(202);

        $this->assertDatabaseCount('messages', 2);
        Queue::assertPushed(DeliverMessage::class, 2);
    }

    public function test_requests_without_idempotency_key_are_not_deduplicated(): void
    {
        Queue::fake();

        $payload = [
            'email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ];

        $this->postJson('/api/v1/route', $payload)->assertStatus(202);
        $this->postJson('/api/v1/route', $payload)->assertStatus(202);

        $this->assertDatabaseCount('messages', 2);
        Queue::assertPushed(DeliverMessage::class, 2);
    }

    public function test_too_long_idempotency_key_returns_422(): void
    {
        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Hello',
        ], ['Idempotency-Key' => str_repeat('a', 65)]);

        $response->assertStatus(422)->assertJsonValidationErrors(['idempotency_key']);
    }

    public function test_invalid_utf8_idempotency_key_returns_422(): void
    {
        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Hello',
        ], ['Idempotency-Key' => "\xC3\x28"]);

        $response->assertStatus(422)->assertJsonValidationErrors(['idempotency_key']);
    }

    public function test_non_ascii_idempotency_key_returns_422(): void
    {
        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Hello',
        ], ['Idempotency-Key' => '🔑-klucz']);

        $response->assertStatus(422)->assertJsonValidationErrors(['idempotency_key']);
    }

    public function test_dispatch_failure_still_returns_202_and_leaves_message_pending(): void
    {
        Queue::shouldReceive('connection')->andThrow(new RuntimeException('redis unavailable'));

        $response = $this->postJson('/api/v1/route', [
            'email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ]);

        $response->assertStatus(202)->assertJson(['status' => 'pending']);

        $this->assertDatabaseHas('messages', [
            'sender_email' => 'jan.nowak@example.com',
            'status' => 'pending',
            'attempts' => 0,
        ]);
    }
}
