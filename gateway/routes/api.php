<?php

declare(strict_types=1);

use App\Http\Controllers\Api\HealthController;
use App\Http\Controllers\Api\MessageController;
use App\Http\Controllers\Api\RouteController;
use Illuminate\Support\Facades\Route;

Route::post('/v1/route', [RouteController::class, 'store'])->middleware('throttle:route-ingest');

Route::middleware('throttle:120,1')->group(function () {
    Route::get('/v1/messages', [MessageController::class, 'index']);
    Route::get('/v1/messages/{message}', [MessageController::class, 'show']);
    Route::get('/v1/health', HealthController::class);
});
