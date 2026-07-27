<?php

declare(strict_types=1);

namespace App\Enums;

enum Department: string
{
    case HumanResources = 'human-resources';
    case HelpDesk = 'help-desk';
    case It = 'it';
    case Kadry = 'kadry';
    case Other = 'other';
}
