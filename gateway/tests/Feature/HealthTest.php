<?php

declare(strict_types=1);

namespace Tests\Feature;

use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use RuntimeException;
use Tests\TestCase;

class HealthTest extends TestCase
{
    use RefreshDatabase;

    public function test_health_reports_ok_when_dependencies_are_up(): void
    {
        Http::fake(['*/healthz' => Http::response(['status' => 'ok'])]);

        $this->getJson('/api/v1/health')
            ->assertOk()
            ->assertJson([
                'status' => 'ok',
                'checks' => ['database' => 'ok', 'ai_service' => 'ok'],
            ]);
    }

    public function test_health_is_degraded_when_ai_service_is_unreachable(): void
    {
        Http::fake(['*/healthz' => Http::failedConnection()]);

        $this->getJson('/api/v1/health')
            ->assertOk()
            ->assertJson([
                'status' => 'degraded',
                'checks' => ['database' => 'ok', 'ai_service' => 'fail'],
            ]);
    }

    public function test_health_is_down_when_database_is_unavailable(): void
    {
        Http::fake(['*/healthz' => Http::response(['status' => 'ok'])]);
        DB::partialMock()->shouldReceive('select')->andThrow(new RuntimeException('db down'));

        $this->getJson('/api/v1/health')
            ->assertStatus(503)
            ->assertJson([
                'status' => 'down',
                'checks' => ['database' => 'fail', 'ai_service' => 'ok'],
            ]);
    }
}
