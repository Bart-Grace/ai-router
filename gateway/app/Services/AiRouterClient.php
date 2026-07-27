<?php

declare(strict_types=1);

namespace App\Services;

use App\DTOs\RouteOutcome;
use App\Services\Exceptions\AiServiceException;
use App\Services\Exceptions\AiServiceUnavailableException;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Http;

class AiRouterClient
{
    public function route(string $email, string $message): RouteOutcome
    {
        try {
            $response = Http::acceptJson()
                ->timeout((int) config('services.ai_service.timeout'))
                ->connectTimeout((int) config('services.ai_service.connect_timeout'))
                ->withHeaders(['X-Internal-Token' => (string) config('services.ai_service.token')])
                ->post($this->baseUrl().'/api/v1/route', [
                    'sender_email' => $email,
                    'message' => $message,
                ]);
        } catch (ConnectionException $e) {
            throw new AiServiceUnavailableException('ai-service unavailable', previous: $e);
        }

        if ($response->failed()) {
            throw new AiServiceException('ai-service HTTP '.$response->status());
        }

        return RouteOutcome::fromResponse((array) $response->json());
    }

    public function healthz(): void
    {
        Http::connectTimeout(2)->timeout(2)->get($this->baseUrl().'/healthz')->throw();
    }

    private function baseUrl(): string
    {
        return rtrim((string) config('services.ai_service.url'), '/');
    }
}
