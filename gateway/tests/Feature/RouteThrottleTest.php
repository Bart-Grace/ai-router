<?php

declare(strict_types=1);

namespace Tests\Feature;

use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class RouteThrottleTest extends TestCase
{
    use RefreshDatabase;

    public function test_route_endpoint_returns_429_above_rate_limit(): void
    {
        for ($i = 0; $i < 30; $i++) {
            $this->postJson('/api/v1/route', [])->assertStatus(422);
        }

        $this->postJson('/api/v1/route', [])->assertStatus(429);
    }
}
