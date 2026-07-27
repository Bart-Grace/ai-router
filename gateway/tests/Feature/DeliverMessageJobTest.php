<?php

declare(strict_types=1);

namespace Tests\Feature;

use App\Enums\Department;
use App\Enums\MessageStatus;
use App\Enums\RoutingPath;
use App\Jobs\DeliverMessage;
use App\Models\Message;
use App\Services\AiRouterClient;
use App\Services\Exceptions\AiServiceException;
use App\Services\Exceptions\AiServiceUnavailableException;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Queue;
use RuntimeException;
use Tests\TestCase;

class DeliverMessageJobTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

        config([
            'services.ai_service.url' => 'http://ai-service:8000',
            'services.ai_service.token' => 'test-token',
        ]);
    }

    private function makeMessage(array $attributes = []): Message
    {
        return Message::factory()->create(array_merge([
            'sender_email' => 'jan.nowak@example.com',
            'message' => 'Nie moge polaczyc sie z VPN.',
        ], $attributes));
    }

    private function successPayload(array $overrides = []): array
    {
        return array_merge([
            'department' => 'it',
            'routed_to' => 'it@local.com',
            'reply_to' => 'jan.nowak@example.com',
            'subject' => 'VPN issue',
            'routing_path' => 'agent',
            'delivery_status' => 'delivered',
            'message_id' => '<msg-1@local.com>',
        ], $overrides);
    }

    public function test_delivered_outcome_updates_message(): void
    {
        Http::fake(['ai-service:8000/api/v1/route' => Http::response($this->successPayload())]);

        $message = $this->makeMessage();

        (new DeliverMessage($message->id))->handle(app(AiRouterClient::class));

        $message->refresh();

        $this->assertSame(MessageStatus::Delivered, $message->status);
        $this->assertSame(Department::It, $message->department);
        $this->assertSame('VPN issue', $message->subject);
        $this->assertSame(RoutingPath::Agent, $message->routing_path);
        $this->assertSame('<msg-1@local.com>', $message->message_id);
        $this->assertSame(1, $message->attempts);
        $this->assertNotNull($message->delivered_at);
        $this->assertNull($message->last_error);

        Http::assertSent(function (Request $request) {
            return $request->url() === 'http://ai-service:8000/api/v1/route'
                && $request->hasHeader('X-Internal-Token', 'test-token')
                && $request['sender_email'] === 'jan.nowak@example.com'
                && $request['message'] === 'Nie moge polaczyc sie z VPN.';
        });
    }

    public function test_failed_delivery_keeps_message_pending_while_retry_budget_remains(): void
    {
        Http::fake([
            'ai-service:8000/api/v1/route' => Http::response(
                $this->successPayload(['delivery_status' => 'failed', 'message_id' => null])
            ),
        ]);

        $message = $this->makeMessage();
        $job = new DeliverMessage($message->id);

        try {
            $job->handle(app(AiRouterClient::class));
            $this->fail('Expected RuntimeException was not thrown.');
        } catch (RuntimeException $e) {
            $this->assertSame('ai-service delivery failed', $e->getMessage());
            $job->failed($e);
        }

        $message->refresh();

        $this->assertSame(MessageStatus::Pending, $message->status);
        $this->assertSame(Department::It, $message->department);
        $this->assertSame('ai-service delivery failed', $message->last_error);
        $this->assertSame(1, $message->attempts);
        $this->assertNull($message->delivered_at);
    }

    public function test_failed_delivery_marks_message_failed_after_final_attempt(): void
    {
        Http::fake([
            'ai-service:8000/api/v1/route' => Http::response(
                $this->successPayload(['delivery_status' => 'failed', 'message_id' => null])
            ),
        ]);

        $message = $this->makeMessage(['attempts' => 1, 'last_error' => 'ai-service HTTP 500']);
        $job = new DeliverMessage($message->id);

        try {
            $job->handle(app(AiRouterClient::class));
            $this->fail('Expected RuntimeException was not thrown.');
        } catch (RuntimeException $e) {
            $job->failed($e);
        }

        $message->refresh();

        $this->assertSame(MessageStatus::Failed, $message->status);
        $this->assertSame(2, $message->attempts);
        $this->assertNull($message->delivered_at);
    }

    public function test_http_error_throws_and_failed_callback_keeps_message_pending(): void
    {
        Http::fake(['ai-service:8000/api/v1/route' => Http::response(['detail' => 'boom'], 500)]);

        $message = $this->makeMessage();
        $job = new DeliverMessage($message->id);

        try {
            $job->handle(app(AiRouterClient::class));
            $this->fail('Expected AiServiceException was not thrown.');
        } catch (AiServiceException $e) {
            $job->failed($e);
        }

        $message->refresh();

        $this->assertSame(MessageStatus::Pending, $message->status);
        $this->assertSame('ai-service HTTP 500', $message->last_error);
        $this->assertSame(1, $message->attempts);
    }

    public function test_unknown_department_in_response_throws_and_keeps_message_pending(): void
    {
        Http::fake([
            'ai-service:8000/api/v1/route' => Http::response(
                $this->successPayload(['department' => 'marketing'])
            ),
        ]);

        $message = $this->makeMessage();
        $job = new DeliverMessage($message->id);

        try {
            $job->handle(app(AiRouterClient::class));
            $this->fail('Expected AiServiceException was not thrown.');
        } catch (AiServiceException $e) {
            $job->failed($e);
        }

        $message->refresh();

        $this->assertSame(MessageStatus::Pending, $message->status);
        $this->assertNull($message->department);
        $this->assertSame(1, $message->attempts);
        $this->assertStringContainsString('marketing', (string) $message->last_error);
    }

    public function test_connection_error_throws_unavailable_exception(): void
    {
        Http::fake(['ai-service:8000/api/v1/route' => Http::failedConnection()]);

        $message = $this->makeMessage();

        $this->expectException(AiServiceUnavailableException::class);

        (new DeliverMessage($message->id))->handle(app(AiRouterClient::class));
    }

    public function test_already_delivered_message_is_skipped(): void
    {
        Http::fake();

        $message = Message::factory()->delivered()->create();

        (new DeliverMessage($message->id))->handle(app(AiRouterClient::class));

        Http::assertNothingSent();
        $this->assertSame(1, $message->refresh()->attempts);
    }

    public function test_missing_message_is_skipped(): void
    {
        Http::fake();

        (new DeliverMessage('0198c2f3-0000-7000-8000-000000000000'))->handle(app(AiRouterClient::class));

        Http::assertNothingSent();
    }

    public function test_job_timeout_exceeds_http_client_timeout_and_queue_retry_after_exceeds_job_timeout(): void
    {
        $job = new DeliverMessage('irrelevant');

        $this->assertSame(140, $job->timeout);
        $this->assertGreaterThan((int) config('services.ai_service.timeout') + 5, $job->timeout);
        $this->assertGreaterThan($job->timeout, (int) config('queue.connections.redis.retry_after'));
    }

    public function test_failed_callback_does_not_downgrade_delivered_message(): void
    {
        $message = Message::factory()->delivered()->create();

        (new DeliverMessage($message->id))->failed(new RuntimeException('late failure'));

        $this->assertSame(MessageStatus::Delivered, $message->refresh()->status);
    }

    public function test_dispatch_is_unique_per_message(): void
    {
        Queue::fake();

        DeliverMessage::dispatch('message-a');
        DeliverMessage::dispatch('message-a');
        DeliverMessage::dispatch('message-b');

        Queue::assertPushed(DeliverMessage::class, 2);
    }
}
