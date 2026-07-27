<?php

declare(strict_types=1);

namespace App\Http\Resources;

use App\Models\Message;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

/**
 * @mixin Message
 */
class MessageResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'sender_email' => $this->maskEmail($this->sender_email),
            'status' => $this->status,
            'department' => $this->department,
            'subject' => $this->subject,
            'routing_path' => $this->routing_path,
            'message_id' => $this->message_id,
            'created_at' => $this->created_at,
            'delivered_at' => $this->delivered_at,
        ];
    }

    private function maskEmail(string $email): string
    {
        $parts = explode('@', $email, 2);

        return mb_substr($parts[0], 0, 1).'***'.(isset($parts[1]) ? '@'.$parts[1] : '');
    }
}
