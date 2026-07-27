<?php

declare(strict_types=1);

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Controller;
use App\Http\Resources\MessageResource;
use App\Models\Message;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;

class MessageController extends Controller
{
    private const int PER_PAGE = 20;

    /**
     * Message history.
     *
     * Paginated (20 per page), newest first. Sender addresses are masked and
     * message bodies are never returned.
     */
    public function index(): AnonymousResourceCollection
    {
        return MessageResource::collection(
            Message::latest()->orderByDesc('id')->paginate(self::PER_PAGE)
        );
    }

    /**
     * Single message status.
     */
    public function show(Message $message): MessageResource
    {
        return new MessageResource($message);
    }
}
