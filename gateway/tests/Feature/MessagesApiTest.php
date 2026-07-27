<?php

declare(strict_types=1);

namespace Tests\Feature;

use App\Enums\Department;
use App\Models\Message;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class MessagesApiTest extends TestCase
{
    use RefreshDatabase;

    public function test_index_returns_latest_messages_with_safe_fields_only(): void
    {
        $older = Message::factory()->create(['created_at' => now()->subMinute()]);
        $newer = Message::factory()->delivered()->create(['sender_email' => 'jan.nowak@example.com']);

        $response = $this->getJson('/api/v1/messages');

        $response->assertOk()
            ->assertJsonCount(2, 'data')
            ->assertJsonPath('data.0.id', $newer->id)
            ->assertJsonPath('data.1.id', $older->id)
            ->assertJsonPath('data.0.sender_email', 'j***@example.com')
            ->assertJsonStructure([
                'data' => [
                    ['id', 'sender_email', 'status', 'department', 'subject', 'routing_path', 'message_id', 'created_at', 'delivered_at'],
                ],
                'meta' => ['current_page', 'last_page', 'total'],
            ]);

        $this->assertArrayNotHasKey('message', $response->json('data.0'));
        $this->assertArrayNotHasKey('last_error', $response->json('data.0'));
    }

    public function test_index_is_paginated(): void
    {
        Message::factory()->count(25)->create();

        $this->getJson('/api/v1/messages')
            ->assertOk()
            ->assertJsonCount(20, 'data')
            ->assertJsonPath('meta.current_page', 1)
            ->assertJsonPath('meta.last_page', 2)
            ->assertJsonPath('meta.total', 25);

        $this->getJson('/api/v1/messages?page=2')
            ->assertOk()
            ->assertJsonCount(5, 'data')
            ->assertJsonPath('meta.current_page', 2);
    }

    public function test_show_returns_single_message(): void
    {
        $message = Message::factory()->delivered()->create([
            'sender_email' => 'jan.nowak@example.com',
            'department' => Department::It,
            'message_id' => '<msg-1@local.com>',
        ]);

        $this->getJson("/api/v1/messages/{$message->id}")
            ->assertOk()
            ->assertJsonPath('id', $message->id)
            ->assertJsonPath('status', 'delivered')
            ->assertJsonPath('sender_email', 'j***@example.com')
            ->assertJsonPath('department', 'it')
            ->assertJsonPath('message_id', '<msg-1@local.com>');
    }

    public function test_show_returns_404_for_unknown_message(): void
    {
        $this->getJson('/api/v1/messages/999')->assertNotFound();
    }
}
