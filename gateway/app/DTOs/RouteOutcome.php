<?php

declare(strict_types=1);

namespace App\DTOs;

use App\Enums\Department;
use App\Enums\RoutingPath;
use App\Services\Exceptions\AiServiceException;

final readonly class RouteOutcome
{
    public function __construct(
        public bool $delivered,
        public ?string $department,
        public ?string $subject,
        public ?string $routingPath,
        public ?string $messageId,
    ) {}

    /**
     * @param  array<string, mixed>  $data
     */
    public static function fromResponse(array $data): self
    {
        $department = $data['department'] ?? null;

        if ($department !== null && (! is_string($department) || Department::tryFrom($department) === null)) {
            throw new AiServiceException('ai-service returned unknown department '.var_export($department, true));
        }

        $routingPath = $data['routing_path'] ?? null;

        if ($routingPath !== null && (! is_string($routingPath) || RoutingPath::tryFrom($routingPath) === null)) {
            throw new AiServiceException('ai-service returned unknown routing_path '.var_export($routingPath, true));
        }

        $deliveryStatus = $data['delivery_status'] ?? null;

        if (! in_array($deliveryStatus, ['delivered', 'failed'], true)) {
            throw new AiServiceException('ai-service returned unknown delivery_status '.var_export($deliveryStatus, true));
        }

        $subject = $data['subject'] ?? null;

        if ($subject !== null && ! is_string($subject)) {
            throw new AiServiceException('ai-service returned non-string subject '.var_export($subject, true));
        }

        $messageId = $data['message_id'] ?? null;

        if ($messageId !== null && ! is_string($messageId)) {
            throw new AiServiceException('ai-service returned non-string message_id '.var_export($messageId, true));
        }

        return new self(
            delivered: $deliveryStatus === 'delivered',
            department: $department,
            subject: $subject,
            routingPath: $routingPath,
            messageId: $messageId,
        );
    }
}
