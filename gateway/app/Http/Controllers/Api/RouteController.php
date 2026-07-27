<?php

declare(strict_types=1);

namespace App\Http\Controllers\Api;

use App\Enums\MessageStatus;
use App\Http\Controllers\Controller;
use App\Http\Requests\RouteMessageRequest;
use App\Jobs\DeliverMessage;
use App\Models\Message;
use Dedoc\Scramble\Attributes\BodyParameter;
use Dedoc\Scramble\Attributes\HeaderParameter;
use Dedoc\Scramble\Attributes\Response as ResponseDoc;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\Log;
use Throwable;

class RouteController extends Controller
{
    /**
     * Accept a message for classification.
     *
     * Stores the message, queues delivery and immediately responds with 202.
     * Poll `GET /api/v1/messages/{id}` for the classification and delivery result.
     */
    #[BodyParameter('email', description: 'Sender\'s e-mail address — set as the `Reply-To` header of the outgoing e-mail.', example: 'jan.nowak@example.com')]
    #[BodyParameter('message', description: 'Free-form message content to classify.', example: 'Nie działa mi komputer, nie mogę połączyć się z VPN.')]
    #[HeaderParameter('Idempotency-Key', description: 'Optional deduplication key (ASCII, max 64 chars, e.g. a UUID). Replaying the same key returns the original record with `Idempotency-Replayed: true`; the same key with a different payload is rejected with 422.', type: 'string', example: '4d6f1c9a-5b1e-4f7a-9c8d-2e3f4a5b6c7d')]
    #[ResponseDoc(status: 429, description: 'Request rate limit exceeded (`ROUTE_RATE_LIMIT`, default 30/min per IP).', type: 'array{message: string}')]
    public function store(RouteMessageRequest $request): JsonResponse
    {
        $data = $request->validated();

        $attributes = [
            'sender_email' => $data['email'],
            'message' => $data['message'],
            'status' => MessageStatus::Pending,
        ];

        $key = $data['idempotency_key'] ?? null;
        $fingerprint = $key === null ? null : hash('sha256', $data['email']."\0".$data['message']);

        if ($fingerprint !== null) {
            $attributes['idempotency_fingerprint'] = $fingerprint;
        }

        $message = $key === null
            ? Message::create($attributes)
            : Message::createOrFirst(['idempotency_key' => $key], $attributes);

        if ($fingerprint !== null && ! $message->wasRecentlyCreated && $message->idempotency_fingerprint !== $fingerprint) {
            return response()->json([
                'message' => 'Idempotency-Key already used with a different payload.',
                'errors' => ['idempotency_key' => ['Idempotency-Key already used with a different payload.']],
            ], 422);
        }

        if ($message->wasRecentlyCreated) {
            try {
                DeliverMessage::dispatch($message->id);
            } catch (Throwable $e) {
                Log::error('route: failed to dispatch delivery job, message left pending for sweeper', [
                    'message_id' => $message->id,
                    'error' => $e->getMessage(),
                ]);
            }
        }

        return response()->json([
            'id' => $message->id,
            'status' => $message->status,
        ], 202, $message->wasRecentlyCreated ? [] : ['Idempotency-Replayed' => 'true']);
    }
}
