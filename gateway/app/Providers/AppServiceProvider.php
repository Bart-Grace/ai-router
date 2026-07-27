<?php

namespace App\Providers;

use App\Support\RoutePacing;
use Dedoc\Scramble\Scramble;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    public function register(): void {}

    public function boot(): void
    {
        JsonResource::withoutWrapping();

        RateLimiter::for('ai-route', fn () => Limit::perMinute(RoutePacing::aiRouteLimitPerMinute()));

        RateLimiter::for('route-ingest', fn (Request $request) => Limit::perMinute(RoutePacing::ingestLimitPerMinute())->by($request->ip()));

        Scramble::configure()->expose(ui: '/api/v1/docs', document: '/api/v1/openapi.json');

        Gate::define('viewApiDocs', fn ($user = null) => true);
    }
}
