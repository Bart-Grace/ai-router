<?php

declare(strict_types=1);

namespace Tests\Feature;

use Tests\TestCase;

class ApiDocsTest extends TestCase
{
    public function test_docs_ui_is_available(): void
    {
        $this->get('/api/v1/docs')->assertOk();
    }

    public function test_openapi_document_contains_route_endpoint(): void
    {
        $response = $this->getJson('/api/v1/openapi.json');

        $response->assertOk();

        $paths = array_keys($response->json('paths') ?? []);

        $this->assertNotEmpty($paths);
        $this->assertTrue(
            collect($paths)->contains(fn (string $path) => str_contains($path, 'route')),
            'OpenAPI document does not describe the route endpoint. Paths: '.implode(', ', $paths)
        );
    }
}
