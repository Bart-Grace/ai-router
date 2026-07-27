<?php

declare(strict_types=1);

namespace App\Enums;

enum MessageStatus: string
{
    case Pending = 'pending';
    case Delivered = 'delivered';
    case Failed = 'failed';
}
