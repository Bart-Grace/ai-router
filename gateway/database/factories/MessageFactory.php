<?php

declare(strict_types=1);

namespace Database\Factories;

use App\Enums\Department;
use App\Enums\MessageStatus;
use App\Enums\RoutingPath;
use App\Models\Message;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<Message>
 */
class MessageFactory extends Factory
{
    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            'sender_email' => fake()->safeEmail(),
            'message' => fake()->sentence(),
            'status' => MessageStatus::Pending,
        ];
    }

    public function delivered(): static
    {
        return $this->state(fn () => [
            'status' => MessageStatus::Delivered,
            'department' => Department::It,
            'subject' => 'VPN issue',
            'routing_path' => RoutingPath::Agent,
            'message_id' => '<msg-1@local.com>',
            'attempts' => 1,
            'delivered_at' => now(),
        ]);
    }

    public function failed(): static
    {
        return $this->state(fn () => [
            'status' => MessageStatus::Failed,
            'attempts' => Message::maxDeliveryAttempts(),
            'last_error' => 'ai-service HTTP 500',
        ]);
    }
}
