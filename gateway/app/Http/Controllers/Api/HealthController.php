<?php

declare(strict_types=1);

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Services\AiRouterClient;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\DB;
use Throwable;

class HealthController extends Controller
{
    /**
     * Service health.
     *
     * Checks the database and ai-service: `ok` — everything works, `degraded` — ai-service
     * unavailable, `down` — database unavailable (503 response).
     */
    public function __invoke(AiRouterClient $ai): JsonResponse
    {
        $database = $this->passes(fn () => DB::select('select 1'));
        $aiService = $this->passes(fn () => $ai->healthz());

        $checks = [
            'database' => $database ? 'ok' : 'fail',
            'ai_service' => $aiService ? 'ok' : 'fail',
        ];

        if (! $database) {
            return response()->json(['status' => 'down', 'checks' => $checks], 503);
        }

        return response()->json([
            'status' => $aiService ? 'ok' : 'degraded',
            'checks' => $checks,
        ]);
    }

    private function passes(callable $probe): bool
    {
        try {
            $probe();

            return true;
        } catch (Throwable) {
            return false;
        }
    }
}
