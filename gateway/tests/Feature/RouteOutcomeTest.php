<?php

declare(strict_types=1);

namespace Tests\Feature;

use App\DTOs\RouteOutcome;
use App\Services\Exceptions\AiServiceException;
use Tests\TestCase;

class RouteOutcomeTest extends TestCase
{
    /**
     * @param  array<string, mixed>  $overrides
     * @return array<string, mixed>
     */
    private function payload(array $overrides = []): array
    {
        return array_merge([
            'department' => 'it',
            'routed_to' => 'it@local.com',
            'reply_to' => 'jan.nowak@example.com',
            'subject' => 'VPN issue',
            'routing_path' => 'agent',
            'delivery_status' => 'delivered',
            'message_id' => '<msg-1@local.com>',
        ], $overrides);
    }

    public function test_delivered_response_maps_all_fields(): void
    {
        $outcome = RouteOutcome::fromResponse($this->payload());

        $this->assertTrue($outcome->delivered);
        $this->assertSame('it', $outcome->department);
        $this->assertSame('VPN issue', $outcome->subject);
        $this->assertSame('agent', $outcome->routingPath);
        $this->assertSame('<msg-1@local.com>', $outcome->messageId);
    }

    public function test_failed_delivery_status_maps_to_not_delivered(): void
    {
        $outcome = RouteOutcome::fromResponse(
            $this->payload(['delivery_status' => 'failed', 'message_id' => null])
        );

        $this->assertFalse($outcome->delivered);
        $this->assertNull($outcome->messageId);
    }

    public function test_nullable_fields_are_accepted_as_null(): void
    {
        $outcome = RouteOutcome::fromResponse($this->payload([
            'department' => null,
            'subject' => null,
            'routing_path' => null,
            'message_id' => null,
            'delivery_status' => 'failed',
        ]));

        $this->assertFalse($outcome->delivered);
        $this->assertNull($outcome->department);
        $this->assertNull($outcome->subject);
        $this->assertNull($outcome->routingPath);
        $this->assertNull($outcome->messageId);
    }

    public function test_unknown_routing_path_throws(): void
    {
        $this->expectException(AiServiceException::class);
        $this->expectExceptionMessage("unknown routing_path 'teleport'");

        RouteOutcome::fromResponse($this->payload(['routing_path' => 'teleport']));
    }

    public function test_non_string_routing_path_throws(): void
    {
        $this->expectException(AiServiceException::class);
        $this->expectExceptionMessage('unknown routing_path 1');

        RouteOutcome::fromResponse($this->payload(['routing_path' => 1]));
    }

    public function test_unknown_delivery_status_throws(): void
    {
        $this->expectException(AiServiceException::class);
        $this->expectExceptionMessage("unknown delivery_status 'queued'");

        RouteOutcome::fromResponse($this->payload(['delivery_status' => 'queued']));
    }

    public function test_missing_delivery_status_throws(): void
    {
        $payload = $this->payload();
        unset($payload['delivery_status']);

        $this->expectException(AiServiceException::class);
        $this->expectExceptionMessage('unknown delivery_status NULL');

        RouteOutcome::fromResponse($payload);
    }

    public function test_non_string_subject_throws(): void
    {
        $this->expectException(AiServiceException::class);
        $this->expectExceptionMessage('non-string subject 123');

        RouteOutcome::fromResponse($this->payload(['subject' => 123]));
    }

    public function test_non_string_message_id_throws(): void
    {
        $this->expectException(AiServiceException::class);
        $this->expectExceptionMessage('non-string message_id 123');

        RouteOutcome::fromResponse($this->payload(['message_id' => 123]));
    }
}
