<?php

declare(strict_types=1);

namespace App\Console\Commands;

use App\Models\Message;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;

class ReportUndelivered extends Command
{
    protected $signature = 'app:report-undelivered';

    protected $description = 'Report messages that remain undelivered';

    public function handle(): int
    {
        $failed = Message::undelivered()->get(['id', 'sender_email', 'status', 'attempts', 'last_error']);

        Log::warning("report-undelivered: {$failed->count()} undelivered message(s)", [
            'ids' => $failed->pluck('id')->all(),
        ]);
        $this->info("Undelivered messages: {$failed->count()}.");

        return self::SUCCESS;
    }
}
