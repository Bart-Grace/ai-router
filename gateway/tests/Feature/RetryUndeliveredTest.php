<?php

declare(strict_types=1);

namespace Tests\Feature;

use App\Jobs\DeliverMessage;
use App\Models\Message;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use Tests\TestCase;

class RetryUndeliveredTest extends TestCase
{
    use RefreshDatabase;

    public function test_redispatches_stale_pending_messages_with_retry_budget(): void
    {
        Queue::fake();

        $retryable = Message::factory()->create([
            'attempts' => 1,
            'last_error' => 'ai-service HTTP 500',
            'updated_at' => now()->subMinutes(20),
        ]);
        Message::factory()->create(['attempts' => 1, 'last_error' => 'ai-service HTTP 500']);
        Message::factory()->failed()->create(['updated_at' => now()->subMinutes(20)]);
        Message::factory()->delivered()->create();
        Message::factory()->create();

        $this->artisan('app:retry-undelivered')->assertSuccessful();

        Queue::assertPushed(DeliverMessage::class, 1);
        Queue::assertPushed(DeliverMessage::class, fn (DeliverMessage $job) => $job->messageId === $retryable->id);
    }

    public function test_redispatches_stale_pending_messages_without_attempts(): void
    {
        Queue::fake();

        $stale = Message::factory()->create(['updated_at' => now()->subMinutes(20)]);
        Message::factory()->create();

        $this->artisan('app:retry-undelivered')->assertSuccessful();

        Queue::assertPushed(DeliverMessage::class, 1);
        Queue::assertPushed(DeliverMessage::class, fn (DeliverMessage $job) => $job->messageId === $stale->id);
    }

    public function test_dispatches_oldest_messages_first_up_to_batch_limit(): void
    {
        Queue::fake();
        config(['gateway.route_rate_limit' => '2/minute']);

        $newest = Message::factory()->create(['updated_at' => now()->subMinutes(20)]);
        $oldest = Message::factory()->create(['updated_at' => now()->subMinutes(40)]);
        $middle = Message::factory()->create(['updated_at' => now()->subMinutes(30)]);

        $this->artisan('app:retry-undelivered')->assertSuccessful();

        Queue::assertPushed(DeliverMessage::class, 2);
        Queue::assertPushed(DeliverMessage::class, fn (DeliverMessage $job) => $job->messageId === $oldest->id);
        Queue::assertPushed(DeliverMessage::class, fn (DeliverMessage $job) => $job->messageId === $middle->id);
        Queue::assertNotPushed(DeliverMessage::class, fn (DeliverMessage $job) => $job->messageId === $newest->id);
    }

    public function test_respects_configured_sweeper_max_attempts(): void
    {
        Queue::fake();
        config(['gateway.sweeper_max_attempts' => 2]);

        Message::factory()->create(['attempts' => 2, 'updated_at' => now()->subMinutes(20)]);
        Message::factory()->create(['attempts' => 3, 'updated_at' => now()->subMinutes(20)]);

        $this->artisan('app:retry-undelivered')->assertSuccessful();

        Queue::assertPushed(DeliverMessage::class, 1);
    }

    public function test_reports_terminally_failed_and_stale_pending_messages(): void
    {
        Message::factory()->failed()->create();
        Message::factory()->create(['updated_at' => now()->subMinutes(20)]);
        Message::factory()->create();
        Message::factory()->delivered()->create();

        $this->artisan('app:report-undelivered')
            ->expectsOutputToContain('Undelivered messages: 2.')
            ->assertSuccessful();
    }
}
