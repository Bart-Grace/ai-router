<?php

declare(strict_types=1);

namespace App\Jobs;

use App\Enums\MessageStatus;
use App\Models\Message;
use App\Services\AiRouterClient;
use App\Support\RoutePacing;
use DateTimeInterface;
use Illuminate\Contracts\Queue\ShouldBeUnique;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Queue\Middleware\RateLimited;
use RuntimeException;
use Throwable;

class DeliverMessage implements ShouldBeUnique, ShouldQueue
{
    use Queueable;

    public int $maxExceptions = 1;

    public int $timeout;

    public int $uniqueFor = 300;

    public function __construct(public string $messageId)
    {
        $this->timeout = (int) config('services.ai_service.timeout') + 10;
    }

    public function uniqueId(): string
    {
        return $this->messageId;
    }

    public function retryUntil(): DateTimeInterface
    {
        return now()->addMinutes(RoutePacing::retryWindowMinutes());
    }

    /**
     * @return list<RateLimited>
     */
    public function middleware(): array
    {
        return [new RateLimited('ai-route')];
    }

    public function handle(AiRouterClient $ai): void
    {
        $message = Message::find($this->messageId);

        if (! $message || $message->status === MessageStatus::Delivered) {
            return;
        }

        $message->increment('attempts');

        $outcome = $ai->route($message->sender_email, $message->message);

        $message->update([
            'status' => $outcome->delivered ? MessageStatus::Delivered : $this->failureStatus($message),
            'department' => $outcome->department,
            'subject' => $outcome->subject,
            'routing_path' => $outcome->routingPath,
            'message_id' => $outcome->messageId,
            'delivered_at' => $outcome->delivered ? now() : null,
            'last_error' => $outcome->delivered ? null : 'delivery_status=failed',
        ]);

        if (! $outcome->delivered) {
            throw new RuntimeException('ai-service delivery failed');
        }
    }

    public function failed(?Throwable $e): void
    {
        $message = Message::find($this->messageId);

        if (! $message || $message->status === MessageStatus::Delivered) {
            return;
        }

        $message->update([
            'status' => $this->failureStatus($message),
            'last_error' => $e?->getMessage() ?? 'unknown error',
        ]);
    }

    private function failureStatus(Message $message): MessageStatus
    {
        return $message->attempts >= Message::maxDeliveryAttempts()
            ? MessageStatus::Failed
            : MessageStatus::Pending;
    }
}
