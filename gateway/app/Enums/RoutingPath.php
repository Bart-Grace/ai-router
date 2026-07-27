<?php

declare(strict_types=1);

namespace App\Enums;

enum RoutingPath: string
{
    case Agent = 'agent';
    case Fallback = 'fallback';
}
