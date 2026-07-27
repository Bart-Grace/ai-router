<?php

declare(strict_types=1);

namespace Tests\Feature;

use Tests\TestCase;

class SpaTest extends TestCase
{
    public function test_root_serves_spa_shell(): void
    {
        $this->withoutVite();

        $this->get('/')
            ->assertOk()
            ->assertSee('id="app"', false)
            ->assertSee('mailpitUrl', false);
    }
}
