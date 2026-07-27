<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Third Party Services
    |--------------------------------------------------------------------------
    |
    | This file is for storing the credentials for third party services such
    | as Mailgun, Postmark, AWS and more. This file provides the de facto
    | location for this type of information, allowing packages to have
    | a conventional file to locate the various service credentials.
    |
    */

    'ai_service' => [
        'url' => env('AI_SERVICE_URL', 'http://ai-service:8000'),
        'timeout' => (int) env('AI_SERVICE_TIMEOUT', 130),
        'connect_timeout' => 5,
        'token' => env('AI_SERVICE_TOKEN', ''),
    ],

];
