<?php

declare(strict_types=1);

namespace App\Support;

use InvalidArgumentException;

final class RoutePacing
{
    public static function ingestLimitPerMinute(): int
    {
        $limit = (string) config('gateway.route_rate_limit');

        if (preg_match('/^(\d+)\/minute$/', $limit, $matches) !== 1) {
            throw new InvalidArgumentException("Unsupported route_rate_limit \"{$limit}\", expected \"<n>/minute\".");
        }

        return max(1, (int) $matches[1]);
    }

    public static function aiRouteLimitPerMinute(): int
    {
        return max(1, (int) floor(self::ingestLimitPerMinute() * (float) config('gateway.ai_route_headroom')));
    }

    public static function retryWindowMinutes(): int
    {
        return max(1, (int) config('gateway.retry_window_minutes'));
    }

    public static function sweeperBatchLimit(): int
    {
        return self::aiRouteLimitPerMinute() * self::retryWindowMinutes();
    }
}
