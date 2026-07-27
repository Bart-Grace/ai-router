<?php

declare(strict_types=1);

namespace Tests\Feature;

use App\Support\RoutePacing;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\RateLimiter;
use InvalidArgumentException;
use Tests\TestCase;

class RateLimiterTest extends TestCase
{
    public function test_ai_route_limit_is_ninety_percent_of_route_rate_limit(): void
    {
        $limiter = RateLimiter::limiter('ai-route');

        $this->assertNotNull($limiter);

        $limit = $limiter(new \stdClass);

        $this->assertInstanceOf(Limit::class, $limit);
        $this->assertSame(27, $limit->maxAttempts);
        $this->assertSame(60, $limit->decaySeconds);
    }

    public function test_sweeper_batch_limit_covers_retry_window_at_ai_route_rate(): void
    {
        $this->assertSame(54, RoutePacing::sweeperBatchLimit());

        config(['gateway.route_rate_limit' => '60/minute']);

        $this->assertSame(108, RoutePacing::sweeperBatchLimit());

        config(['gateway.ai_route_headroom' => 0.5, 'gateway.retry_window_minutes' => 3]);

        $this->assertSame(90, RoutePacing::sweeperBatchLimit());
    }

    public function test_unsupported_route_rate_limit_format_is_rejected(): void
    {
        config(['gateway.route_rate_limit' => '30/second']);

        $this->expectException(InvalidArgumentException::class);

        RoutePacing::ingestLimitPerMinute();
    }

    public function test_limiter_counters_use_database_store(): void
    {
        $this->assertSame('database', config('cache.limiter'));
        $this->assertSame('database', config('cache.stores.database.driver'));
    }

    public function test_route_ingest_limit_matches_route_rate_limit_per_ip(): void
    {
        $limiter = RateLimiter::limiter('route-ingest');

        $this->assertNotNull($limiter);

        $limit = $limiter(Request::create('/api/v1/route', 'POST'));

        $this->assertInstanceOf(Limit::class, $limit);
        $this->assertSame(30, $limit->maxAttempts);
        $this->assertSame(60, $limit->decaySeconds);
        $this->assertSame('127.0.0.1', $limit->key);
    }
}
