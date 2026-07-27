<?php

declare(strict_types=1);

namespace App\Console\Commands;

use App\Jobs\DeliverMessage;
use App\Models\Message;
use App\Support\RoutePacing;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;

class RetryUndelivered extends Command
{
    protected $signature = 'app:retry-undelivered';

    protected $description = 'Re-dispatch undelivered messages that still have retry budget left';

    public function handle(): int
    {
        $messages = Message::undelivered()
            ->where('attempts', '<', Message::maxDeliveryAttempts())
            ->orderBy('updated_at')
            ->limit(RoutePacing::sweeperBatchLimit())
            ->get();

        foreach ($messages as $message) {
            DeliverMessage::dispatch($message->id);
        }

        Log::info("retry-undelivered: re-dispatched {$messages->count()} message(s)");
        $this->info("Re-dispatched {$messages->count()} message(s).");

        return self::SUCCESS;
    }
}
