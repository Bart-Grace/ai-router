<?php

declare(strict_types=1);

return [

    'sweeper_max_attempts' => (int) env('SWEEPER_MAX_ATTEMPTS', 1),

    'route_rate_limit' => (string) env('ROUTE_RATE_LIMIT', '30/minute'),

    'ai_route_headroom' => (float) env('AI_ROUTE_HEADROOM', 0.9),

    'retry_window_minutes' => (int) env('RETRY_WINDOW_MINUTES', 2),

    'stale_pending_minutes' => (int) env('STALE_PENDING_MINUTES', 15),

    'mailpit_url' => (string) env('MAILPIT_URL', 'http://localhost:8025'),

];
