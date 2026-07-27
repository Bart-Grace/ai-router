<?php

declare(strict_types=1);

namespace App\Models;

use App\Enums\Department;
use App\Enums\MessageStatus;
use App\Enums\RoutingPath;
use Database\Factories\MessageFactory;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Concerns\HasUuids;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Support\Carbon;

/**
 * @property string $id
 * @property string $sender_email
 * @property string $message
 * @property string|null $idempotency_key
 * @property string|null $idempotency_fingerprint
 * @property MessageStatus $status
 * @property Department|null $department
 * @property string|null $subject
 * @property RoutingPath|null $routing_path
 * @property string|null $message_id
 * @property int $attempts
 * @property string|null $last_error
 * @property Carbon|null $delivered_at
 * @property Carbon|null $created_at
 * @property Carbon|null $updated_at
 */
class Message extends Model
{
    /** @use HasFactory<MessageFactory> */
    use HasFactory;

    use HasUuids;

    protected $fillable = [
        'sender_email',
        'message',
        'idempotency_key',
        'idempotency_fingerprint',
        'status',
        'department',
        'subject',
        'routing_path',
        'message_id',
        'attempts',
        'last_error',
        'delivered_at',
    ];

    protected function casts(): array
    {
        return [
            'status' => MessageStatus::class,
            'department' => Department::class,
            'routing_path' => RoutingPath::class,
            'attempts' => 'integer',
            'delivered_at' => 'datetime',
        ];
    }

    public static function maxDeliveryAttempts(): int
    {
        return 1 + (int) config('gateway.sweeper_max_attempts');
    }

    /**
     * @param  Builder<Message>  $query
     * @return Builder<Message>
     */
    public function scopeUndelivered(Builder $query): Builder
    {
        $staleBefore = now()->subMinutes((int) config('gateway.stale_pending_minutes'));

        return $query->where(function (Builder $query) use ($staleBefore) {
            $query->where('status', MessageStatus::Failed)
                ->orWhere(function (Builder $query) use ($staleBefore) {
                    $query->where('status', MessageStatus::Pending)
                        ->where('updated_at', '<=', $staleBefore);
                });
        });
    }
}
